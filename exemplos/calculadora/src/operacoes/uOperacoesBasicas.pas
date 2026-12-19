unit uOperacoesBasicas;
interface
uses uTipos,uCalculoBase,uExcecoes;
type
TSoma=class(TCalculoBase)
protected function Calcular(const AOperandos:TOperandos):Double;override;
public function GetTipo:TTipoOperacao;override;
end;
TSubtracao=class(TCalculoBase)
protected
function Calcular(const AOperandos:TOperandos):Double;override;
public
function GetTipo:TTipoOperacao;override;
end;
TDivisao=class(TCalculoBase)
protected
procedure Validar(const AOperandos:TOperandos);override;
function Calcular(const AOperandos:TOperandos):Double;override;
public
function GetTipo:TTipoOperacao;override;
end;
implementation
function TSoma.GetTipo:TTipoOperacao;begin Result:=toSoma end;
function TSoma.Calcular(const AOperandos:TOperandos):Double;
var V:Double;
begin
Result:=0;
for V in AOperandos do Result:=Result+V;
end;
function TSubtracao.GetTipo:TTipoOperacao;begin Result:=toSubtracao end;
function TSubtracao.Calcular(const AOperandos:TOperandos):Double;
var I:Integer;
begin
Result:=AOperandos[0];
for I:=1 to High(AOperandos) do
Result:=Result-AOperandos[I];
end;
function TDivisao.GetTipo:TTipoOperacao;begin Result:=toDivisao end;
procedure TDivisao.Validar(const AOperandos:TOperandos);
var I:Integer;
begin
inherited Validar(AOperandos);
I:=1;
while I<=High(AOperandos) do begin
if AOperandos[I]=0 then raise EDivisaoPorZero.Create;
Inc(I);
end;
end;
function TDivisao.Calcular(const AOperandos:TOperandos):Double;
var I:Integer;
begin
Result:=AOperandos[0];
I:=1;
repeat
Result:=Result/AOperandos[I];Inc(I);
until I>High(AOperandos);
end;
end.
