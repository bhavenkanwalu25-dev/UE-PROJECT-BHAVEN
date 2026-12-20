# Dependencies and licences

| Package | Version tested | What for | Licence |
|---|---|---|---|
| Python | 3.12 | runtime | PSF |
| aiohttp | 3.14.5 | web server, WebSockets, client | Apache-2.0 and MIT |
| PyATEMMax | 1.0b9 | reads the ATEM over Ethernet | **GPL** |
| PySide6-Essentials | 6.12.1 | observer overlay window | LGPL-3.0 / GPL |
| PyInstaller (build only) | 6.x | makes the .exe files | GPL-2.0 with a bootloader exception |
| tkinter | ships with Python | small control window | PSF |

Please read this before sharing the apps:

* **PyATEMMax is GPL.** Using the apps inside your own team is fine. If you give the compiled controller `.exe` to people outside your organisation, the GPL says you must also offer them the source code. This project's source is all readable `.py` files, so that is easy: hand over the project folder with it.
* PySide6 is LGPL. It's bundled into the observer exe unmodified. Keep this notice with it.
* This is not legal advice. Ask someone who knows if you plan to sell or widely distribute it.
* "ATEM" and "Blackmagic Design" are trademarks of Blackmagic Design Pty Ltd. This project isn't made or endorsed by them.
