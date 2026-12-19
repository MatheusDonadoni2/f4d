unit uMatematica;
{$I Calculadora.inc}
interface
uses System.Math,System.SysUtils;
function Fatorial(N:Integer):Int64;inline;
function MDC(A,B:Integer):Integer;overload;
function MDC(const Valores:array of Integer):Integer;overload;
function Arredondar(AValor:Double;ACasas:Integer=2):Double;inline;
function SomaRapida(const A:array of Double):Double;
implementation
function Fatorial(N:Integer):Int64;
begin
if N<0 then raise EArgumentOutOfRangeException.Create('N deve ser >= 0');
Result:=1;
while N>1 do begin Result:=Result*N;Dec(N) end;
end;
function MDC(A,B:Integer):Integer;
var T:Integer;
begin
A:=Abs(A);B:=Abs(B);
while B<>0 do
begin
T:=B;B:=A mod B;A:=T;
end;
Result:=A;
end;
function MDC(const Valores:array of Integer):Integer;
var I:Integer;
begin
Result:=0;
for I:=Low(Valores) to High(Valores) do begin
Result:=MDC(Result,Valores[I]);
if Result=1 then Break;
end;
end;
function Arredondar(AValor:Double;ACasas:Integer=2):Double;
begin Result:=RoundTo(AValor,-ACasas) end;
function SomaRapida(const A:array of Double):Double;
label Fim;
var I:Integer;
begin
Result:=0;
if Length(A)=0 then goto Fim;
{$IFDEF CALC_ASM_X86}
asm
  xor eax, eax
  mov ecx, ecx
end;
{$ENDIF}
for I:=0 to High(A) do Result:=Result+A[I];
Fim:
end;
end.
