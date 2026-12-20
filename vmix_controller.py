"""Read-only vMix API source. Only mapped observer inputs can produce tally."""
import logging, threading, time, urllib.request, xml.etree.ElementTree as ET

log = logging.getLogger("vmix")

class VmixSource:
    source = "vmix"
    def __init__(self):
        self._lock = threading.RLock()
        self._listener = None
        self._online = False
        self._error = "vMix has not been configured."
        self._ip = ""
        self._port = 8088
        self._program = None
        self._preview = None
        self._inputs = []
        self._stop = threading.Event()
        self._thread = None
        self._output = "Output 1"

    def set_listener(self, callback): self._listener = callback

    def start(self, ip, port=8088, output="Output 1"):
        self.stop()
        with self._lock:
            self._ip, self._port, self._output = str(ip).strip(), int(port), str(output)
            self._error = "Enter the vMix PC IP address in Settings." if not self._ip else "Connecting to vMix API..."
        if not self._ip: return
        self._stop.clear()
        self._thread = threading.Thread(target=self._poll, name="vmix-api-reader", daemon=True)
        self._thread.start()

    def stop(self):
        self._stop.set()
        t = self._thread
        if t and t.is_alive() and t is not threading.current_thread(): t.join(2)
        self._thread = None
        with self._lock:
            self._online = False
            self._program = self._preview = None

    def reconnect(self): self.start(self._ip, self._port, self._output)

    def snapshot(self):
        with self._lock:
            return {"source": "vmix", "online": self._online, "ip": self._ip,
                    "port": self._port, "output": self._output, "program": self._program,
                    "preview": self._preview, "inputs": list(self._inputs), "error": self._error}

    def _poll(self):
        url = f"http://{self._ip}:{self._port}/api/"
        while not self._stop.is_set():
            try:
                req = urllib.request.Request(url, headers={"User-Agent": "BhavenOBSTally/1.0"})
                with urllib.request.urlopen(req, timeout=2.5) as response:
                    raw = response.read(2_000_000)
                root = ET.fromstring(raw)
                # vMix's standard API exposes the main active/preview input.
                # It does not guarantee independent Program/Preview for every output bus.
                active = root.findtext("active")
                preview = root.findtext("preview")
                inputs = []
                for node in root.findall("./inputs/input"):
                    inputs.append({"number": node.get("number", ""),
                                   "key": node.get("key", ""),
                                   "title": node.get("title", ""),
                                   "type": node.get("type", "")})
                prog = int(active) if active and active.isdigit() else None
                prev = int(preview) if preview and preview.isdigit() else None
                with self._lock:
                    changed = (not self._online or prog != self._program or prev != self._preview or inputs != self._inputs)
                    self._online, self._error = True, ""
                    self._program, self._preview, self._inputs = prog, prev, inputs
                if changed and self._listener: self._listener(self.snapshot())
            except Exception as e:
                with self._lock:
                    changed = self._online
                    self._online, self._program, self._preview = False, None, None
                    self._error = f"Cannot read vMix API at {url}: {e}"
                if changed and self._listener: self._listener(self.snapshot())
                log.warning("vMix API read failed: %s", e)
            self._stop.wait(0.25)
