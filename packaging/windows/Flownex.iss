; Flownex.iss - Inno Setup 6 installer for Windows.
;
; Built in CI after PyInstaller:
;   ISCC.exe /DMyAppVersion=0.1.0 /DMyAppVersionNumeric=0.1.0.0 packaging\windows\Flownex.iss
;
; Installs per-user (no admin prompt) into %LOCALAPPDATA%\Programs\Flownex,
; adds Start Menu + optional desktop shortcut and an uninstaller.

#define MyAppName "Flownex Background Remover"
#define MyAppShortName "Flownex"
#define MyAppPublisher "Flownex contributors"
#define MyAppExeName "Flownex.exe"

#ifndef MyAppVersion
  #define MyAppVersion "0.1.0"
#endif

#ifndef MyAppVersionNumeric
  #define MyAppVersionNumeric "0.1.0.0"
#endif

[Setup]
; Unique AppId: keep it identical between versions so upgrades replace cleanly.
AppId={{B4C1E9A2-7F3D-4E58-9A61-2D8C5F0B7E14}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
VersionInfoVersion={#MyAppVersionNumeric}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\{#MyAppShortName}
DefaultGroupName={#MyAppShortName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=..\..\dist-installer
OutputBaseFilename=Flownex-Setup-{#MyAppVersion}-windows-x64
SetupIconFile=..\flownex.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
LicenseFile=..\..\LICENSE

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "..\..\dist\Flownex\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppShortName}}"; Flags: nowait postinstall skipifsilent
