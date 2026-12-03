; Inno Setup script for Face Recognition Attendance System
; Compile with Inno Setup Compiler (ISCC)

#define MyAppName "Face Recognition Attendance System"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Shafyydev"
#define MyAppExeName "AttendanceSystem.exe"

[Setup]
AppId={{8F8C9B0D-8D52-4D9D-B2B8-ATTENDANCESYSTEM}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={src}
UsePreviousAppDir=no
DirExistsWarning=no
DisableDirPage=no
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
AllowNoIcons=yes
OutputDir=production\Face Recognition Attendance System
OutputBaseFilename=Setup
SetupIconFile=app.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
Compression=lzma
SolidCompression=yes
WizardStyle=modern
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
UninstallDisplayName={#MyAppName}
Uninstallable=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop icon"; GroupDescription: "Additional icons:"

[Dirs]
Name: "{app}\data"
Name: "{app}\data\known_faces"
Name: "{app}\data\face_embeddings"
Name: "{app}\data\models"

[Files]
; Data-safe packaging from dist\AttendanceSystem: excludes dev/production DB, known_faces, embeddings, and logs
Source: "dist\AttendanceSystem\*"; DestDir: "{app}"; Excludes: "attendance.db,attendance.db-*,data\known_faces\*,data\face_embeddings\*,.env,server_startup_error.log"; Flags: ignoreversion recursesubdirs createallsubdirs
; Install clean configuration template as .env if user has not placed one already
Source: ".env.example"; DestDir: "{app}"; DestName: ".env"; Flags: onlyifdoesntexist

[Icons]
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent
