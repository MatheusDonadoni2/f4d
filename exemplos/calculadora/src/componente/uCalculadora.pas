unit uCalculadora;
{$I ..\util\Calculadora.inc}
interface
uses System.Classes,System.SysUtils,uTipos,uExcecoes,uOperacaoFactory;
type
  [ComponentPlatformsAttribute(pidWin32 or pidWin64)]
  TCalculadora=class(TComponent)
  private
    FOperandos:TOperandos;
    FOperacao:TTipoOperacao;
    FResultado:Double;
    FPrecisao:Integer;
    FOnCalculou:TCalculoEvent;
    FOnErro:TNotifyEvent;
    procedure SetPrecisao(const Value:Integer);
    procedure DispararCalculou(const AResultado:TResultadoCalculo);
  protected
    procedure Loaded;override;
  public
    constructor Create(AOwner:TComponent);override;
    procedure Limpar;
    procedure AdicionarOperando(AValor:Double);overload;
    procedure AdicionarOperando(const ATexto:string);overload;
    function Calcular:TResultadoCalculo;overload;
    function Calcular(AOperacao:TTipoOperacao;const AValores:array of Double):TResultadoCalculo;overload;
    property Resultado:Double read FResultado;
    property Operandos:TOperandos read FOperandos;
  published
    property Operacao:TTipoOperacao read FOperacao write FOperacao default toSoma;
    property Precisao:Integer read FPrecisao write SetPrecisao default PRECISAO_PADRAO;
    property OnCalculou:TCalculoEvent read FOnCalculou write FOnCalculou;
    property OnErro:TNotifyEvent read FOnErro write FOnErro;
  end;
procedure Register;
implementation
{$R *.dcr}
procedure Register;
begin
  RegisterComponents('Calculo',[TCalculadora]);
end;
constructor TCalculadora.Create(AOwner:TComponent);
begin
  inherited Create(AOwner);
  FPrecisao:=PRECISAO_PADRAO;
  FOperacao:=toSoma;
end;
procedure TCalculadora.Loaded;
begin
  inherited;
  {$IFDEF CALC_LOG}
  OutputDebugString(PChar('Calculadora carregada: '+Name));
  {$ENDIF}
end;
procedure TCalculadora.SetPrecisao(const Value:Integer);
begin
  if (Value<0) or (Value>15) then raise ECalculoError.Create(FOperacao,'Precisao deve estar entre 0 e 15') else FPrecisao:=Value;
end;
procedure TCalculadora.Limpar;begin SetLength(FOperandos,0);FResultado:=0 end;
procedure TCalculadora.AdicionarOperando(AValor:Double);
begin
  SetLength(FOperandos,Length(FOperandos)+1);
  FOperandos[High(FOperandos)]:=AValor;
end;
procedure TCalculadora.AdicionarOperando(const ATexto:string);
var LValor:Double;
begin
  if TryStrToFloat(ATexto,LValor) then AdicionarOperando(LValor)
  else raise EOperandosInvalidos.CreateFmt(FOperacao,'Valor invalido: "%s"',[ATexto]);
end;
procedure TCalculadora.DispararCalculou(const AResultado:TResultadoCalculo);
begin
  if Assigned(FOnCalculou) then FOnCalculou(Self,AResultado);
end;
function TCalculadora.Calcular:TResultadoCalculo;
begin
  try
    FResultado:=TOperacaoFactory.Calcular(FOperacao,FOperandos);
    Result:=TResultadoCalculo.Ok(FResultado);
  except
    on E:Exception do
    begin
      Result:=TResultadoCalculo.Falha(E.Message);
      if Assigned(FOnErro) then FOnErro(Self);
    end;
  end;
  DispararCalculou(Result);
end;
function TCalculadora.Calcular(AOperacao:TTipoOperacao;const AValores:array of Double):TResultadoCalculo;
var I:Integer;
begin
  Limpar;FOperacao:=AOperacao;
  for I:=Low(AValores) to High(AValores) do AdicionarOperando(AValores[I]);
  Result:=Calcular;
end;
end.
