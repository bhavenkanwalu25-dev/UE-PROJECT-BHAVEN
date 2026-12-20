"""Settings for both apps: load, check, and save the JSON files.

Control PC  -> config.json
Observer PC -> observer_config.json
Both live next to the .exe (or next to this file when running from source).
If that folder is read-only (e.g. Program Files) we fall back to %APPDATA%.
"""
import copy
import ipaddress
import json
import logging
import logging.handlers
import os
import re
import sys
import threading

OBS_IDS = [f"OBS{i}" for i in range(1, 7)]
log = logging.getLogger("config")


def resource_path(rel):
    """Where bundled files (templates, static) live, source or PyInstaller exe."""
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, rel)


def data_dir():
    """Writable folder for settings and logs."""
    if getattr(sys, "frozen", False):
        base = os.path.dirname(sys.executable)
    else:
        base = os.path.dirname(os.path.abspath(__file__))
    try:
        probe = os.path.join(base, ".write_test")
        with open(probe, "w") as f:
            f.write("x")
        os.remove(probe)
        return base
    except OSError:
        alt = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "BhavenOBSTally")
        os.makedirs(alt, exist_ok=True)
        return alt


def setup_logging(name):
    """Log to logs/<name>.log (and to the console when there is one)."""
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(name)s: %(message)s", "%H:%M:%S")
    try:
        folder = os.path.join(data_dir(), "logs")
        os.makedirs(folder, exist_ok=True)
        fh = logging.handlers.RotatingFileHandler(
            os.path.join(folder, f"{name}.log"), maxBytes=512_000, backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root.addHandler(fh)
    except OSError:
        pass
    if sys.stderr is not None:          # windowed .exe has no console
        sh = logging.StreamHandler()
        sh.setFormatter(fmt)
        root.addHandler(sh)
    logging.getLogger("aiohttp.access").setLevel(logging.WARNING)


# ---------------------------------------------------------------- helpers
def is_ipv4(value):
    try:
        ipaddress.IPv4Address(str(value).strip())
        return True
    except ValueError:
        return False


def to_int(value):
    if isinstance(value, bool):
        return None
    try:
        return int(str(value).strip())
    except (TypeError, ValueError):
        return None


def deep_merge(base, over):
    """Keep the shape of `base`, take values from `over` where they exist."""
    out = {}
    for key, default in base.items():
        if isinstance(default, dict):
            out[key] = deep_merge(default, over.get(key, {}) if isinstance(over, dict) else {})
        else:
            out[key] = over[key] if isinstance(over, dict) and key in over else copy.deepcopy(default)
    return out


def _atomic_write(path, data):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2)
    os.replace(tmp, path)


# ------------------------------------------------------- control settings
DEFAULT_CONFIG = {
     "source": "atem",
    "atem": {"mode": "real", "ip": "", "me": 2},
    "vmix": {"ip": "", "port": 8088, "output": "Output 1"},
    "server": {"bind": "0.0.0.0", "advertised_ip": "", "port": 8765},
    "heartbeat": {"interval": 2.0, "timeout": 6.0},
    "observers": {oid: {"input": i + 1, "vmix_input": "", "camera_name": f"CAM {i + 1}", "pc_ip": ""} for i, oid in enumerate(OBS_IDS)},
}


def find_duplicates(observers):
    """{atem_input: [OBS ids]} for inputs used by more than one observer."""
    seen = {}
    for oid in OBS_IDS:
        seen.setdefault(observers[oid]["input"], []).append(oid)
    return {k: v for k, v in seen.items() if len(v) > 1}


def validate_config(raw):
    """Returns (clean_config, errors, warnings). Save only when errors is empty."""
    cfg = deep_merge(DEFAULT_CONFIG, raw if isinstance(raw, dict) else {})
    errors, warnings = [], []

    if cfg.get("source", "atem") not in ("atem", "vmix", "simulator"):
        errors.append("Tally source must be ATEM, vMix, or simulator.")
    v = cfg["vmix"]
    v["ip"] = str(v.get("ip", "")).strip()
    if v["ip"] and not (is_ipv4(v["ip"]) or _HOST.match(v["ip"])):
        errors.append("vMix IP/hostname is not valid.")
    v["port"] = to_int(v.get("port", 8088))
    if v["port"] is None or not 1 <= v["port"] <= 65535:
        errors.append("vMix API port must be between 1 and 65535.")
    v["output"] = str(v.get("output", "Output 1"))
    if v["output"] != "Output 1":
        warnings.append("The standard vMix API reports the main Program/Preview. Independent Program/Preview states for other outputs are not assumed.")
    a = cfg["atem"]
    if a["mode"] not in ("real", "simulator"):
        errors.append("Mode has to be either real ATEM or simulator.")
    a["ip"] = str(a["ip"]).strip()
    if a["ip"] and not is_ipv4(a["ip"]):
        errors.append("That ATEM address doesn't look right. It should be four numbers like 192.168.10.240.")
    a["me"] = to_int(a["me"])
    if a["me"] not in (1, 2, 3, 4):
        errors.append("Tally source must be M/E 1, 2, 3 or 4.")

    s = cfg["server"]
    s["bind"] = str(s["bind"]).strip()
    if not is_ipv4(s["bind"]):
        errors.append("Server bind address must be an IPv4 address. Use 0.0.0.0 to listen on every network card.")
    s["advertised_ip"] = str(s["advertised_ip"]).strip()
    if s["advertised_ip"] and not is_ipv4(s["advertised_ip"]):
        errors.append("LAN advertised IP must be an IPv4 address, or empty to auto-detect.")
    s["port"] = to_int(s["port"])
    if s["port"] is None or not 1024 <= s["port"] <= 65535:
        errors.append("Server port must be a number between 1024 and 65535.")

    h = cfg["heartbeat"]
    try:
        h["interval"], h["timeout"] = float(h["interval"]), float(h["timeout"])
        if not 0.5 <= h["interval"] <= 30 or h["timeout"] < h["interval"] * 2:
            raise ValueError
    except (TypeError, ValueError):
        errors.append("Heartbeat interval must be 0.5 to 30 seconds, and the timeout at least twice the interval.")

    for oid in OBS_IDS:
        o = cfg["observers"][oid]
        o["input"] = to_int(o["input"])
        if o["input"] is None or not 1 <= o["input"] <= 40:
            errors.append(f"{oid}: pick an ATEM input between 1 and 40.")
            o["input"] = 1
        o["vmix_input"] = str(o.get("vmix_input", "")).strip()
        o["camera_name"] = str(o.get("camera_name", oid)).strip()[:40] or oid
        o["pc_ip"] = str(o["pc_ip"]).strip()
        if o["pc_ip"] and not is_ipv4(o["pc_ip"]):
            errors.append(f"{oid}: the PC label IP isn't a valid address.")

    for inp, ids in find_duplicates(cfg["observers"]).items():
        warnings.append(f"Input {inp} is assigned to {' and '.join(ids)}. They will light up together.")
    return cfg, errors, warnings


class ConfigManager:
    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "config.json")
        self._lock = threading.RLock()
        self._cfg = None
        self.load()

    def load(self):
        with self._lock:
            if not os.path.exists(self.path):
                self._cfg = copy.deepcopy(DEFAULT_CONFIG)
                self._save()
                log.info("No config.json yet, wrote a fresh one at %s", self.path)
                return
            try:
                with open(self.path, encoding="utf-8") as f:
                    raw = json.load(f)
                cfg, errors, _ = validate_config(raw)
                if errors:
                    raise ValueError("; ".join(errors))
                self._cfg = cfg
            except (OSError, ValueError) as e:
                bad = self.path + ".bad"
                log.error("config.json is unusable (%s). Keeping a copy as %s and starting fresh.", e, bad)
                try:
                    os.replace(self.path, bad)
                except OSError:
                    pass
                self._cfg = copy.deepcopy(DEFAULT_CONFIG)
                self._save()

    def _save(self):
        _atomic_write(self.path, self._cfg)

    def get(self):
        with self._lock:
            return copy.deepcopy(self._cfg)

    def update(self, raw):
        """Validate then save. Returns (config_or_None, errors, warnings)."""
        cfg, errors, warnings = validate_config(raw)
        if errors:
            return None, errors, warnings
        with self._lock:
            self._cfg = cfg
            try:
                self._save()
            except OSError as e:
                return None, [f"Couldn't write {self.path}: {e}"], warnings
        log.info("Settings saved")
        return copy.deepcopy(cfg), [], warnings


# ------------------------------------------------------ observer settings
DEFAULT_OBSERVER = {
    "observer_id": "OBS1", "server_ip": "", "server_port": 8765,
    "autostart": False, "overlay_x": None, "overlay_y": None,
}
_HOST = re.compile(r"^[A-Za-z0-9]([A-Za-z0-9\-.]{0,251}[A-Za-z0-9])?$")


def validate_observer(raw, require_server=True):
    cfg = {k: (raw.get(k, v) if isinstance(raw, dict) else v) for k, v in DEFAULT_OBSERVER.items()}
    errors = []
    cfg["observer_id"] = str(cfg["observer_id"]).upper().strip()
    if cfg["observer_id"] not in OBS_IDS:
        errors.append("Observer ID must be OBS1 to OBS6.")
    cfg["server_ip"] = str(cfg["server_ip"]).strip()
    if cfg["server_ip"]:
        if not (is_ipv4(cfg["server_ip"]) or _HOST.match(cfg["server_ip"])):
            errors.append("Controller address doesn't look right. Use the main PC's IP, like 192.168.10.20.")
    elif require_server:
        errors.append("Leave the controller address empty for automatic LAN discovery, or enter the main PC's IP.")
    cfg["server_port"] = to_int(cfg["server_port"])
    if cfg["server_port"] is None or not 1024 <= cfg["server_port"] <= 65535:
        errors.append("Port must be a number between 1024 and 65535.")
    cfg["autostart"] = bool(cfg["autostart"])
    for k in ("overlay_x", "overlay_y"):
        cfg[k] = to_int(cfg[k])
    return cfg, errors


class ObserverConfigManager:
    def __init__(self, path=None):
        self.path = path or os.path.join(data_dir(), "observer_config.json")
        raw = {}
        self.configured = os.path.exists(self.path)
        try:
            with open(self.path, encoding="utf-8") as f:
                raw = json.load(f)
        except FileNotFoundError:
            pass
        except (OSError, ValueError) as e:
            log.error("observer_config.json unreadable (%s), using defaults", e)
        self.cfg, _ = validate_observer(raw, require_server=False)

    def save(self, cfg=None):
        if cfg is not None:
            self.cfg = cfg
        try:
            _atomic_write(self.path, self.cfg)
            self.configured = True
        except OSError as e:
            log.error("Couldn't save observer settings: %s", e)
