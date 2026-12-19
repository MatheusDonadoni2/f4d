unit uCalculoBase;

interface

uses System.SysUtils, System.Generics.Collections, uTipos, uExcecoes;

type
  ICalculo = interface
    ['{6F1B2C3D-4E5F-4A6B-8C7D-9E0F1A2B3C4D}']
    function Executar(const AOperandos: TOperandos): TResultadoCalculo;
    function GetTipo: TTipoOperacao;
    property Tipo: TTipoOperacao read GetTipo;
  end;

  TCalculoBase = class abstract(TInterfacedObject, ICalculo)
  strict private
    FTotalExecucoes: Integer;
  protected
    function Calcular(const AOperandos: TOperandos): Double; virtual; abstract;
    procedure Validar(const AOperandos: TOperandos); virtual;
  public
    function GetTipo: TTipoOperacao; virtual; abstract;
    function Executar(const AOperandos: TOperandos): TResultadoCalculo;
    property TotalExecucoes: Integer read FTotalExecucoes;
  end;

  TCalculoClass = class of TCalculoBase;

  TCache<TChave, TValor> = class
  private
    FItens: TDictionary<TChave, TValor>;
  public
    constructor Create;
    destructor Destroy; override;
    function Tentar(const AChave: TChave; out AValor: TValor): Boolean;
    procedure Guardar(const AChave: TChave; const AValor: TValor);
  end;

implementation

procedure TCalculoBase.Validar(const AOperandos: TOperandos);
begin
  if Length(AOperandos) = 0 then raise EOperandosInvalidos.CreateFmt(GetTipo, 'Esperado ao menos 1 operando, recebido %d', [Length(AOperandos)]);
  if Length(AOperandos) > MAX_OPERANDOS then
    raise EOperandosInvalidos.CreateFmt(GetTipo,'Maximo de %d operandos',[MAX_OPERANDOS]);
end;

function TCalculoBase.Executar(const AOperandos: TOperandos): TResultadoCalculo;
begin
  try
    Validar(AOperandos);
    Result := TResultadoCalculo.Ok(Calcular(AOperandos));
    Inc(FTotalExecucoes);
  except
    on E: ECalculoError do Result := TResultadoCalculo.Falha(E.Message);
    on E: Exception do begin
      Result := TResultadoCalculo.Falha('Erro inesperado: ' + E.Message);
    end;
  end;
end;

constructor TCache<TChave, TValor>.Create;
begin
  inherited;
  FItens := TDictionary<TChave, TValor>.Create;
end;

destructor TCache<TChave, TValor>.Destroy;
begin
  FItens.Free;
  inherited;
end;

function TCache<TChave, TValor>.Tentar(const AChave: TChave; out AValor: TValor): Boolean;
begin
  Result := FItens.TryGetValue(AChave, AValor);
end;

procedure TCache<TChave, TValor>.Guardar(const AChave: TChave; const AValor: TValor);
begin
  FItens.AddOrSetValue(AChave, AValor);
end;

end.
