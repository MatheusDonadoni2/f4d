unit uOperacoesFinanceiras;

interface

uses
  System.Math, uTipos, uCalculoBase, uExcecoes;

type
  TJurosCompostos = class(TCalculoBase)
  protected
    function Calcular(const AOperandos: TOperandos): Double; override;
  public
    function GetTipo: TTipoOperacao; override;
  end;

  TPercentual = class(TCalculoBase)
  protected
    function Calcular(const AOperandos: TOperandos): Double; override;
  public
    function GetTipo: TTipoOperacao; override;
  end;

function ClassificarTaxa(ATaxa: Double): string;

implementation

function TJurosCompostos.GetTipo: TTipoOperacao;
begin
  Result := toJurosCompostos;
end;

// operandos: capital, taxa (em %), periodos
function TJurosCompostos.Calcular(const AOperandos: TOperandos): Double;
var
  LCapital, LTaxa: Double;
  LPeriodos, I: Integer;
begin
  if Length(AOperandos) <> 3 then raise EOperandosInvalidos.CreateFmt(toJurosCompostos, 'Informe capital, taxa e periodos (recebido %d valores)', [Length(AOperandos)]);
  LCapital := AOperandos[0]; LTaxa := AOperandos[1] / 100; LPeriodos := Round(AOperandos[2]);
  Result := LCapital;
  for I := 1 to LPeriodos do Result := Result * (1 + LTaxa);
  Result := RoundTo(Result, -PRECISAO_PADRAO);
end;

function TPercentual.GetTipo: TTipoOperacao;
begin
  Result := toPercentual;
end;

function TPercentual.Calcular(const AOperandos: TOperandos): Double;
begin
  if Length(AOperandos) = 2 then Result := AOperandos[0] * AOperandos[1] / 100
  else if Length(AOperandos) = 1 then Result := AOperandos[0] / 100
  else raise EOperandosInvalidos.CreateFmt(toPercentual, 'Operandos invalidos: %d', [Length(AOperandos)]);
end;

function ClassificarTaxa(ATaxa: Double): string;
var
  LFaixa: Integer;
begin
  LFaixa := Trunc(ATaxa);
  case LFaixa of
    0: Result := 'Isenta';
    1, 2, 3: Result := 'Baixa';
    4..9: begin
      Result := 'Media';
    end;
    10..99: Result := 'Alta';
  else
    Result := 'Abusiva';
  end;
end;

end.
