unit uIncompleto;
interface
uses System.SysUtils
type
TQuebrado=class
private
FValor:Integer
public
procedure Fazer(const A:Integer;
function Obter:Integer;
end
implementation
procedure TQuebrado.Fazer(const A:Integer;
begin
if A>1 then begin
FValor:=Calcular(A,
// aqui o programador esqueceu de fechar tudo
for I:=0 to
case FValor of
1: Foo(
