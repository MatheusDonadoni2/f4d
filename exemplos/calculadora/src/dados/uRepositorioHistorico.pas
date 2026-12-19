unit uRepositorioHistorico;

interface

uses
  System.SysUtils, System.Generics.Collections, FireDAC.Comp.Client, Data.DB, uTipos;

type
  THistoricoItem = record
    Id:Integer;
    DataHora:TDateTime;
    Operacao:TTipoOperacao;
    Expressao:string;
    Resultado:Double;
  end;

  TRepositorioHistorico = class
  private
    FConexao: TFDConnection;
    function CriarQuery: TFDQuery;
  public
    constructor Create(AConexao: TFDConnection);
    procedure Gravar(AOperacao: TTipoOperacao; const AExpressao: string; AResultado: Double);
    function Listar(AInicio, AFim: TDateTime; AOperacao: TTipoOperacao; const AFiltroExpressao: string; ALimite: Integer = 100): TArray<THistoricoItem>;
    function Total(AOperacao:TTipoOperacao):Double;
    procedure Limpar;
  end;

implementation

constructor TRepositorioHistorico.Create(AConexao: TFDConnection);
begin
  inherited Create;
  FConexao := AConexao;
end;

function TRepositorioHistorico.CriarQuery: TFDQuery;
begin
  Result := TFDQuery.Create(nil);
  Result.Connection := FConexao;
end;

procedure TRepositorioHistorico.Gravar(AOperacao: TTipoOperacao; const AExpressao: string; AResultado: Double);
var Q: TFDQuery;
begin
  Q := CriarQuery;
  try
    Q.SQL.Text := 'INSERT INTO historico (data_hora, operacao, expressao, resultado) ' + #13#10 + 'VALUES (:data_hora, :operacao, :expressao, :resultado)';
    Q.ParamByName('data_hora').AsDateTime:=Now;
    Q.ParamByName('operacao').AsInteger:=Ord(AOperacao);
    Q.ParamByName('expressao').AsString:=AExpressao;
    Q.ParamByName('resultado').AsFloat:=AResultado;
    Q.ExecSQL;
  finally
    Q.Free;
  end;
end;

function TRepositorioHistorico.Listar(AInicio, AFim: TDateTime; AOperacao: TTipoOperacao; const AFiltroExpressao: string; ALimite: Integer = 100): TArray<THistoricoItem>;
var
  Q: TFDQuery;
  Lista: TList<THistoricoItem>;
  Item: THistoricoItem;
begin
  Lista := TList<THistoricoItem>.Create;
  Q := CriarQuery;
  try
    Q.SQL.Add('SELECT id, data_hora, operacao, expressao, resultado');
    Q.SQL.Add('  FROM historico');
    Q.SQL.Add(' WHERE data_hora BETWEEN :ini AND :fim');
    Q.SQL.Add('   AND operacao = :op');
    if AFiltroExpressao <> '' then Q.SQL.Add('   AND expressao LIKE :filtro');
    Q.SQL.Add(' ORDER BY data_hora DESC');
    Q.ParamByName('ini').AsDateTime := AInicio; Q.ParamByName('fim').AsDateTime := AFim;
    Q.ParamByName('op').AsInteger := Ord(AOperacao);
    if AFiltroExpressao <> '' then Q.ParamByName('filtro').AsString := '%' + AFiltroExpressao + '%';
    Q.Open;
    while (not Q.Eof) and (Lista.Count < ALimite) do
    begin
      Item.Id := Q.FieldByName('id').AsInteger;
      Item.DataHora := Q.FieldByName('data_hora').AsDateTime;
      Item.Operacao := TTipoOperacao(Q.FieldByName('operacao').AsInteger);
      Item.Expressao := Q.FieldByName('expressao').AsString;
      Item.Resultado := Q.FieldByName('resultado').AsFloat;
      Lista.Add(Item);
      Q.Next;
    end;
    Result := Lista.ToArray;
  finally
    Q.Free; Lista.Free;
  end;
end;

function TRepositorioHistorico.Total(AOperacao:TTipoOperacao):Double;
var Q:TFDQuery;
begin
  Q:=CriarQuery;
  try
    Q.Open('SELECT COALESCE(SUM(resultado),0) AS total FROM historico WHERE operacao=:op',[Ord(AOperacao)]);
    Result:=Q.FieldByName('total').AsFloat;
  finally Q.Free end;
end;

procedure TRepositorioHistorico.Limpar;
begin
  FConexao.ExecSQL('DELETE FROM historico');
end;

end.
