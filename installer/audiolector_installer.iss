; =============================================================================
; Inno Setup 6 Installer Script: Audiolector v1.0.1
; =============================================================================
; Autor: Samuel Zapata Jurado
; Institución: Corporación Universitaria Minuto de Dios, UNIMINUTO
; Licencia: GNU AGPL-3.0 (software libre, distribución gratuita)
; =============================================================================

#define MyAppName "Audiolector"
#define MyAppVersion "1.0.1"
#define MyAppPublisher "Samuel Zapata Jurado (Corporación Universitaria Minuto de Dios, UNIMINUTO)"
#define MyAppExeName "Audiolector.exe"
#define MyAppId "{{A7D4E218-6F3B-4B92-9A14-8C30F51B2E41}}"
#define MyAppMutex "Local\Audiolector_SingleInstance_v1"

#ifndef DistDir
  #define DistDir "C:\Herramientas\audiolector\empaquetado\dist\Audiolector"
#endif
#ifndef OutDir
  #define OutDir "C:\Herramientas\audiolector\empaquetado\installer"
#endif

[Setup]
AppId={#MyAppId}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={autopf}\{#MyAppName}
DefaultGroupName={#MyAppName}
AllowNoIcons=yes
LicenseFile=..\LICENSE
OutputDir={#OutDir}
OutputBaseFilename=Audiolector_Setup_v{#MyAppVersion}
SetupIconFile=..\audiolector.ico
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
UninstallDisplayIcon={app}\{#MyAppExeName}
MinVersion=10.0.18362
DisableProgramGroupPage=auto
CloseApplications=force
AppMutex={#MyAppMutex}

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
spanish.CreateDesktopIcon=Crear acceso directo en el &Escritorio
spanish.ContextMenuGroup=Integración con el Explorador de Windows:
spanish.ContextMenuDesc=Agregar «Escuchar con Audiolector» al menú contextual de PDF y Word
spanish.OpenDataFolder=Abrir carpeta de lecturas y modelos locales
spanish.AppRunningInstall=Audiolector está abierto en este momento.%n%nCiérralo antes de continuar con la instalación.
spanish.AppRunningUninstall=Audiolector está abierto en este momento.%n%nCiérralo antes de continuar con la desinstalación.
spanish.RetainDataPrompt=¿Deseas conservar tus lecturas convertidas y los modelos de IA descargados (%1)?%n%nSelecciona «Sí» para conservar tus lecturas.%nSelecciona «No» para borrar también esa carpeta.

english.CreateDesktopIcon=Create a &desktop shortcut
english.ContextMenuGroup=Windows Explorer Integration:
english.ContextMenuDesc=Add "Listen with Audiolector" to PDF and Word context menu
english.OpenDataFolder=Open local readings and AI models folder
english.AppRunningInstall=Audiolector is currently running.%n%nPlease close it before continuing with setup.
english.AppRunningUninstall=Audiolector is currently running.%n%nPlease close it before uninstalling.
english.RetainDataPrompt=Do you want to keep your converted readings and downloaded AI models (%1)?%n%nSelect "Yes" to keep your readings.%nSelect "No" to permanently delete that folder.

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce
Name: "contextmenu"; Description: "{cm:ContextMenuDesc}"; GroupDescription: "{cm:ContextMenuGroup}"; Flags: checkedonce

[Files]
Source: "{#DistDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\THIRD_PARTY_LICENSES.md"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\licencias\*"; DestDir: "{app}\licencias"; Flags: ignoreversion recursesubdirs
Source: "..\docs\dnda\DNDA_Manual_Usuario.md"; DestDir: "{app}\docs"; Flags: ignoreversion isreadme
Source: "..\docs\dnda\DNDA_Descripcion_Tecnica.md"; DestDir: "{app}\docs"; Flags: ignoreversion
Source: "..\audiolector.ico"; DestDir: "{app}"; Flags: ignoreversion

[Dirs]
Name: "{localappdata}\Audiolector"; Permissions: users-full
Name: "{localappdata}\Audiolector\modelos"; Permissions: users-full
Name: "{localappdata}\Audiolector\salidas"; Permissions: users-full
Name: "{localappdata}\Audiolector\convertidos"; Permissions: users-full
Name: "{localappdata}\Audiolector\muestras_voz"; Permissions: users-full

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\audiolector.ico"
Name: "{group}\Manual de Usuario Audiolector"; Filename: "{app}\docs\DNDA_Manual_Usuario.md"
Name: "{group}\{cm:OpenDataFolder}"; Filename: "{localappdata}\Audiolector"
Name: "{group}\{cm:UninstallProgram,{#MyAppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; IconFilename: "{app}\audiolector.ico"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Audiolector"; ValueType: string; ValueData: "Escuchar con Audiolector"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Audiolector"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.pdf\shell\Audiolector\command"; ValueType: string; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Flags: uninsdeletekey; Tasks: contextmenu

Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.docx\shell\Audiolector"; ValueType: string; ValueData: "Escuchar con Audiolector"; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.docx\shell\Audiolector"; ValueType: string; ValueName: "Icon"; ValueData: """{app}\{#MyAppExeName}"""; Flags: uninsdeletekey; Tasks: contextmenu
Root: HKCU; Subkey: "Software\Classes\SystemFileAssociations\.docx\shell\Audiolector\command"; ValueType: string; ValueData: """{app}\{#MyAppExeName}"" ""%1"""; Flags: uninsdeletekey; Tasks: contextmenu

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
function CheckAudiolectorRunning(): Boolean;
begin
  Result := CheckForMutexes('{#MyAppMutex}');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if CheckAudiolectorRunning() then
  begin
    MsgBox(ExpandConstant('{cm:AppRunningInstall}'), mbCriticalError, MB_OK);
    Result := False;
    Exit;
  end;
end;

function InitializeUninstall(): Boolean;
begin
  Result := True;
  if CheckAudiolectorRunning() then
  begin
    MsgBox(ExpandConstant('{cm:AppRunningUninstall}'), mbCriticalError, MB_OK);
    Result := False;
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  UserDataPath: String;
  PromptMsg: String;
  UserResponse: Integer;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    UserDataPath := ExpandConstant('{localappdata}\Audiolector');
    if DirExists(UserDataPath) then
    begin
      PromptMsg := FmtMessage(ExpandConstant('{cm:RetainDataPrompt}'), [UserDataPath]);
      UserResponse := MsgBox(PromptMsg, mbConfirmation, MB_YESNO);
      if UserResponse = IDNO then
      begin
        DelTree(UserDataPath, True, True, True);
      end;
    end;
  end;
end;
