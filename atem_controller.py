"""ATEM side of things. READ-ONLY.

Real mode uses the PyATEMMax library (pip name: PyATEMMax). The only things we
touch are: connect(), disconnect(), registerEvent(), connected,
programInput[me].videoSource and previewInput[me].videoSource.
We never call any set*/exec* method, so we can't change the switcher.
(tests/test_atem_readonly.py checks that automatically.)

M/E numbering: the library counts from zero, so M/E 1 -> index 0, M/E 2 -> index 1.

Simulator mode is a separate class. Its snapshots say source="simulator" and the
dashboard shows a big banner, so it can't be mistaken for real data.
"""
import logging
import threading
import time

log = logging.getLogger("atem")
_UNSET = object()


class AtemSource:
    source = "base"

    def __init__(self):
        self._lock = threading.RLock()
        self._listener = None
        self._online = False
        self._program = None
        self._preview = None
        self._ip = ""
        self._me = 2
        self._since = time.time()
        self._fatal = ""

    def set_listener(self, callback):
        """callback(snapshot) is called from a worker thread whenever online/program/preview change."""
        self._listener = callback

    def _set(self, online=_UNSET, program=_UNSET, preview=_UNSET):
        with self._lock:
            before = (self._online, self._program, self._preview)
            if online is not _UNSET:
                self._online = online
            if program is not _UNSET:
                self._program = program
            if preview is not _UNSET:
                self._preview = preview
            changed = before != (self._online, self._program, self._preview)
        if changed and self._listener:
            try:
                self._listener(self.snapshot())
            except Exception:
                log.exception("Tally listener crashed")

    def snapshot(self):
        with self._lock:
            error = ""
            if not self._online:
                waited = int(time.time() - self._since)
                if self._fatal:
                    error = self._fatal
                elif self.source == "real" and not self._ip:
                    error = "No ATEM IP address set yet. Add one in Settings."
                elif self.source == "real":
                    error = (f"Calling the ATEM at {self._ip}..." if waited < 8 else
                             f"No answer from {self._ip} for {waited}s. Check the cable, the IP, and that this PC "
                             "is on the same network as the ATEM.")
            return {"source": self.source, "online": self._online, "ip": self._ip, "me": self._me,
                    "program": self._program, "preview": self._preview, "error": error}

    def start(self, ip, me): raise NotImplementedError
    def stop(self): raise NotImplementedError

    def reconnect(self):
        self.start(self._ip, self._me)


class RealAtem(AtemSource):
    source = "real"

    def __init__(self):
        super().__init__()
        self._sw = None

    def start(self, ip, me):
        self.stop()
        with self._lock:
            self._ip, self._me, self._since, self._fatal = ip, me, time.time(), ""
        if not ip:
            log.warning("No ATEM IP configured, not connecting")
            return
        try:
            import PyATEMMax
        except ImportError:
            self._fatal = "The PyATEMMax library is missing. Run: pip install PyATEMMax"
            log.error(self._fatal)
            return
        sw = PyATEMMax.ATEMMax()
        ev = sw.atem.events
        sw.registerEvent(ev.connect, lambda p, s=sw: self._on_connect(s))
        sw.registerEvent(ev.disconnect, lambda p, s=sw: self._on_disconnect(s))
        sw.registerEvent(ev.receive, lambda p, s=sw: self._on_receive(s, p))
        self._sw = sw
        try:
            sw.connect(ip, connTimeout=5)   # non-blocking; the library reconnects by itself
            log.info("Calling ATEM at %s, tally from M/E %d", ip, me)
        except Exception as e:
            self._fatal = f"Couldn't start the ATEM connection: {e}"
            log.exception("ATEM connect failed")

    def stop(self):
        sw, self._sw = self._sw, None
        if sw is not None:
            try:
                sw.disconnect()
            except Exception:
                log.exception("Error while closing the ATEM connection")
        self._set(online=False, program=None, preview=None)

    def _read(self, sw):
        if sw is not self._sw:
            return
        idx = self._me - 1
        try:
            prog = sw.programInput[idx].videoSource.value
            prev = sw.previewInput[idx].videoSource.value
        except Exception:
            log.exception("Couldn't read Program/Preview")
            return
        self._set(online=bool(sw.connected) and prog is not None, program=prog, preview=prev)

    def _on_connect(self, sw):
        if sw is self._sw:
            log.info("ATEM connected")
            self._since = time.time()
            self._read(sw)

    def _on_disconnect(self, sw):
        if sw is self._sw:
            log.warning("ATEM connection lost, library is retrying")
            self._since = time.time()
            self._set(online=False, program=None, preview=None)

    def _on_receive(self, sw, params):
        if params.get("cmd") in ("PrgI", "PrvI"):
            self._read(sw)


class SimulatedAtem(AtemSource):
    """Pretend switcher for testing the dashboard and the network. NOT real data."""
    source = "simulator"

    def start(self, ip, me):
        with self._lock:
            self._ip, self._me, self._since = ip, me, time.time()
        self._set(online=True, program=1, preview=2)
        log.warning("SIMULATOR MODE: tally data is made up, not from an ATEM")

    def stop(self):
        pass

    def reconnect(self):
        self._set(online=True)

    def simulate(self, program=None, preview=None, online=None):
        if online is not None:
            self._set(online=online, program=self._program if online else None,
                      preview=self._preview if online else None)
            if online and self._program is None:
                self._set(program=1, preview=2)
        if program is not None:
            self._set(program=int(program))
        if preview is not None:
            self._set(preview=int(preview))


def make_atem(mode):
    return SimulatedAtem() if mode == "simulator" else RealAtem()
