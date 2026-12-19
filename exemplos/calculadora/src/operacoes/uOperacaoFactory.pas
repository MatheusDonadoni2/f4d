unit uOperacaoFactory;

interface

uses
  System.SysUtils, System.Generics.Collections, uTipos, uCalculoBase, uExcecoes;

type
  TOperacaoFactory = class sealed
  strict private
    class var FRegistro: TDictionary<TTipoOperacao, TFuncaoCalculo>;
    class var FCache: TCache<string, Double>;
    class constructor Create;
    class destructor Destroy;
  public
    class procedure Registrar(ATipo: TTipoOperacao; const AFuncao: TFuncaoCalculo);
    class function Existe(ATipo: TTipoOperacao): Boolean;
    class function Calcular(ATipo: TTipoOperacao; const AOperandos: TOperandos): Double;
  end;

implementation

uses System.Math;

class constructor TOperacaoFactory.Create;
begin
  FRegistro := TDictionary<TTipoOperacao, TFuncaoCalculo>.Create;
  FCache := TCache<string, Double>.Create;
  Registrar(toSoma, function(const O: TOperandos): Double
  var V: Double;
  begin
    Result := 0;
    for V in O do Result := Result + V;
  end);
  Registrar(toMultiplicacao,function(const O:TOperandos):Double begin
    Result:=1;
    for var V in O do Result:=Result*V;
  end);
  Registrar(toPotencia, function(const O: TOperandos): Double begin if Length(O) <> 2 then raise EOperandosInvalidos.CreateFmt(toPotencia, 'Potencia exige 2 operandos, recebido %d', [Length(O)]); Result := Power(O[0], O[1]) end);
end;

class destructor TOperacaoFactory.Destroy;
begin
  FRegistro.Free; FCache.Free;
end;

class procedure TOperacaoFactory.Registrar(ATipo: TTipoOperacao; const AFuncao: TFuncaoCalculo);
begin
  FRegistro.AddOrSetValue(ATipo, AFuncao);
end;

class function TOperacaoFactory.Existe(ATipo: TTipoOperacao): Boolean;
begin
  Result := FRegistro.ContainsKey(ATipo);
end;

class function TOperacaoFactory.Calcular(ATipo: TTipoOperacao; const AOperandos: TOperandos): Double;
var
  LFuncao: TFuncaoCalculo;
  LChave: string;
  I: Integer;
begin
  LChave := NomeOperacao(ATipo);
  for I := 0 to High(AOperandos) do LChave := LChave + '|' + FloatToStr(AOperandos[I]);
  if FCache.Tentar(LChave, Result) then Exit;
  if not FRegistro.TryGetValue(ATipo, LFuncao) then
    raise ECalculoError.Create(ATipo, Format('Operacao "%s" nao registrada', [NomeOperacao(ATipo)]));
  Result := LFuncao(AOperandos);
  FCache.Guardar(LChave, Result);
end;

end.
