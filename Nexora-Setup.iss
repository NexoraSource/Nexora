#define MyAppName "Nexora v1.0"
#define MyAppVersion "1.0"
#define MyAppPublisher "Nexora"
#define MyAppExeName "Nexora.exe"

[Setup]
AppId={{C77CB810-F66E-49DE-B2DE-2D132949E57F}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Nexora
; Always use the dedicated Nexora destination.
UsePreviousAppDir=no
DisableDirPage=no
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
LicenseFile=Nexora-Terms.txt
SetupIconFile=Nexora.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
OutputDir=installer
OutputBaseFilename=Nexora v1.0 Installer
; ViGEmBus is a kernel driver and requires an elevated setup process.
PrivilegesRequired=lowest
DisableReadyPage=yes
UsePreviousPrivileges=no
; Use Inno Setup's standard Windows wizard and colours.
WizardStyle=classic
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
Uninstallable=yes
CreateUninstallRegKey=yes
UninstallDisplayName={#MyAppName}
SetupLogging=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Additional shortcuts:"; Flags: unchecked

[Files]
Source: "build\redist\ViGEmBus_1.22.0_x64_x86_arm64.exe"; DestDir: "{tmp}"; Flags: dontcopy
Source: "build\Nexora.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs solidbreak
Source: "ViGEmBus-LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion

[InstallDelete]

; Remove only credit portraits from older installs. Keep feature media and previews.
Type: files; Name: "{app}\credits_*.*"
Type: files; Name: "{app}\assets\credits_*.*"

[Icons]
Name: "{autoprograms}\Nexora"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\Nexora.ico"; AppUserModelID: "Nexora.V1.0"
Name: "{autodesktop}\Nexora"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\Nexora.ico"; AppUserModelID: "Nexora.V1.0"; Tasks: desktopicon

; User preferences are stored outside the install folder under
; HKCU\Software\ArkGamepad\Controller. Keep them across upgrades and reinstalls.

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Start Nexora"; Flags: postinstall nowait skipifsilent shellexec

[Code]
function IsViGEmBusInstalled: Boolean;
var
  UninstallKeys: TArrayOfString;
  I: Integer;
  DisplayName: String;
  UninstallRoot: String;
begin
  Result := False;
  UninstallRoot := 'SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall';
  if not RegGetSubkeyNames(HKLM, UninstallRoot, UninstallKeys) then
    Exit;

  for I := 0 to GetArrayLength(UninstallKeys) - 1 do
  begin
    DisplayName := '';
    if RegQueryStringValue(HKLM, UninstallRoot + '\' + UninstallKeys[I],
      'DisplayName', DisplayName) and
      ((Pos('vigem', Lowercase(DisplayName)) > 0) or
       (Pos('gamepad emulation bus', Lowercase(DisplayName)) > 0)) then
    begin
      Result := True;
      Exit;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  ResultCode: Integer;
  DriverInstaller: String;
begin
  Result := '';
  if IsViGEmBusInstalled then
    Exit;

  ExtractTemporaryFile('ViGEmBus_1.22.0_x64_x86_arm64.exe');
  DriverInstaller := ExpandConstant('{tmp}\ViGEmBus_1.22.0_x64_x86_arm64.exe');
  if not ShellExec('runas', DriverInstaller, '/exenoui /qn /norestart', '',
    SW_HIDE, ewWaitUntilTerminated, ResultCode) then
  begin
    Result := 'Could not start the ViGEmBus driver installer with administrator rights.';
    Exit;
  end;

  if (ResultCode = 1641) or (ResultCode = 3010) then
    NeedsRestart := True
  else if ResultCode <> 0 then
    Result := Format('ViGEmBus driver installation failed (exit code %d).', [ResultCode]);
end;
