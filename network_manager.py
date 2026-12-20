"""LAN plumbing.

TallyServer  - runs on the main PC. One aiohttp app that serves
                 /                the dashboard
                 /settings        the settings page
                 /api/...         status + config + actions
                 /ws/observer     the six observer clients (WebSocket)
                 /ws/dashboard    live updates for the browser
ObserverLink - runs on each observer PC. Connects, says hello, sends heartbeats,
               receives tally messages, reconnects on its own.

Messages (JSON):
  observer -> server  {"type":"hello","id":"OBS3"}   {"type":"hb"}
  server -> observer  {"type":"welcome","hb_interval":2,"hb_timeout":6}
                      {"type":"tally","state":"PROGRAM|PREVIEW|NOT_LIVE|ATEM_OFFLINE","input":3}
                      {"type":"hb_ack"}   {"type":"error","message":"..."}
"""
import asyncio
import json
import ipaddress
import logging
import socket
import threading
import time
import uuid

import aiohttp
from aiohttp import web, WSMsgType

from atem_controller import make_atem
from vmix_controller import VmixSource
from config_manager import OBS_IDS, find_duplicates, resource_path
from tally_engine import compute_all, heartbeat_status

log = logging.getLogger("network")
DISCOVERY_PORT = 8766
DISCOVERY_MAGIC = "BHAVEN_OBS_TALLY_CONTROLLER"


def detect_lan_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))        # no packet is sent
        return s.getsockname()[0]
    except OSError:
        try:
            return socket.gethostbyname(socket.gethostname())
        except OSError:
            return "127.0.0.1"
    finally:
        s.close()


def input_label(value):
    return "-" if value is None else (f"Input {value}" if 1 <= value <= 40 else f"Source {value}")


class Slot:
    def __init__(self, oid):
        self.id = oid
        self.ws = None
        self.remote_ip = ""
        self.last_seen = 0.0
        self.last_sent = None
        self.tally = {"state": "ATEM_OFFLINE", "input": None}

    @property
    def connected(self):
        return self.ws is not None and not self.ws.closed


class TallyServer:
    def __init__(self, cfg_mgr, atem_factory=make_atem):
        self.cfg = cfg_mgr
        self._atem_factory = atem_factory
        self.atem = None
        self.vmix = VmixSource()
        self.vmix.set_listener(self._on_atem_change)
        self.slots = {oid: Slot(oid) for oid in OBS_IDS}
        self.dashboards = set()
        self.running = False
        self.last_error = ""
        self._bound = None
        self.loop = None
        self.thread = None
        self._stop_event = None
        self._started = threading.Event()
        self._controller_id = str(uuid.uuid4())
        self._discovery_task = None

    # ------------------------------------------------------------ ATEM
    def start_atem(self):
        cfg = self.cfg.get()
        source = cfg.get("source", "atem")
        if source == "vmix":
            if self.atem:
                self.atem.stop()
            self.vmix.start(cfg["vmix"]["ip"], cfg["vmix"]["port"], cfg["vmix"]["output"])
        else:
            self.vmix.stop()
            c = cfg["atem"]
            mode = "simulator" if source == "simulator" else c["mode"]
            if self.atem is None or self.atem.source != mode:
                if self.atem:
                    self.atem.stop()
                self.atem = self._atem_factory(mode)
                self.atem.set_listener(self._on_atem_change)
            self.atem.start(c["ip"], c["me"])

    def _snapshot(self):
        cfg = self.cfg.get()
        return self.vmix.snapshot() if cfg.get("source") == "vmix" else (
            self.atem.snapshot() if self.atem else {
                "source": cfg["atem"]["mode"], "online": False, "ip": cfg["atem"]["ip"],
                "me": cfg["atem"]["me"], "program": None, "preview": None, "error": "Starting up..."})

    def _on_atem_change(self, _snapshot):
        loop = self.loop
        if loop and self.running:
            try:
                loop.call_soon_threadsafe(self._push_all)
            except RuntimeError:
                pass

    # ---------------------------------------------------------- lifecycle
    def start(self):
        if self.running:
            return True
        self.last_error = ""
        self._started.clear()
        self.thread = threading.Thread(target=self._run, name="tally-server", daemon=True)
        self.thread.start()
        self._started.wait(10)
        return self.running

    def stop(self):
        loop, ev = self.loop, self._stop_event
        if self.running and loop and ev:
            loop.call_soon_threadsafe(ev.set)
        if self.thread:
            self.thread.join(10)

    def shutdown(self):
        self.stop()
        if self.atem:
            self.atem.stop()
        self.vmix.stop()

    def restart(self):
        """Safe to call from inside a request: does the work on a helper thread."""
        def work():
            time.sleep(0.4)
            self.stop()
            self.start()
        threading.Thread(target=work, daemon=True).start()

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)
        try:
            self.loop.run_until_complete(self._serve())
        except Exception as e:
            self.last_error = f"Server crashed: {e}"
            log.exception("Server crashed")
        finally:
            self.running = False
            self._started.set()
            self.loop.close()

    async def _serve(self):
        s = self.cfg.get()["server"]
        runner = web.AppRunner(self._build_app())
        await runner.setup()
        try:
            await web.TCPSite(runner, s["bind"], s["port"]).start()
        except OSError as e:
            self.last_error = (f"Couldn't open port {s['port']} on {s['bind']} ({e.strerror or e}). "
                               "Is another copy already running, or is the port taken?")
            log.error(self.last_error)
            await runner.cleanup()
            return
        self._bound = (s["bind"], s["port"])
        self._stop_event = asyncio.Event()
        self.running = True
        log.info("Server listening on %s:%s", s["bind"], s["port"])
        self._started.set()
        monitor = asyncio.create_task(self._monitor())
        self._discovery_task = asyncio.create_task(self._announce_controller())
        await self._stop_event.wait()
        self.running = False
        monitor.cancel()
        if self._discovery_task:
            self._discovery_task.cancel()
            self._discovery_task = None
        for slot in self.slots.values():
            if slot.connected:
                await slot.ws.close()
        for d in list(self.dashboards):
            await d.close()
        await runner.cleanup()
        log.info("Server stopped")

    # --------------------------------------------------------------- app
    def _build_app(self):
        app = web.Application()
        app.router.add_get("/", self._page("templates/dashboard.html"))
        app.router.add_get("/settings", self._page("templates/settings.html"))
        app.router.add_get("/api/status", self.h_status)
        app.router.add_get("/api/config", self.h_get_config)
        app.router.add_post("/api/config", self.h_set_config)
        app.router.add_post("/api/observer/assign", self.h_assign_observer)
        app.router.add_post("/api/atem/reconnect", self.h_reconnect)
        app.router.add_post("/api/atem/discover", self.h_discover_atem)
        app.router.add_post("/api/server/restart", self.h_restart)
        app.router.add_post("/api/sim", self.h_sim)
        app.router.add_get("/ws/observer", self.ws_observer)
        app.router.add_get("/ws/dashboard", self.ws_dashboard)
        app.router.add_static("/static", resource_path("static"))
        return app

    @staticmethod
    def _page(rel):
        async def handler(_request):
            return web.FileResponse(resource_path(rel), headers={"Cache-Control": "no-cache"})
        return handler

    # ------------------------------------------------------------ status
    def status(self):
        cfg = self.cfg.get()
        snap = self._snapshot()
        if cfg.get("source") == "vmix":
            tallies = self._vmix_tallies(cfg, snap)
        else:
            tallies = compute_all(cfg["observers"], snap["program"], snap["preview"], snap["online"])
        now = time.time()
        hb = cfg["heartbeat"]
        observers = []
        for oid in OBS_IDS:
            slot = self.slots[oid]
            conn = heartbeat_status(slot.last_seen, now, hb["interval"], slot.connected)
            observers.append({
                "id": oid, "input": cfg["observers"][oid]["input"], "vmix_input_number": tallies[oid].get("input"),
                "vmix_input_label": next((x.get("title", "") for x in snap.get("inputs", []) if str(x.get("number")) == str(tallies[oid].get("input"))), ""),
                "camera_name": cfg["observers"][oid]["camera_name"], "pc_label": cfg["observers"][oid]["pc_ip"],
                "remote_ip": slot.remote_ip if slot.connected else "", "connection": conn,
                "state": tallies[oid]["state"],
                "age": round(now - slot.last_seen, 1) if slot.last_seen else None})
        s = cfg["server"]
        ip = s["advertised_ip"] or detect_lan_ip()
        return {
            "now": now,
            "atem": dict(snap, program_label=input_label(snap["program"]), preview_label=input_label(snap["preview"])),
            "vmix": dict(snap, program_label=input_label(snap["program"]), preview_label=input_label(snap["preview"])) if cfg.get("source") == "vmix" else {}, 
            "source": cfg.get("source", "atem"),
            "server": {"running": self.running, "bind": s["bind"], "port": s["port"], "ip": ip,
                       "url": f"http://{ip}:{s['port']}", "error": self.last_error,
                       "restart_needed": self._bound is not None and self._bound != (s["bind"], s["port"])},
            "observers": observers,
            "connected_count": sum(1 for o in observers if o["connection"] in ("online", "late")),
            "duplicates": {str(k): v for k, v in find_duplicates(cfg["observers"]).items()},
        }

    async def _broadcast(self):
        if not self.dashboards:
            return
        payload = json.dumps({"type": "status", **self.status()})
        for d in list(self.dashboards):
            try:
                await d.send_str(payload)
            except (ConnectionResetError, RuntimeError):
                self.dashboards.discard(d)

    @staticmethod
    def _vmix_tallies(cfg, snap):
        result = {}
        inputs = snap.get("inputs", [])
        for oid, observer in cfg["observers"].items():
            mapped = str(observer.get("vmix_input", "")).strip()
            match = next((x for x in inputs if mapped and (mapped == str(x.get("number")) or mapped == x.get("key"))), None)
            number = int(match["number"]) if match and str(match.get("number", "")).isdigit() else None
            if not snap.get("online") or number is None:
                state = "ATEM_OFFLINE" if not snap.get("online") else "NOT_LIVE"
            elif number == snap.get("program"):
                state = "PROGRAM"
            elif number == snap.get("preview"):
                state = "PREVIEW"
            else:
                state = "NOT_LIVE"
            result[oid] = {"state": state, "input": number}
        return result

    def _push_all(self):
        cfg = self.cfg.get()
        snap = self._snapshot()
        if cfg.get("source") == "vmix":
            tallies = self._vmix_tallies(cfg, snap)
        else:
            tallies = compute_all(cfg["observers"], snap["program"], snap["preview"], snap["online"])
        for oid, slot in self.slots.items():
            slot.tally = {**tallies[oid], "camera_name": cfg["observers"][oid]["camera_name"]}
            if slot.connected:
                asyncio.ensure_future(self._send_tally(slot))
        asyncio.ensure_future(self._broadcast())

    async def _send_tally(self, slot, force=False):
        key = (slot.tally["state"], slot.tally["input"], slot.tally.get("camera_name"))
        if not force and key == slot.last_sent:
            return
        slot.last_sent = key
        try:
            await slot.ws.send_json({"type": "tally", "id": slot.id, **slot.tally})
        except (ConnectionResetError, RuntimeError):
            log.debug("%s went away while sending", slot.id)

    async def _announce_controller(self):
        """Advertise this controller on the local broadcast domain for zero-IP setup."""
        s = self.cfg.get()["server"]
        port = int(s["port"])
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1)
            sock.setblocking(False)
            while self.running:
                ip = s.get("advertised_ip") or detect_lan_ip()
                payload = json.dumps({"service": DISCOVERY_MAGIC, "controller_id": self._controller_id,
                                      "ip": ip, "port": port, "name": "Bhaven OBS Tally Controller"}).encode("utf-8")
                try:
                    await asyncio.get_running_loop().sock_sendto(sock, payload, ("255.255.255.255", DISCOVERY_PORT))
                except OSError as e:
                    log.debug("Controller discovery beacon failed: %s", e)
                await asyncio.sleep(2.0)
                s = self.cfg.get()["server"]
                port = int(s["port"])
        finally:
            sock.close()

    async def _monitor(self):
        """Once a second: drop observers whose heartbeat went stale, refresh dashboards."""
        while True:
            await asyncio.sleep(1)
            timeout = self.cfg.get()["heartbeat"]["timeout"]
            now = time.time()
            for slot in self.slots.values():
                if slot.connected and now - slot.last_seen > timeout:
                    log.warning("%s: no heartbeat for %.0fs, dropping it", slot.id, now - slot.last_seen)
                    await slot.ws.close()
            await self._broadcast()

    # --------------------------------------------------------- websockets
    async def ws_observer(self, request):
        ws = web.WebSocketResponse(max_msg_size=64 * 1024)
        await ws.prepare(request)
        slot = None
        try:
            async for msg in ws:
                if msg.type != WSMsgType.TEXT:
                    continue
                try:
                    data = json.loads(msg.data)
                except ValueError:
                    continue
                kind = data.get("type")
                if kind == "hello":
                    oid = str(data.get("id", "")).upper()
                    if oid not in self.slots:
                        await ws.send_json({"type": "error", "message": f"'{oid}' isn't one of OBS1 to OBS6."})
                        await ws.close()
                        break
                    slot = self.slots[oid]
                    old = slot.ws
                    remote_ip = request.remote or ""
                    if old is not None and not old.closed and slot.remote_ip and remote_ip and slot.remote_ip != remote_ip:
                        await ws.send_json({"type": "error", "message": f"{oid} is already registered from another PC ({slot.remote_ip}). Reassign this PC in the Controller first."})
                        await ws.close()
                        break
                    slot.ws, slot.remote_ip, slot.last_seen, slot.last_sent = ws, remote_ip, time.time(), None
                    if old is not None and old is not ws and not old.closed:
                        await old.close()
                    hb = self.cfg.get()["heartbeat"]
                    await ws.send_json({"type": "welcome", "hb_interval": hb["interval"], "hb_timeout": hb["timeout"]})
                    log.info("%s connected from %s", oid, slot.remote_ip)
                    self._push_all()
                    await self._send_tally(slot, force=True)
                elif kind == "hb" and slot is not None and slot.ws is ws:
                    slot.last_seen = time.time()
                    await ws.send_json({"type": "hb_ack"})
        finally:
            if slot is not None and slot.ws is ws:
                slot.ws = None
                log.info("%s disconnected", slot.id)
                asyncio.ensure_future(self._broadcast())
        return ws

    async def ws_dashboard(self, request):
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        self.dashboards.add(ws)
        try:
            await ws.send_str(json.dumps({"type": "status", **self.status()}))
            async for _ in ws:
                pass
        finally:
            self.dashboards.discard(ws)
        return ws

    # --------------------------------------------------------------- REST
    async def h_status(self, _r):
        return web.json_response(self.status())

    async def h_get_config(self, _r):
        return web.json_response(self.cfg.get())

    async def h_set_config(self, request):
        try:
            raw = await request.json()
        except ValueError:
            return web.json_response({"errors": ["That didn't arrive as proper JSON."]}, status=400)
        old = self.cfg.get()
        new, errors, warnings = self.cfg.update(raw)
        if errors:
            return web.json_response({"errors": errors, "warnings": warnings}, status=400)
        if new.get("source") != old.get("source") or new["atem"] != old["atem"] or new["vmix"] != old["vmix"]:
            await asyncio.get_running_loop().run_in_executor(None, self.start_atem)
        for slot in self.slots.values():
            slot.last_sent = None
        self._push_all()
        return web.json_response({"ok": True, "warnings": warnings, "restart_needed": self.status()["server"]["restart_needed"]})

    async def h_assign_observer(self, request):
        try:
            data = await request.json()
            old_id, new_id = str(data.get("from", "")).upper(), str(data.get("to", "")).upper()
        except Exception:
            return web.json_response({"ok": False, "error": "Send from and to observer IDs."}, status=400)
        if old_id not in self.slots or new_id not in self.slots or old_id == new_id:
            return web.json_response({"ok": False, "error": "Choose two different IDs from OBS1 to OBS6."}, status=400)
        target = self.slots[new_id]
        if target.connected:
            return web.json_response({"ok": False, "error": f"{new_id} is already connected. Disconnect it before reassignment."}, status=409)
        slot = self.slots[old_id]
        if not slot.connected:
            return web.json_response({"ok": False, "error": f"{old_id} is not connected."}, status=404)
        await slot.ws.send_json({"type": "reassign", "id": new_id})
        return web.json_response({"ok": True, "message": f"Asked the connected PC to become {new_id}. It will reconnect using the new identity."})

    async def h_discover_atem(self, _r):
        """Find likely ATEM switchers by checking TCP/9910 on the local /24 only."""
        local_ip = detect_lan_ip()
        try:
            net = ipaddress.ip_network(f"{local_ip}/24", strict=False)
        except ValueError:
            return web.json_response({"ok": False, "candidates": [], "message": "Could not determine the local IPv4 subnet. Enter the ATEM IP manually."})
        sem = asyncio.Semaphore(48)
        async def probe(addr):
            async with sem:
                try:
                    _reader, writer = await asyncio.wait_for(asyncio.open_connection(str(addr), 9910), timeout=0.25)
                    writer.close()
                    try:
                        await writer.wait_closed()
                    except Exception:
                        pass
                    return str(addr)
                except (OSError, asyncio.TimeoutError):
                    return None
        candidates = await asyncio.gather(*(probe(addr) for addr in net.hosts()))
        found = [x for x in candidates if x]
        message = "Found possible ATEM device(s). Select the correct address and test the connection." if found else "No ATEM found on this local /24. Confirm the ATEM IP manually; VLANs or firewall rules can block discovery."
        return web.json_response({"ok": True, "candidates": found, "message": message})

    async def h_reconnect(self, _r):
        await asyncio.get_running_loop().run_in_executor(None, self.start_atem)
        return web.json_response({"ok": True})

    async def h_restart(self, _r):
        self.restart()
        return web.json_response({"ok": True, "message": "Restarting. The page will reconnect by itself."})

    async def h_sim(self, request):
        if not self.atem or self.atem.source != "simulator" or self.cfg.get().get("source") not in ("simulator",):
            return web.json_response({"errors": ["Simulator mode is off. Real ATEM data can't be faked."]}, status=400)
        d = await request.json()
        self.atem.simulate(program=d.get("program"), preview=d.get("preview"), online=d.get("online"))
        return web.json_response({"ok": True})


# =========================================================== observer side
class ObserverLink:
    """Async client. Call run() inside an event loop; stop() from that same loop."""

    def __init__(self, observer_id, host, port, on_tally, on_conn, on_identity=None):
        self.id, self.host, self.port = observer_id, host, port
        self.on_identity = on_identity or (lambda _id: None)
        self.auto_discovery = not bool(host)
        self.on_tally, self.on_conn = on_tally, on_conn      # on_tally(state, input) / on_conn(bool, detail)
        self.hb_interval, self.hb_timeout = 2.0, 6.0
        self.url = f"http://{host}:{port}/ws/observer" if host else ""
        self._stop = None
        self._ws = None
        self._connected = None
        self._last_detail = ""

    def _conn(self, ok, detail=""):
        if ok != self._connected or detail != self._last_detail:
            if ok != self._connected or ok is False:
                (log.info if ok else log.warning)("%s: %s", self.id, detail or ("connected" if ok else "disconnected"))
        self._connected, self._last_detail = ok, detail
        self.on_conn(ok, detail)

    def stop(self):
        if self._stop:
            self._stop.set()
        if self._ws is not None and not self._ws.closed:
            asyncio.ensure_future(self._ws.close())

    async def run(self):
        self._stop = asyncio.Event()
        delay = 1.0
        while not self._stop.is_set():
            got_tally = False
            try:
                if not self.host:
                    found = await self._discover_controller()
                    if not found:
                        self._conn(False, "Searching this LAN for the Bhaven OBS Tally Controller...")
                        await asyncio.sleep(2.0)
                        continue
                    self.host, self.port = found
                    self.url = f"http://{self.host}:{self.port}/ws/observer"
                    log.info("Discovered controller at %s:%s", self.host, self.port)
                got_tally = await self._session()
            except asyncio.CancelledError:
                raise
            except aiohttp.ClientConnectorError:
                self._conn(False, f"Can't reach {self.host}:{self.port}. Check the controller's IP, that it is running, and the firewall.")
            except Exception as e:
                self._conn(False, f"Connection problem: {e}")
            if self._stop.is_set():
                break
            if self._connected:
                self._conn(False, "Lost the controller, trying again.")
            if getattr(self, "auto_discovery", False):
                self.host = ""
                self.url = ""
            delay = 1.0 if got_tally else min(delay * 1.5, 5.0)
            try:
                await asyncio.wait_for(self._stop.wait(), delay)
            except asyncio.TimeoutError:
                pass
        self._conn(False, "Stopped")

    async def _discover_controller(self):
        """Listen for the controller's UDP beacon. Works on the same LAN/VLAN."""
        sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
        try:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            sock.bind(("", DISCOVERY_PORT))
            sock.setblocking(False)
            end = asyncio.get_running_loop().time() + 3.0
            while not self._stop.is_set() and asyncio.get_running_loop().time() < end:
                try:
                    data, _addr = await asyncio.wait_for(asyncio.get_running_loop().sock_recvfrom(sock, 4096), 0.5)
                    payload = json.loads(data.decode("utf-8"))
                    if payload.get("service") == DISCOVERY_MAGIC:
                        ip, port = str(payload.get("ip", "")), int(payload.get("port", self.port))
                        if ip and 1024 <= port <= 65535:
                            return ip, port
                except asyncio.TimeoutError:
                    continue
                except (ValueError, OSError, UnicodeDecodeError):
                    continue
            return None
        finally:
            sock.close()

    async def _session(self):
        timeout = aiohttp.ClientTimeout(total=None, sock_connect=4)
        async with aiohttp.ClientSession(timeout=timeout) as s:
            async with s.ws_connect(self.url) as ws:
                self._ws = ws
                await ws.send_json({"type": "hello", "id": self.id})
                beat = asyncio.create_task(self._heartbeat(ws))
                got_tally = False
                try:
                    while not self._stop.is_set():
                        try:
                            msg = await asyncio.wait_for(ws.receive(), self.hb_timeout)
                        except asyncio.TimeoutError:
                            self._conn(False, f"Controller silent for {self.hb_timeout:.0f}s")
                            return got_tally
                        if msg.type == WSMsgType.TEXT:
                            d = json.loads(msg.data)
                            t = d.get("type")
                            if t == "welcome":
                                self.hb_interval = float(d.get("hb_interval", 2.0))
                                self.hb_timeout = float(d.get("hb_timeout", 6.0))
                            elif t == "tally":
                                got_tally = True
                                self._conn(True, "")
                                self.on_tally(d["state"], d.get("input"))
                            elif t == "reassign":
                                new_id = str(d.get("id", "")).upper()
                                if new_id in OBS_IDS:
                                    self.id = new_id
                                    self.on_identity(new_id)
                                    self.on_tally("NOT_LIVE", None)
                                    self._conn(False, f"Reassigned as {new_id}; reconnecting.")
                                    return got_tally
                            elif t == "error":
                                self._conn(False, d.get("message", "Controller refused us"))
                                return False
                        elif msg.type in (WSMsgType.CLOSE, WSMsgType.CLOSING, WSMsgType.CLOSED, WSMsgType.ERROR):
                            return got_tally
                finally:
                    beat.cancel()
                    self._ws = None
        return False

    async def _heartbeat(self, ws):
        while True:
            await asyncio.sleep(self.hb_interval)
            try:
                await ws.send_json({"type": "hb"})
            except (ConnectionResetError, RuntimeError):
                return
