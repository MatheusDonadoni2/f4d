unit uFormatacao;
interface
uses System.SysUtils,uTipos;
function FormatarResultado(AValor:Double;APrecisao:Integer=PRECISAO_PADRAO):string;
function SomenteNumeros(const ATexto:string):string;
function ExpressaoParaTexto(ATipo:TTipoOperacao;const AOperandos:TOperandos):string;
implementation
function FormatarResultado(AValor:Double;APrecisao:Integer):string;
begin
if Frac(AValor)=0 then Result:=FormatFloat('#,##0',AValor)
else Result:=Format('%.*f',[APrecisao,AValor]);
end;
function SomenteNumeros(const ATexto:string):string;
var C:Char;
begin
Result:='';
for C in ATexto do if CharInSet(C,['0'..'9',',','.','-']) then Result:=Result+C;
end;
function ExpressaoParaTexto(ATipo:TTipoOperacao;const AOperandos:TOperandos):string;
const SEPARADOR:array[TTipoOperacao] of string=(' + ',' - ',' x ',' / ',' ^ ',' % ',' j ',' jc ');
var I:Integer;Linhas:string;
begin
Result:='';
for I:=0 to High(AOperandos) do begin
if I>0 then Result:=Result+SEPARADOR[ATipo];
Result:=Result+FormatarResultado(AOperandos[I],2);
end;
Linhas:='Expressao:'+#9+Result+#13#10+'Tipo:'+#9+NomeOperacao(ATipo);
Result:=Linhas;
end;
end.
