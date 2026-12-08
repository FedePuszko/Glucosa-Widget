; Instalador de Glucosa Widget (Inno Setup 6)
; Se compila desde GitHub Actions, o a mano con:
;   ISCC.exe /DAppVersion=1.0.0 installer\glucosa_widget.iss
; Requiere que ya exista dist\glucosa_widget.exe (generado con PyInstaller).

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
; Version numerica de 4 partes para los metadatos del instalador (1.2.3.0)
#ifndef AppVersionNumeric
  #define AppVersionNumeric "0.0.0.0"
#endif

#define AppName "Glucosa Widget"
#define AppExe "glucosa_widget.exe"

[Setup]
AppId={{B7E3D2A4-5C1F-4E8A-9D36-2F8A1C7B6E90}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher=Federico Puszko
AppPublisherURL=https://github.com/FedePuszko/Glucosa-Widget
; Metadatos del archivo del instalador (SignPath exige nombre de producto y version fijos)
VersionInfoVersion={#AppVersionNumeric}
VersionInfoProductVersion={#AppVersionNumeric}
VersionInfoProductName=Glucosa-Widget
VersionInfoCompany=Fede Puszko
VersionInfoDescription=Instalador de Glucosa-Widget
VersionInfoCopyright=Copyright (c) 2026 Fede Puszko
AppSupportURL=https://github.com/FedePuszko/Glucosa-Widget/issues
AppUpdatesURL=https://github.com/FedePuszko/Glucosa-Widget/releases
; Instalacion por usuario: no pide permisos de administrador
PrivilegesRequired=lowest
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
OutputDir=..\installer_output
OutputBaseFilename=GlucosaWidget-Setup-{#AppVersion}
UninstallDisplayIcon={app}\{#AppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "startup"; Description: "Iniciar el widget automáticamente con Windows"; GroupDescription: "Opciones adicionales:"; Flags: unchecked
Name: "desktopicon"; Description: "Crear un acceso directo en el escritorio"; GroupDescription: "Opciones adicionales:"; Flags: unchecked

[Files]
Source: "..\dist\{#AppExe}"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExe}"
Name: "{group}\Desinstalar {#AppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: desktopicon
Name: "{userstartup}\{#AppName}"; Filename: "{app}\{#AppExe}"; Tasks: startup

[Run]
Filename: "{app}\{#AppExe}"; Description: "Abrir {#AppName} ahora"; Flags: nowait postinstall skipifsilent

[Code]
// El widget vive en la bandeja y no tiene ventana de cierre: se lo detiene
// antes de actualizar o desinstalar para que el .exe no quede en uso.
procedure DetenerWidget();
var
  Codigo: Integer;
begin
  Exec(ExpandConstant('{sys}\taskkill.exe'), '/F /IM {#AppExe}', '',
       SW_HIDE, ewWaitUntilTerminated, Codigo);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssInstall then
    DetenerWidget();
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    DetenerWidget();
end;
