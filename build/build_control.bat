@echo off
rem Builds dist\Bhaven_Tally_Control.exe  (run this on a Windows PC with Python installed)
cd /d "%~dp0.."
python -m pip install -r requirements-build.txt || goto :fail
python -m PyInstaller --noconfirm --clean --onefile --noconsole ^
  --name Bhaven_Tally_Control ^
  --add-data "templates;templates" --add-data "static;static" ^
  --collect-submodules PyATEMMax ^
  --exclude-module PySide6 --exclude-module shiboken6 ^
  control_panel.py || goto :fail
echo.
echo Done. Your file is: %CD%\dist\Bhaven_Tally_Control.exe
pause
exit /b 0
:fail
echo.
echo Something went wrong. Scroll up to read the first error message.
pause
exit /b 1
