#define AppName "Bhaven Tally Control"
#define AppVersion "3.0.0"
#define AppExe "Bhaven_Tally_Control.exe"
[Setup]
AppId={{8C99B69E-7A2A-4D1A-9A4C-40B1D4E2F301}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\Bhaven Tally Control
DefaultGroupName={#AppName}
OutputDir=..\dist\installers
OutputBaseFilename=Bhaven_Tally_Control_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesInstallIn64BitMode=x64
[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion
[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"
[Run]
Filename: "{app}\{#AppExe}"; Description: "Launch {#AppName}"; Flags: postinstall nowait skipifsilent
