unit uAcentuacaoUtf8;
interface
uses System.SysUtils;
function Descricao(ACodigo:Integer):string;
function Saudacao:string;
implementation
function Descricao(ACodigo:Integer):string;
begin
case ACodigo of
1:Result:='Operação concluída';
2:Result:='Divisão por zero não é permitida';
3:Result:='Parâmetro inválido: número de operandos';
else Result:='Código desconhecido';
end;
end;
function Saudacao:string;
begin Result:='Olá, usuário! Cálculo ágil e preciso' end; // ação, ônibus, coração
end.
