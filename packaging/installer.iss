; Inno Setup script for the Transcripto installer. Built by packaging\build.ps1:
;   ISCC.exe /DAppVersion=0.2.0 packaging\installer.iss
; Installs per user by default (no admin prompt); the user can choose "all users" instead.

#ifndef AppVersion
  #error Pass the version: ISCC /DAppVersion=x.y.z packaging\installer.iss
#endif

#define AppName "Transcripto"
#define AppExe "Transcripto.exe"

[Setup]
; Never change AppId: it is how upgrades find the existing installation.
AppId={{8C4F3B52-6A1E-4D8B-9C2F-3E7A5B1D9F60}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Transcripto contributors
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir=..\dist
OutputBaseFilename={#AppName}-{#AppVersion}-Setup
SetupIconFile=..\transcripto\assets\icon.ico
UninstallDisplayIcon={app}\{#AppExe}
UninstallDisplayName={#AppName}
LicenseFile=..\LICENSE
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
VersionInfoVersion={#AppVersion}

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"
Name: "turkish"; MessagesFile: "compiler:Languages\Turkish.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\Transcripto\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[InstallDelete]
; Remove files from the previous version so stale libraries never linger after an upgrade.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{autoprograms}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon

[CustomMessages]
english.RemoveUserData=Also remove Transcripto's settings, the downloaded speech model and the GPU libraries?%n%nYour transcripts are kept.
turkish.RemoveUserData=Transcripto'nun ayarları, indirilen konuşma modeli ve GPU kütüphaneleri de silinsin mi?%n%nTranskriptlerin silinmez.

[Run]
Filename: "{app}\{#AppExe}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
; In-app updates run this installer with /SILENT /relaunch=1: start the new version afterwards,
; as the normal (non-elevated) user even when the install itself needed admin rights.
Filename: "{app}\{#AppExe}"; Flags: nowait runasoriginaluser; Check: ShouldRelaunch

[Code]
function ShouldRelaunch: Boolean;
begin
  Result := WizardSilent and (ExpandConstant('{param:relaunch|0}') = '1');
end;

// ---- Uninstall: transcripts are always kept; the rest is removed only when the user agrees ----

function HubCacheDir: String;
begin
  Result := GetEnv('HF_HUB_CACHE');
  if Result = '' then
  begin
    if GetEnv('HF_HOME') <> '' then
      Result := AddBackslash(GetEnv('HF_HOME')) + 'hub'
    else
      Result := ExpandConstant('{%USERPROFILE}') + '\.cache\huggingface\hub';
  end;
end;

// Whisper models live in the shared Hugging Face cache; delete only faster-whisper ones.
procedure DeleteWhisperModels;
var
  Hub: String;
  Rec: TFindRec;
begin
  Hub := HubCacheDir;
  if FindFirst(AddBackslash(Hub) + 'models--*faster-whisper-*', Rec) then
  try
    repeat
      if (Rec.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
        DelTree(AddBackslash(Hub) + Rec.Name, True, True, True);
    until not FindNext(Rec);
  finally
    FindClose(Rec);
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and not UninstallSilent then
    if MsgBox(CustomMessage('RemoveUserData'), mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
    begin
      DelTree(ExpandConstant('{userappdata}\Transcripto'), True, True, True);    // settings
      DelTree(ExpandConstant('{localappdata}\Transcripto'), True, True, True);   // GPU libraries
      DelTree(AddBackslash(GetTempDir) + 'Transcripto-update', True, True, True); // update downloads
      DeleteFile(ExpandConstant('{userdocs}\Transcripto\transcripto.log'));
      DeleteWhisperModels;
    end;
end;
