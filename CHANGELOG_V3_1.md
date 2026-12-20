# Bhaven OBS Tally V3.1 — Automatic IP Discovery

## Added
- Controller automatically detects its active LAN IPv4 address and advertises it on the local broadcast network.
- Observer applications can discover the controller automatically when the controller IP field is left blank.
- Observers continue searching and reconnect automatically if the controller disconnects or its address changes.
- Manual controller IP entry remains available as a fallback.
- Controller Settings now includes **Find ATEM on this LAN**, a limited local `/24` scan for devices responding on TCP port 9910.
- Automatic-discovery firewall helper opens TCP 8765 and UDP 8766 on Private Windows networks.
- Documentation updated with network/VLAN/firewall limitations.

## Retained
- ATEM 4 M/E selection (one selected M/E shared by all six observers).
- Flexible mapping of each observer to any ATEM input 1–40 and a custom camera name.
- Real ATEM read-only tally state, simulator mode, floating observer indicators, heartbeat monitoring, and reconnect logic.

## Important limitations
- Controller discovery uses UDP broadcast and is intended for a shared LAN/broadcast domain. VLANs, guest Wi-Fi, client isolation, VPNs, or firewall policies can block it. Manual IP entry remains the fallback.
- ATEM discovery is a convenience candidate scan, not guaranteed device identification. It checks only the controller PC's local IPv4 `/24` for TCP port 9910. Enter the ATEM IP manually if it is on another subnet or the scan finds nothing.
- Automated tests do not validate physical ATEM hardware or Windows desktop/HDMI-to-SDI overlay behaviour. Complete a hardware test before production.
