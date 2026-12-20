"""Real WebSocket traffic on localhost with the SIMULATOR as the ATEM (no hardware needed)."""
import asyncio, json, os, socket, tempfile, unittest

import aiohttp

from config_manager import ConfigManager, OBS_IDS
from network_manager import TallyServer, ObserverLink


def free_port():
    s = socket.socket(); s.bind(("127.0.0.1", 0)); p = s.getsockname()[1]; s.close(); return p


async def until(cond, timeout=8.0):
    end = asyncio.get_event_loop().time() + timeout
    while asyncio.get_event_loop().time() < end:
        if cond():
            return True
        await asyncio.sleep(0.05)
    return False


class Fleet:
    """Six ObserverLink clients like six observer PCs."""
    def __init__(self, port):
        self.state, self.up, self.links, self.tasks = {}, {}, {}, []
        for oid in OBS_IDS:
            link = ObserverLink(oid, "127.0.0.1", port,
                                on_tally=lambda s, i, o=oid: self.state.__setitem__(o, s),
                                on_conn=lambda ok, d, o=oid: self.up.__setitem__(o, ok))
            self.links[oid] = link

    def start(self):
        self.tasks = [asyncio.create_task(l.run()) for l in self.links.values()]

    async def stop(self):
        for l in self.links.values():
            l.stop()
        await asyncio.gather(*self.tasks, return_exceptions=True)


class NetworkTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.cfgm = ConfigManager(os.path.join(self.tmp.name, "config.json"))
        cfg = self.cfgm.get()
        cfg["atem"]["mode"] = "simulator"
        cfg["server"].update(bind="127.0.0.1", port=free_port())
        cfg["heartbeat"].update(interval=0.5, timeout=1.5)
        self.assertEqual(self.cfgm.update(cfg)[1], [])
        self.port = cfg["server"]["port"]
        self.srv = TallyServer(self.cfgm)
        self.srv.start_atem()
        self.assertTrue(self.srv.start())
        self.fleet = Fleet(self.port)

    async def asyncTearDown(self):
        await self.fleet.stop()
        await asyncio.get_running_loop().run_in_executor(None, self.srv.shutdown)
        self.tmp.cleanup()

    async def test_six_clients_and_tally_changes(self):
        f, sim = self.fleet, self.srv.atem
        f.start()
        self.assertTrue(await until(lambda: len(f.state) == 6), "all six observers should connect")
        self.assertEqual(self.srv.status()["connected_count"], 6)
        self.assertEqual((f.state["OBS1"], f.state["OBS2"], f.state["OBS3"]), ("PROGRAM", "PREVIEW", "NOT_LIVE"))

        sim.simulate(program=3)                                  # direct cut
        self.assertTrue(await until(lambda: f.state["OBS3"] == "PROGRAM" and f.state["OBS1"] == "NOT_LIVE"))
        sim.simulate(preview=5)                                  # preview change
        self.assertTrue(await until(lambda: f.state["OBS5"] == "PREVIEW" and f.state["OBS2"] == "NOT_LIVE"))
        sim.simulate(program=5, preview=3)                       # transition result
        self.assertTrue(await until(lambda: f.state["OBS5"] == "PROGRAM" and f.state["OBS3"] == "PREVIEW"))

    async def test_remap_over_http_and_duplicate_warning(self):
        f, sim = self.fleet, self.srv.atem
        f.start(); await until(lambda: len(f.state) == 6)
        cfg = self.cfgm.get(); cfg["observers"]["OBS1"]["input"] = 9; cfg["observers"]["OBS2"]["input"] = 9
        async with aiohttp.ClientSession() as s:
            r = await s.post(f"http://127.0.0.1:{self.port}/api/config", json=cfg)
            body = await r.json()
            self.assertEqual(r.status, 200); self.assertEqual(len(body["warnings"]), 1)
            bad = dict(cfg, atem={"mode": "real", "ip": "banana", "me": 2})
            r = await s.post(f"http://127.0.0.1:{self.port}/api/config", json=bad)
            self.assertEqual(r.status, 400)
        sim.simulate(program=9)
        self.assertTrue(await until(lambda: f.state["OBS1"] == "PROGRAM" and f.state["OBS2"] == "PROGRAM"))

    async def test_atem_offline_never_shows_not_live(self):
        f, sim = self.fleet, self.srv.atem
        f.start(); await until(lambda: len(f.state) == 6)
        sim.simulate(online=False)
        self.assertTrue(await until(lambda: set(f.state.values()) == {"ATEM_OFFLINE"}))
        sim.simulate(online=True)
        self.assertTrue(await until(lambda: f.state["OBS1"] == "PROGRAM"))

    async def test_server_down_and_clients_reconnect(self):
        f = self.fleet
        f.start(); await until(lambda: len(f.state) == 6)
        await asyncio.get_running_loop().run_in_executor(None, self.srv.stop)
        self.assertTrue(await until(lambda: not any(f.up.values())), "clients must notice the server is gone")
        self.assertTrue(await asyncio.get_running_loop().run_in_executor(None, self.srv.start))
        self.assertTrue(await until(lambda: all(f.up.values()), 12), "clients must reconnect on their own")

    async def test_stale_heartbeat_is_dropped(self):
        async with aiohttp.ClientSession() as s:
            ws = await s.ws_connect(f"http://127.0.0.1:{self.port}/ws/observer")
            await ws.send_json({"type": "hello", "id": "OBS4"})          # ...and then goes silent
            self.assertTrue(await until(lambda: self.srv.slots["OBS4"].connected))
            self.assertTrue(await until(lambda: not self.srv.slots["OBS4"].connected, 6), "stale client should be dropped")
            await ws.close()
            st = {o["id"]: o for o in self.srv.status()["observers"]}["OBS4"]
            self.assertEqual(st["connection"], "offline")
            self.assertIsNotNone(st["age"])

    async def test_unknown_observer_id_refused(self):
        async with aiohttp.ClientSession() as s:
            ws = await s.ws_connect(f"http://127.0.0.1:{self.port}/ws/observer")
            await ws.send_json({"type": "hello", "id": "OBS9"})
            msg = json.loads((await ws.receive()).data)
            self.assertEqual(msg["type"], "error")
            await ws.close()

    async def test_wrong_server_address_reports_clearly(self):
        seen = []
        link = ObserverLink("OBS1", "127.0.0.1", free_port(), lambda s, i: None, lambda ok, d: seen.append((ok, d)))
        t = asyncio.create_task(link.run())
        self.assertTrue(await until(lambda: any("Can't reach" in d for _, d in seen), 6))
        link.stop(); await t


if __name__ == "__main__":
    unittest.main()
