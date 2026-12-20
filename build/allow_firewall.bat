@echo off
rem Run as administrator on the controller AND each observer PC.
rem TCP 8765 = controller WebSocket/API. UDP 8766 = automatic controller discovery.
set PORT=8765
netsh advfirewall firewall add rule name="Bhaven Tally Control (LAN)" dir=in action=allow protocol=TCP localport=%PORT% profile=private
netsh advfirewall firewall add rule name="Bhaven Tally Discovery (LAN)" dir=in action=allow protocol=UDP localport=8766 profile=private
echo.
echo Firewall rules added for private networks. Run on the controller and all observer PCs.
echo If you changed the controller port, edit PORT in this file and run it again.
pause
