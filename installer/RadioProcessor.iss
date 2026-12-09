; Inno Setup 6 script — compila con: ISCC.exe installer\RadioProcessor.iss
#define AppName "RadioProc Broadcast Processor"
#define AppExe "RadioProcessor.exe"
#ifndef AppVersion
  #define AppVersion "2.0.0"
#endif

[Setup]
AppId={{7C3E2B4A-58F1-4D7B-9E61-3A0D5C2B0002}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=RadioProc
DefaultDirName={autopf}\RadioProcessor
DefaultGroupName=RadioProc
OutputDir=Output
OutputBaseFilename=RadioProcessor-Setup
SetupIconFile=..\assets\radioproc.ico
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2/max
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
WizardStyle=modern
CloseApplications=yes

[Languages]
Name: "italian"; MessagesFile: "compiler:Languages\Italian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "autostart"; Description: "Avvia RadioProc con Windows (processing automatico, ridotto a icona)"; GroupDescription: "Avvio 24/7:"
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\RadioProcessor\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Disinstalla {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "RadioProcessor"; ValueData: """{app}\{#AppExe}"" --autostart --minimized"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
