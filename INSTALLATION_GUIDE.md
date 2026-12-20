# Installation guide (no coding needed)

You'll do this once. Steps 1 and 2 are on any Windows 10/11 PC; the rest is per PC.

## 1. Install Python (build PC only)

1. Get Python 3.11 or 3.12 from python.org.
2. In the installer, tick **"Add python.exe to PATH"**, then Install.

## 2. Build the two apps

1. Unzip `Bhaven_OBS_Tally_V2.zip` somewhere like `C:\Tally`.
2. Double-click `build\build_control.bat`. Wait until it says **Done**.
3. Double-click `build\build_observer.bat`. Wait for **Done**.
4. Your apps are now in the `dist` folder:
   * `Bhaven_Tally_Control.exe`
   * `Bhaven_Tally_Observer.exe`

No Python is needed on the other PCs. Just copy the right exe to each. (Not building? You can also run from source: `pip install -r requirements.txt`, then `python main.py` or `python main.py observer`.)

## 3. Automatic IP discovery

The controller detects its own LAN IPv4 address automatically and shows it on the live board. If the PC has multiple network adapters, use the advertised-IP override in Settings to select the address on the observer LAN. A DHCP reservation is still recommended for predictable networking.

The ATEM IP can be entered manually, or use **Find ATEM on this LAN**. Discovery checks the controller PC's local IPv4 /24 for a device responding on TCP port 9910. It may not find the switcher if it is on another subnet/VLAN or discovery traffic is filtered; in that case enter the IP shown in ATEM Setup.

## 4. Let discovery and tally traffic through the firewall

Run `build\allow_firewall.bat` as administrator on the controller PC **and all six observer PCs**. It opens TCP 8765 for tally traffic and UDP 8766 for controller discovery on Private networks. If your network is set to Public, change it to Private in Windows network settings. Automatic discovery works only when the PCs share a LAN/broadcast domain; use the manual controller IP if your VLAN or Wi-Fi blocks broadcast traffic.

## 5. Set up the main PC

1. Copy `Bhaven_Tally_Control.exe` somewhere permanent and double-click it. Your browser opens the live board.
2. Click **Wire it up**.
3. Under **Switching source**, choose **ATEM** or **vMix**.
   - ATEM: enter/discover the ATEM IP and select M/E 1–4.
   - vMix: enable the vMix HTTP API, enter the producer PC IP and API port (normally 8088), then map the six DeckLink observer capture inputs by vMix input number or key. Only those mapped inputs can trigger tally; graphics and VT inputs are ignored.
4. Under **Observer camera mapping**, assign the correct ATEM input and/or vMix input number/key to OBS1–OBS6 and give each a camera name.
5. Press **Save it**. Settings are written to `config.json` next to the exe and stay after a restart.
6. Back on the **Live board**, the first chip should say **Switcher is talking**. If it doesn't, see TROUBLESHOOTING.md.

Changing the bind address or port needs **Restart server** (button on the same page). Observers need the new port too.

The selected switcher must be reachable from the main PC. For vMix, allow the configured API port (normally TCP 8088) through the producer PC firewall. The ATEM must be reachable from the main PC: same network or subnet (for example ATEM 192.168.10.240 and PC 192.168.10.20).

## 6. Set up each observer PC

1. Copy the same `Bhaven_Tally_Observer.exe` to each PC and double-click it.
2. Pick that PC's unique observer ID (OBS1 to OBS6). The choice is saved on that PC. Leave **Controller PC address** empty for automatic discovery, or enter the main PC's IP if your network blocks broadcast discovery. Leave the port at 8765.
3. Tick **Start automatically when Windows starts** if you want that. Press **Save and connect**.
4. A pill appears at the top-right. Drag it where you like. It remembers the spot.
5. Right-click the pill, or use the tray icon, to hide it, open setup, or quit.

The border turns **gold** when it reaches the controller. Its card on the live board shows **Tuned in**. If the address was left empty, the observer searches for the controller automatically and retries after a disconnect.

## 7. Check the whole chain

1. In ATEM mode, put OBS1's mapped input on Program. In vMix mode, put its mapped DeckLink input on Program. OBS1 goes red.
2. Put OBS2's mapped input on Preview. OBS2 goes aqua.
3. Switch a graphics or VT input: no observer tally should change.
3. Unplug the ATEM's network cable. All pills go **ATEM OFFLINE**. Plug back in and they recover.
4. Do the **clean-feed test** from README.md before any live show.

## Test without an ATEM

Choose **Simulator** on the Wire it up page. A big pink banner appears and a Test drive panel lets you press pretend buttons. Pretend data is clearly labelled and never used in real mode. Switch back to **My real ATEM** when done. `tools\fake_observers.py` can also stand in for observer PCs: `python tools\fake_observers.py 192.168.10.20 8765`.

## Where things live

`config.json` (controller settings), `observer_config.json` (observer settings), and `logs\` next to each exe. If that folder is read-only they go to `%APPDATA%\BhavenOBSTally`.
