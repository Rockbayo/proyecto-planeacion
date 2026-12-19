; Script de Inno Setup 6 para generar TerraPlan_Setup.exe
#define MyAppName "TerraPlan S&OP"
#define MyAppVersion "4.0.0"
#define MyAppPublisher "INGOR Data Science"

[Setup]
AppId={{8F3B9E12-4A7C-4D8E-9C1A-5B6D2E7F8A10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\TerraPlanSOP
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
OutputDir=..\dist_installer
OutputBaseFilename=TerraPlan_Setup
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist_installer\TerraPlanSOP\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "wscript.exe"; Parameters: """{app}\TerraPlan.vbs"""; WorkingDir: "{app}"
Name: "{group}\Detener {#MyAppName}"; Filename: "wscript.exe"; Parameters: """{app}\Detener_TerraPlan.vbs"""; WorkingDir: "{app}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "wscript.exe"; Parameters: """{app}\TerraPlan.vbs"""; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "wscript.exe"; Parameters: """{app}\TerraPlan.vbs"""; Description: "Iniciar {#MyAppName} ahora"; Flags: nowait postinstall skipifsilent

[UninstallRun]
Filename: "wscript.exe"; Parameters: """{app}\Detener_TerraPlan.vbs"""; Flags: runhidden
