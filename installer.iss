; سكربت Inno Setup (النسخة 5.6.1 تعمل على ويندوز 7) — شغّله بعد build_exe.bat
[Setup]
AppName=ONEFD Manager
AppVersion=5.1
DefaultDirName={localappdata}\ONEFD_Manager
DefaultGroupName=ONEFD Manager
PrivilegesRequired=lowest
OutputBaseFilename=ONEFD_Manager_Setup
OutputDir=installer_out
Compression=lzma
SolidCompression=yes
DisableProgramGroupPage=yes

[Files]
Source: "dist\ONEFD_Manager\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{userdesktop}\ONEFD Manager"; Filename: "{app}\ONEFD_Manager.exe"
Name: "{group}\ONEFD Manager"; Filename: "{app}\ONEFD_Manager.exe"

[Run]
Filename: "{app}\ONEFD_Manager.exe"; Description: "تشغيل البرنامج"; Flags: nowait postinstall skipifsilent
