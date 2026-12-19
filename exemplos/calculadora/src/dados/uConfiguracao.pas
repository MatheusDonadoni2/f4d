unit uConfiguracao;
interface
uses System.SysUtils,System.IniFiles,uTipos;
type
TModoExibicao=(meNormal,meCientifico,meFinanceiro);
TConfiguracao=class
private
class var FInstancia:TConfiguracao;
var FArquivo:string;
FPrecisao:Integer;
FModo:TModoExibicao;
constructor CreatePrivado;
public
class function Instancia:TConfiguracao;
class procedure Liberar;
procedure Carregar;
procedure Salvar;
property Precisao:Integer read FPrecisao write FPrecisao;
property Modo:TModoExibicao read FModo write FModo;
end;
implementation
constructor TConfiguracao.CreatePrivado;
begin
inherited Create;
FArquivo:=ChangeFileExt(ParamStr(0),'.ini');
FPrecisao:=PRECISAO_PADRAO;
end;
class function TConfiguracao.Instancia:TConfiguracao;
begin
if FInstancia=nil then begin FInstancia:=TConfiguracao.CreatePrivado;FInstancia.Carregar; end;
Result:=FInstancia;
end;
class procedure TConfiguracao.Liberar;
begin FreeAndNil(FInstancia) end;
procedure TConfiguracao.Carregar;
var Ini:TIniFile;
begin
Ini:=TIniFile.Create(FArquivo);
try
with Ini do begin
FPrecisao:=ReadInteger('Calculo','Precisao',PRECISAO_PADRAO);
case ReadInteger('Exibicao','Modo',0) of
1:FModo:=meCientifico;
2:FModo:=meFinanceiro;
else FModo:=meNormal;
end;
end;
finally Ini.Free;
end;
end;
procedure TConfiguracao.Salvar;
var Ini:TIniFile;
begin
Ini:=TIniFile.Create(FArquivo);
try
Ini.WriteInteger('Calculo','Precisao',FPrecisao);
Ini.WriteInteger('Exibicao','Modo',Ord(FModo));
finally
Ini.Free
end;
end;
initialization
finalization
TConfiguracao.Liberar;
end.
