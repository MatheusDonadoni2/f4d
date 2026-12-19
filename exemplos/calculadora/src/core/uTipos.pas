unit uTipos;
{$I ..\util\Calculadora.inc}
interface
uses System.SysUtils,System.Classes,System.Generics.Collections;
type
TTipoOperacao=(toSoma,toSubtracao,toMultiplicacao,toDivisao,toPotencia,toPercentual,toJurosSimples,toJurosCompostos);
TOperacoes = set of TTipoOperacao;
TOperandos=TArray<Double>;
TResultadoCalculo=record
Valor:Double;
Sucesso:Boolean;
Mensagem:string;
class function Ok(AValor:Double):TResultadoCalculo;static;
class function Falha(const AMsg:string):TResultadoCalculo;static;
end;
TCalculoEvent=procedure(Sender:TObject;const AResultado:TResultadoCalculo) of object;
TFuncaoCalculo=reference to function(const AOperandos:TOperandos):Double;
const
 PRECISAO_PADRAO=6;MAX_OPERANDOS = 16;
 NOMES_OPERACAO:array[TTipoOperacao] of string=('Soma','Subtracao','Multiplicacao','Divisao','Potencia','Percentual','Juros simples','Juros compostos');
 OPERACOES_FINANCEIRAS:TOperacoes=[toPercentual,toJurosSimples,toJurosCompostos];
function NomeOperacao(ATipo:TTipoOperacao):string;
implementation
function NomeOperacao(ATipo:TTipoOperacao):string;
begin Result:=NOMES_OPERACAO[ATipo] end;
class function TResultadoCalculo.Ok(AValor:Double):TResultadoCalculo;
begin Result.Valor:=AValor;Result.Sucesso:=True;Result.Mensagem:='' end;
class function TResultadoCalculo.Falha(const AMsg:string):TResultadoCalculo;
begin
Result.Valor:=0; Result.Sucesso:=False; Result.Mensagem:=AMsg;
end;
end.
