WINDOWS BUILD
============= 

This project needs a Windows build runner to create Windows .exe files. PyInstaller does not cross-compile Windows executables from Linux.

Automated build (recommended):
1. Create a private or public GitHub repository.
2. Upload the complete contents of this project folder to the repository root.
3. Open the repository's Actions tab.
4. Select "Build Bhaven OBS Tally Windows Applications".
5. Click "Run workflow".
6. Wait for the workflow to finish, then download the artifact named BHAVEN_OBS_TALLY_V3_1_WINDOWS_RELEASE.

The workflow runs the unit tests, builds both EXEs on Windows, creates separate Inno Setup installers, and assembles a ZIP release.

Local Windows build:
- Install Python 3.12 (64-bit).
- Install Inno Setup 6.
- Run build\\build_windows.ps1 in PowerShell.
- Compile packaging\\Bhaven_Tally_Control.iss and packaging\\Bhaven_Tally_Observer.iss with Inno Setup.

A successful software build is not proof of physical ATEM compatibility. Test against the actual ATEM 4 M/E Constellation before live production.
