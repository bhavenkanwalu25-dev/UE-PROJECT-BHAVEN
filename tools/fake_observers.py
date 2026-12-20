"""Pretend to be observer PCs without any screens, to check the network side.
   python tools/fake_observers.py 192.168.10.20 8765
Prints every tally change for OBS1..OBS6. Ctrl+C to stop."""
import asyncio, os, sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from network_manager import ObserverLink
from config_manager import OBS_IDS


async def main(host, port):
    links = [ObserverLink(o, host, port, lambda s, i, o=o: print(f"{o}: {s} (input {i})"),
                          lambda ok, d, o=o: print(f"{o}: {'connected' if ok else 'NOT connected'} {d}"))
             for o in OBS_IDS]
    await asyncio.gather(*(l.run() for l in links))

if __name__ == "__main__":
    host = sys.argv[1] if len(sys.argv) > 1 else "127.0.0.1"
    port = int(sys.argv[2]) if len(sys.argv) > 2 else 8765
    try:
        asyncio.run(main(host, port))
    except KeyboardInterrupt:
        pass
