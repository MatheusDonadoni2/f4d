; Instalador do Formatador Delphi & SQL (Inno Setup 6).
; Normalmente é chamado por scripts\build_windows.ps1, que passa /DAppVersion, /DDistDir e /DOutDir.
; DistDir precisa ter gui\Formatador (app) e cli-dir\f4d (linha de comando).

#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif
#ifndef DistDir
  #define DistDir "..\dist"
#endif
#ifndef OutDir
  #define OutDir "..\dist\release"
#endif

[Setup]
AppId={{05B35031-F675-4712-9221-9042E44D0BA8}
AppName=Formatador Delphi & SQL
AppVersion={#AppVersion}
AppVerName=Formatador Delphi & SQL {#AppVersion}
AppPublisher=Matheus Donadoni
AppPublisherURL=https://github.com/MatheusDonadoni2/f4d
AppSupportURL=https://github.com/MatheusDonadoni2/f4d/issues
VersionInfoVersion={#AppVersion}
; Por usuário: não pede administrador e instala em %LOCALAPPDATA%\Programs\f4d.
PrivilegesRequired=lowest
SetupIconFile=icon\f4d.ico
UninstallDisplayIcon={app}\app\Formatador.exe
DefaultDirName={autopf}\f4d
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir={#OutDir}
OutputBaseFilename=f4d-setup-{#AppVersion}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
ChangesEnvironment=yes
UninstallDisplayName=Formatador Delphi & SQL

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Components]
Name: "app"; Description: "Aplicativo com janela"; Types: full custom; Flags: fixed
Name: "cli"; Description: "Linha de comando (f4d para Delphi, fmtsql para SQL)"; Types: full custom

[Tasks]
Name: "addpath"; Description: "Adicionar f4d e fmtsql ao PATH (para usar em qualquer terminal)"; Components: cli
Name: "desktopicon"; Description: "Criar um atalho na área de trabalho"; Components: app; Flags: unchecked

[Files]
Source: "{#DistDir}\gui\Formatador\*"; DestDir: "{app}\app"; Components: app; Flags: recursesubdirs ignoreversion
Source: "{#DistDir}\cli-dir\f4d\*"; DestDir: "{app}\cli"; Components: cli; Flags: recursesubdirs ignoreversion
; O mesmo executável com outro nome age como fmtsql (veja cli.main_by_name).
Source: "{#DistDir}\cli-dir\f4d\f4d.exe"; DestDir: "{app}\cli"; DestName: "fmtsql.exe"; Components: cli; Flags: ignoreversion
Source: "..\LICENSE"; DestDir: "{app}\licencas"; DestName: "LICENSE-f4d-MIT.txt"; Flags: ignoreversion
Source: "licenses\*"; DestDir: "{app}\licencas"; Flags: ignoreversion skipifsourcedoesntexist

[Icons]
Name: "{autoprograms}\Formatador Delphi & SQL"; Filename: "{app}\app\Formatador.exe"; Components: app
Name: "{autodesktop}\Formatador Delphi & SQL"; Filename: "{app}\app\Formatador.exe"; Components: app; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Environment"; ValueType: expandsz; ValueName: "Path"; ValueData: "{olddata};{app}\cli"; \
  Check: NeedsAddPath(ExpandConstant('{app}\cli')); Tasks: addpath; Components: cli

[Run]
Filename: "{app}\app\Formatador.exe"; Description: "Abrir o Formatador"; Components: app; Flags: nowait postinstall skipifsilent

[Code]
const
  EnvKey = 'Environment';

function NeedsAddPath(Dir: string): Boolean;
var
  Orig: string;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Orig) then
  begin
    Result := True;
    exit;
  end;
  Result := Pos(';' + Uppercase(Dir) + ';', ';' + Uppercase(Orig) + ';') = 0;
end;

procedure RemoveFromPath(Dir: string);
var
  Orig, S: string;
  P: Integer;
begin
  if not RegQueryStringValue(HKCU, EnvKey, 'Path', Orig) then
    exit;
  S := ';' + Orig + ';';
  P := Pos(';' + Uppercase(Dir) + ';', Uppercase(S));
  if P = 0 then
    exit;
  Delete(S, P, Length(Dir) + 1);
  if (Length(S) > 0) and (S[1] = ';') then
    Delete(S, 1, 1);
  if (Length(S) > 0) and (S[Length(S)] = ';') then
    Delete(S, Length(S), 1);
  RegWriteExpandStringValue(HKCU, EnvKey, 'Path', S);
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usUninstall then
    RemoveFromPath(ExpandConstant('{app}\cli'));
  if (CurUninstallStep = usPostUninstall) and (not UninstallSilent) then
    if MsgBox('Apagar também seus perfis e configurações (pasta FormatadorDelphiSQL)?' + #13#10 +
              'Escolha Não para mantê-los.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      DelTree(ExpandConstant('{userappdata}\FormatadorDelphiSQL'), True, True, True);
end;
