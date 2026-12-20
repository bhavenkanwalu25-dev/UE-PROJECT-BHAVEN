"""The brain: turns ATEM bus selections into a tally state per observer.

Pure functions only, so it is easy to test.

Rules
  mapped input == Program  -> PROGRAM   (Program wins if it is on both buses)
  mapped input == Preview  -> PREVIEW
  anything else            -> NOT_LIVE
  ATEM offline / unknown   -> ATEM_OFFLINE (never pretend it is NOT_LIVE)
"""
PROGRAM, PREVIEW, NOT_LIVE, ATEM_OFFLINE = "PROGRAM", "PREVIEW", "NOT_LIVE", "ATEM_OFFLINE"


def compute_state(mapped_input, program, preview, atem_online):
    if not atem_online or program is None:
        return ATEM_OFFLINE
    if mapped_input == program:
        return PROGRAM
    if preview is not None and mapped_input == preview:
        return PREVIEW
    return NOT_LIVE


def compute_all(observers, program, preview, atem_online):
    """observers = {"OBS1": {"input": 1, ...}} -> {"OBS1": {"state":..., "input":...}}"""
    return {oid: {"state": compute_state(o["input"], program, preview, atem_online), "input": o["input"]}
            for oid, o in observers.items()}


def heartbeat_status(last_seen, now, interval, connected):
    """never / online / late / offline  (late = a couple of beats missed)."""
    if not last_seen:
        return "never"
    if not connected:
        return "offline"
    return "late" if now - last_seen > interval * 2.2 else "online"
