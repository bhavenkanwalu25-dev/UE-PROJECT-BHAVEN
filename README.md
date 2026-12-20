# BHAVEN OBS TALLY (V3.2 – ATEM + vMix)

Six observer PCs, one switcher (ATEM or vMix), and nobody has to shout "which cam is live?" any more.

The main PC listens to your **Blackmagic ATEM 4 M/E Constellation HD** over the network and reads which input is on the **Program** and **Preview** bus of any one selected M/E (1, 2, 3 or 4). It tells OBS1 to OBS6 over the LAN, and each observer PC shows a small floating pill:

| Pill | Meaning |
|---|---|
| Red, **PROGRAM** | This observer's input is on air |
| Aqua, **PREVIEW** | Lined up next |
| White, **NOT LIVE** | Neither bus |
| Pink, **ATEM OFFLINE** | The switcher isn't talking, so we don't guess |
| Pale pink, **CONNECTION LOST** | This PC can't reach the controller |

In vMix mode the dashboard labels the source as vMix, shows the discovered vMix Program/Preview input titles, and displays each observer's mapped vMix input. vMix offline is shown as switcher offline rather than guessing a tally.

The **border** is about the observer-to-controller link only: **gold** = connected, **grey** = not connected. It says nothing about the ATEM.

Palette is white, red, aqua blue and pink. Want the classic green Preview? Change `#0FB8CB` to a green in the `LOOK` table at the top of `observer_client.py`.

## vMix mode (DeckLink observer feeds only)

Choose **vMix** as the tally source in Settings and enter the producer PC's IP/hostname and API port (normally 8088). Enable the vMix HTTP API in vMix settings. Map each observer to the vMix input number or input key corresponding to that observer's DeckLink capture input.

The controller reads vMix's standard API XML and checks its current main **Program** (`active`) and **Preview** inputs. Only the six explicitly mapped observer inputs are eligible for tally. Unmapped graphics, VT playback, sponsor videos, replays and other production inputs are ignored. The tally app is read-only and does not switch vMix.

Important API limitation: the standard vMix API reports the main Program/Preview state; it does not guarantee independent Program/Preview buses for Output 2–4 or every output. This build therefore monitors the main Program/Preview bus only. The settings page does not offer an Output 2–4 selector because independent tally for those outputs is not implemented. Verify the vMix API and DeckLink input numbering on the actual production PC before a show.

## Observer identity and reassignment

Each Observer app is the same executable. On first launch, select OBS1–OBS6; the selection is saved locally. The Controller displays each connected identity and remote IP, rejects a duplicate identity connecting from a different IP, and its Settings page can request a connected PC to be reassigned to a different free observer ID. The Observer app saves the new identity and reconnects automatically. A destination ID must be disconnected before reassignment.

## The two apps

* **Bhaven_Tally_Control.exe** (main PC): reads the ATEM, runs the LAN server, opens the live board in your browser, and has a "Wire it up" page for settings. Choose one M/E for all six observers and map each observer to any of the 40 ATEM SDI inputs with a custom camera name.
* **Bhaven_Tally_Observer.exe** (each observer PC): the floating pill, heartbeats, and automatic reconnecting.

## How the pieces talk

```
ATEM --(Ethernet, read-only)--> Control PC --(WebSocket on your LAN, port 8765)--> OBS1..OBS6
                                    |
                               browser dashboard
```

* The ATEM link uses the **PyATEMMax** library. We only read `programInput` and `previewInput`. We never send a switching command (an automated test fails if anyone adds one).
* The controller auto-detects its LAN IP and broadcasts a small UDP discovery beacon on port 8766. Observer apps listen for that beacon, find the controller, and connect automatically; they keep retrying if the controller restarts or its IP changes. A manual controller IP override remains available. The WebSocket/API traffic uses TCP port 8765 by default.
* No heartbeat for 6 seconds and the controller drops that observer and marks it grey. Observers reconnect by themselves.
* If one input is on both buses, PROGRAM is shown.
* This tracks the ATEM's **bus selections**. It doesn't know whether your encoder, stream or recorder actually received the picture.

## READ THIS: the HDMI/SDI overlay problem

Each observer PC's HDMI goes to an HDMI-to-SDI converter and into the ATEM. **If the pill sits on the same screen that feeds that HDMI output, it can show up in your broadcast.** We checked what is possible, and here is the honest answer:

* Windows can exclude a window from *software* capture (screenshots, screen recorders). That does **not** reliably hide a window from the *physical* HDMI signal the graphics card sends out, so this app does not pretend to do it.
* Safest setups: put the pill on a **different monitor** than the one carrying the HDMI to the converter (the observer's own screen), or use a hardware tally approach.
* Games in exclusive fullscreen can also hide always-on-top windows. Borderless windowed usually works.
* **Nothing here is proven until you test it on your hardware.** Do the test below before any live show.

**Mandatory clean-feed test**
1. Run the observer on an observer PC and make sure the pill is visible on the monitor you use.
2. Show OBS1 on the ATEM (put its input on Program) and look at the ATEM multiview or a recorded clip of that input.
3. Cycle the pill through all five looks (use the simulator) and watch the SDI feed for any pill, at full size.
4. Repeat with the game in the mode you actually use (fullscreen or borderless).
5. Only if the feed stays clean in every case, call that PC's setup approved. Write down the date and the setup.

## Automatic network discovery

- Controller IP: detected automatically from the active network route. The live board shows the detected address; the advertised-IP field is an override for multi-NIC PCs.
- Observer PCs: leave Controller PC address blank in Observer setup. They search the local broadcast domain and reconnect automatically. Manual IP remains supported.
- ATEM: **Find ATEM on this LAN** checks the controller PC's local IPv4 /24 for devices responding on TCP port 9910. This is a candidate finder, not guaranteed identification. If no device appears, enter the ATEM IP from ATEM Setup manually.
- Discovery requires controller and observers on the same broadcast domain, with UDP 8766 allowed on Windows Firewall. VLANs, Wi-Fi client isolation, VPNs, or managed switches may block broadcasts. In those cases, use the manual controller IP.
- Run `build\allow_firewall.bat` as administrator on the controller and each observer PC. It opens TCP 8765 and UDP 8766 on Private networks.

## What has been tested

Done here, in software (Linux, Python 3.12), 29 automated checks: 26 passed and 3 skipped because PySide6 is not installed in this test environment (`run_tests.bat` or `python -m unittest discover -s tests -t .`):

* Tally logic: OBS1 on Program, OBS2 on Preview, OBS3 on neither, cuts, preview changes, transition results, remapping, PROGRAM winning on both buses, ATEM offline never shown as NOT LIVE.
* Settings: validation of bad ATEM IP / server IP / port, duplicate-input warnings, settings surviving a restart, corrupt file recovery.
* Network (real WebSockets, localhost, simulator as the ATEM): six observers at once, remapping through the web API, ATEM offline then back, server stopped then restarted with observers reconnecting, stale heartbeat dropped, unknown observer ID refused, wrong server address reported clearly.
* ATEM module is read-only (source scan), and M/E numbering uses the library index offset (M/E 1 = index 0 through M/E 4 = index 3). This is code-level mapping; confirm all four buses against the actual ATEM before production.
* Overlay drawn off-screen: colours, gold/grey border, never shows stale PROGRAM when disconnected, flags for always-on-top and no focus.
* The dashboard and settings pages loaded in a browser with no script errors. The updated dashboard JavaScript also passes Node syntax validation.

**NOT tested (needs your hardware or Windows):**

* Connecting to a real ATEM. The code follows the library's documented events, but it has never talked to a switcher. Verify the real-ATEM steps in the installation guide.
* Both `.exe` files. They have not been built; the build scripts are for Windows and have not been run.
* The overlay on a real Windows desktop (no-focus behaviour over a game, saved position, the tray icon, start-with-Windows).
* Windows Firewall behaviour, and the HDMI/SDI clean-feed test above.

Also note: anyone on your LAN can open the controller's web page and change settings. It is meant for a private production network.

Files: see `INSTALLATION_GUIDE.md`, `TROUBLESHOOTING.md`, `LICENSES_AND_DEPENDENCIES.md`.

## Build the two Windows applications

The project includes a Windows GitHub Actions workflow at `.github/workflows/windows-release.yml`.
It builds two separate applications and installers on a Windows runner:

- `Bhaven_Tally_Control.exe` / `Bhaven_Tally_Control_Setup.exe`
- `Bhaven_Tally_Observer.exe` / `Bhaven_Tally_Observer_Setup.exe`

To use it, upload the **contents of this project folder** to a GitHub repository, open **Actions**, select **Build Bhaven OBS Tally Windows Applications**, and choose **Run workflow**. Download the `BHAVEN_OBS_TALLY_V3_WINDOWS_RELEASE` artifact after the workflow succeeds. The workflow installs Python on its temporary Windows runner; Python does not need to be installed on the controller or observer PCs.

For a local Windows build, see `build/BUILD_WINDOWS_README.txt` and run `build/build_windows.ps1` in PowerShell. Windows executables cannot be reliably produced by running PyInstaller on Linux.

A Windows build and passing simulator tests do not constitute physical ATEM validation. Test all four M/E buses, the selected inputs, Windows firewall behaviour, and the HDMI-to-SDI clean-feed arrangement on the actual system before a live broadcast.
