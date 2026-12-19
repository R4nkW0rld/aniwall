#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={{7B6E0E7B-4C55-4F5B-9A4E-3F2E6E5D8C11}
AppName=Universal Wallpaper Installer
AppVersion={#AppVersion}
AppPublisher=Universal Wallpaper Installer contributors
DefaultDirName={autopf}\Universal Wallpaper Installer
DefaultGroupName=Universal Wallpaper Installer
DisableProgramGroupPage=yes
OutputDir=..\..\dist\installer
OutputBaseFilename=UniversalWallpaperInstaller-{#AppVersion}-Setup
SetupIconFile=..\common\icon.ico
UninstallDisplayIcon={app}\universal-wallpaper-installer.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional icons:"; Flags: unchecked

[Files]
Source: "..\..\dist\windows\universal-wallpaper-installer\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\Universal Wallpaper Installer"; Filename: "{app}\universal-wallpaper-installer.exe"; Parameters: "gui"
Name: "{autodesktop}\Universal Wallpaper Installer"; Filename: "{app}\universal-wallpaper-installer.exe"; Parameters: "gui"; Tasks: desktopicon

[Run]
Filename: "{app}\universal-wallpaper-installer.exe"; Parameters: "gui"; Description: "Launch Universal Wallpaper Installer"; Flags: nowait postinstall skipifsilent
