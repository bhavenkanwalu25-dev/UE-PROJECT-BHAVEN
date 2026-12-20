# Troubleshooting

First stop for any problem: the `logs` folder next to the exe (`control.log`, `observer.log`).

**ATEM not connecting** ("Switcher is silent")
* Is an IP typed in Wire it up? Is it exactly the ATEM's IP (ATEM Setup, Network)?
* Can the main PC reach it? Open Command Prompt and run `ping 192.168.10.240` (use your IP).
* PC and ATEM must be on the same subnet (first three numbers match, like 192.168.10.x).
* The ATEM only allows a limited number of control connections. Close ATEM Software Control on other PCs to test.
* Press **Reconnect to the ATEM** on the settings page. The library also retries on its own.

**Observer not connecting** (grey border, CONNECTION LOST)
* Is the controller running and showing "Server is open"?
* Is the address the *main PC's* IP, not `localhost` and not the observer's own? `localhost` only works on the controller PC.
* From the observer PC, open `http://MAIN-PC-IP:8765` in a browser. If the live board doesn't load, it's a network or firewall problem.
* Port in the observer must match the controller's port.

**Incorrect IP address**: the setup window and settings page say what looks wrong. IPs are four numbers 0 to 255 separated by dots.

**Firewall blocking**: run `build\allow_firewall.bat` as administrator on the main PC. Make sure the network profile is **Private**. Some antivirus firewalls need a manual allow rule for TCP 8765.

**Overlay not appearing**
* Look at the tray icon. If you hid the pill, choose **Show overlay**.
* Games in exclusive fullscreen can cover always-on-top windows. Use borderless windowed.
* The saved position may be on a monitor that's no longer connected. It resets to top-right automatically; if not, delete `overlay_x` and `overlay_y` from `observer_config.json`.
* Only one observer app can run per PC. A second launch shows "Already running".

**Incorrect tally state**
* Check **Tally source** (M/E 1, 2, 3 or 4) matches the M/E your producer uses.
* Check the input mapping on Wire it up. Pink rows mean duplicates.
* Remember it follows bus selections. If an input is on both buses, Program is shown.
* "ATEM OFFLINE" means the switcher stopped talking, not that the observer is off air.

**Connection repeatedly dropping**
* Wi-Fi is the usual culprit. Use cables for all six PCs and the main PC.
* A sleeping or power-saving network card: switch off "Allow the computer to turn off this device" in the adapter's power settings.
* If PCs are very busy during games, raise **Gone after** on the settings page to 10 seconds.
* Two PCs with the same observer ID fight each other. The newer one wins; check the logs for "connected twice".

**Overlay appearing in the HDMI/SDI output**
This can't be fixed by software alone. Move the pill to a monitor that isn't carrying the signal to the converter, or use a hardware tally. See the section in README.md, and run the clean-feed test.

**The port is already in use** ("Couldn't open port ...")
Another copy of the controller is running, or something else is using 8765. Close it or change the port in `config.json`, then start again.

**Settings got reset**: if `config.json` was corrupted the app keeps a copy named `config.json.bad` and starts fresh.


## Observer cannot automatically find the controller

- Run `build\allow_firewall.bat` as administrator on the controller and observer PC. It opens UDP 8766 for discovery and TCP 8765 for tally traffic.
- Confirm both PCs are on the same LAN/broadcast domain. Guest Wi-Fi, client isolation, VLANs, VPNs, and managed network policies can block broadcast discovery.
- In Observer setup, enter the controller's IPv4 address manually as a fallback.
- If the controller has multiple network adapters, set the correct observer-facing address in Settings → The server → IP to show observers.

## ATEM discovery finds nothing

The Find ATEM button checks only the controller PC's local IPv4 /24 and TCP port 9910. It is a convenience scan, not guaranteed device identification. If the ATEM is on another subnet or the network filters probes, enter its IP from ATEM Setup manually.
