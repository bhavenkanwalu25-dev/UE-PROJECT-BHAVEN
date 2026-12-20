"""Headless controller (no window), handy for testing or running on a server.
   python server.py
Press Ctrl+C to stop."""
import time

from config_manager import ConfigManager, setup_logging
from network_manager import TallyServer

if __name__ == "__main__":
    setup_logging("control")
    srv = TallyServer(ConfigManager())
    srv.start_atem()
    if not srv.start():
        raise SystemExit(srv.last_error or "Server didn't start")
    print("Live board:", srv.status()["server"]["url"])
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        srv.shutdown()
