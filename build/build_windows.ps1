$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')

Write-Host 'Installing build dependencies...'
py -3.12 -m pip install --upgrade pip
py -3.12 -m pip install -r requirements-build.txt

if (Test-Path dist) { Remove-Item dist -Recurse -Force }
if (Test-Path build\pyinstaller) { Remove-Item build\pyinstaller -Recurse -Force }

Write-Host 'Building controller...'
py -3.12 -m PyInstaller --noconfirm --clean --onefile --noconsole `
  --name Bhaven_Tally_Control `
  --add-data 'templates;templates' --add-data 'static;static' `
  --collect-all PyATEMMax `
  --exclude-module PySide6 --exclude-module shiboken6 `
  control_panel.py

Write-Host 'Building observer...'
py -3.12 -m PyInstaller --noconfirm --clean --onefile --noconsole `
  --name Bhaven_Tally_Observer `
  --collect-all PySide6 --collect-all shiboken6 `
  --exclude-module tkinter `
  observer_client.py

if (!(Test-Path 'dist\Bhaven_Tally_Control.exe')) { throw 'Controller EXE was not created.' }
if (!(Test-Path 'dist\Bhaven_Tally_Observer.exe')) { throw 'Observer EXE was not created.' }
Write-Host 'Both EXEs built successfully in dist\.'
