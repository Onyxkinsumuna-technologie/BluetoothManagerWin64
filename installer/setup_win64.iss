; Inno Setup 6.3+ requis (ArchitecturesAllowed=x64compatible)
#define MyAppName "Bluetooth Manager Win64"
#define MyAppVersion "1.0.0"
#define MyAppExe "BluetoothManager.exe"

[Setup]
AppId={{B7A0F1E4-5C2D-4E1A-9F3B-2D6C8A4E7B10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
DefaultDirName={autopf}\BluetoothManagerWin64
DefaultGroupName={#MyAppName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.16299
PrivilegesRequired=admin
OutputDir=..\dist_installer
OutputBaseFilename=BluetoothManager_Setup_x64
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
UninstallDisplayIcon={app}\{#MyAppExe}

[Languages]
Name: "french"; MessagesFile: "compiler:Languages\French.isl"

[Tasks]
Name: "desktopicon"; Description: "Créer une icône sur le Bureau"; Flags: unchecked

[Files]
Source: "..\dist\BluetoothManager\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "Lancer {#MyAppName}"; Flags: nowait postinstall skipifsilent
