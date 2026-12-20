@echo off
rem Builds dist\Bhaven_Tally_Observer.exe  (run this on a Windows PC with Python installed)
cd /d "%~dp0.."
python -m pip install -r requirements-build.txt || goto :fail
python -m PyInstaller --noconfirm --clean --onefile --noconsole ^
  --name Bhaven_Tally_Observer ^
  --exclude-module tkinter ^
  observer_client.py || goto :fail
echo.
echo Done. Your file is: %CD%\dist\Bhaven_Tally_Observer.exe
pause
exit /b 0
:fail
echo.
echo Something went wrong. Scroll up to read the first error message.
pause
exit /b 1
