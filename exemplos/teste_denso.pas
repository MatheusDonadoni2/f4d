unit uTesteDenso;

{$IFDEF FPC}{$MODE DELPHI}{$ENDIF}
{$I Compilador.inc}
{$M+}

interface

uses
  Winapi.Windows, Winapi.Messages, System.SysUtils, System.Classes, System.Generics.Collections,
  System.Generics.Defaults,
  System.Math, System.JSON, System.RegularExpressions, Data.DB, FireDAC.Comp.Client, Vcl.Forms, Vcl.Dialogs,
{$IFDEF MSWINDOWS}Winapi.ShellAPI,{$ENDIF} uTipos;

const
  VERSAO_MAJOR = 1;
  VERSAO_MINOR = 4;
  NOME_APP = 'Sistema de Vendas'; // nome exibido
  MAX_TENTATIVAS = 3;
  TAXAS: array[0..3] of Double = (0.05, 0.1, 0.15, 0.2);
  SQL_BASE = 'SELECT p.ID, p.NOME, SUM(i.QTD*i.VALOR) AS TOTAL ' +
    'FROM PEDIDO p INNER JOIN ITEM i ON i.PEDIDO_ID=p.ID ' +
    'WHERE p.DATA BETWEEN :INI AND :FIM GROUP BY p.ID, p.NOME';

type
  EErroNegocio = class(Exception);
  EErroValidacao = class(EErroNegocio)
  private
    FCampo: string;
  public
    constructor Create(const ACampo, AMsg: string); reintroduce;
    property Campo: string read FCampo;
  end;

  TStatusPedido = (spAberto, spFaturado, spCancelado, spEntregue);
  TStatusSet = set of TStatusPedido;
  TCallback<T> = reference to function(const AValor: T): Boolean;
  TNotifica = procedure(Sender: TObject; const Msg: string) of object;
  PItem = ^TItem;

  TItem = record
    Codigo: Integer;
    Descricao: string;
    Qtd, Valor: Double;
    function Total: Double; inline;
    class operator Implicit(const A: TItem): Double;
    class function Novo(ACodigo: Integer; const ADesc: string): TItem; static;
  end;

  IRepositorio<T: class> = interface
    ['{A1B2C3D4-E5F6-4711-8899-AABBCCDDEEFF}']
    function Buscar(const AId: Integer): T;
    procedure Salvar(const AObj: T);
    function Listar(const AFiltro: string = ''): TArray<T>;
  end;

  [Serializable]
  TPedido = class(TInterfacedObject, IDisposable)
  strict private
    FId: Integer;
    FItens: TList<TItem>;
    FStatus: TStatusPedido;
    FOnMudou: TNotifica;
    class var FContador: Integer;
    function GetTotal: Double;
    procedure SetStatus(const Value: TStatusPedido);
  protected
    procedure Notificar(const AMsg: string); virtual;
  public
    constructor Create(AId: Integer); overload;
    constructor Create; overload;
    destructor Destroy; override;
    procedure AdicionarItem(const AItem: TItem); overload;
    procedure AdicionarItem(ACodigo: Integer; const ADesc: string; AQtd, AValor: Double); overload;
    function Filtrar(const APredicado: TFunc<TItem, Boolean>): TArray<TItem>;
    procedure Dispose;
    class function Proximo: Integer; static;
    property Id: Integer read FId;
    property Itens: TList<TItem> read FItens;
    property Total: Double read GetTotal;
    property Status: TStatusPedido read FStatus write SetStatus default spAberto;
    property OnMudou: TNotifica read FOnMudou write FOnMudou;
  end;

  TRepositorioPedido = class(TInterfacedObject, IRepositorio<TPedido>)
  private
    FConn: TFDConnection;
    function CriarQuery(const ASQL: string): TFDQuery;
  public
    constructor Create(AConn: TFDConnection);
    function Buscar(const AId: Integer): TPedido;
    procedure Salvar(const AObj: TPedido);
    function Listar(const AFiltro: string = ''): TArray<TPedido>;
  end;

function CalcularDesconto(const AValor: Double; ATipo: Integer; out ADesc: Double): Boolean;
procedure Log(const AFmt: string; const AArgs: array of const);

implementation

uses
  System.StrUtils, System.DateUtils;

var
  GLogAtivo: Boolean = True;
  GNivel: Integer;

{ EErroValidacao }

constructor EErroValidacao.Create(const ACampo, AMsg: string);
begin
  inherited Create(Format('[%s] %s', [ACampo, AMsg]));
  FCampo := ACampo;
end;

{ TItem }

function TItem.Total: Double;
begin
  Result := Qtd * Valor;
end;

class operator TItem.Implicit(const A: TItem): Double;
begin
  Result := A.Total
end;

class function TItem.Novo(ACodigo: Integer; const ADesc: string): TItem;
begin
  Result.Codigo := ACodigo;
  Result.Descricao := ADesc;
  Result.Qtd := 1;
  Result.Valor := 0;
end;

{ TPedido }

constructor TPedido.Create(AId: Integer);
begin
  inherited Create;
  FId := AId;
  FItens := TList<TItem>.Create;
  FStatus := spAberto;
  Inc(FContador);
end;

constructor TPedido.Create;
begin
  Create(Proximo);
end;

destructor TPedido.Destroy;
begin
  FreeAndNil(FItens);
  inherited;
end;

class function TPedido.Proximo: Integer;
begin
  Result := FContador + 1;
end;

function TPedido.GetTotal: Double;
var
  Item: TItem;
begin
  Result := 0;
  for Item in FItens do Result := Result + Item.Total;
end;

procedure TPedido.SetStatus(const Value: TStatusPedido);
begin
  if FStatus = Value then Exit;
  if (FStatus = spCancelado) or ((FStatus = spEntregue) and (Value <> spEntregue)) then
    raise EErroNegocio.CreateFmt('Transicao invalida: %d -> %d', [Ord(FStatus), Ord(Value)])
  else
  begin
    FStatus := Value;
    Notificar('Status alterado');
  end;
end;

procedure TPedido.Notificar(const AMsg: string);
begin
  if Assigned(FOnMudou) then FOnMudou(Self, AMsg);
end;

procedure TPedido.AdicionarItem(const AItem: TItem);
begin
  if AItem.Qtd <= 0 then raise EErroValidacao.Create('Qtd', 'Quantidade deve ser positiva');
  FItens.Add(AItem);
end;

procedure TPedido.AdicionarItem(ACodigo: Integer; const ADesc: string; AQtd, AValor: Double);
var
  Item: TItem;
begin
  Item := TItem.Novo(ACodigo, ADesc);
  Item.Qtd := AQtd;
  Item.Valor := AValor;
  AdicionarItem(Item);
end;

function TPedido.Filtrar(const APredicado: TFunc<TItem, Boolean>): TArray<TItem>;
var
  Lista: TList<TItem>;
  I: Integer;
begin
  Lista := TList<TItem>.Create;
  try
    for I := 0 to FItens.Count - 1 do
      if APredicado(FItens[I]) then Lista.Add(FItens[I]);
    Result := Lista.ToArray;
  finally
    Lista.Free;
  end;
end;

procedure TPedido.Dispose;
begin
  Free;
end;

{ TRepositorioPedido }

constructor TRepositorioPedido.Create(AConn: TFDConnection);
begin
  inherited Create;
  FConn := AConn;
end;

function TRepositorioPedido.CriarQuery(const ASQL: string): TFDQuery;
begin
  Result := TFDQuery.Create(nil);
  Result.Connection := FConn;
  Result.SQL.Text := ASQL;
end;

function TRepositorioPedido.Buscar(const AId: Integer): TPedido;
var
  Q: TFDQuery;
begin
  Result := nil;
  Q := CriarQuery('SELECT ID, STATUS FROM PEDIDO WHERE ID = :ID');
  try
    Q.ParamByName('ID').AsInteger := AId;
    Q.Open;
    if not Q.IsEmpty then
    begin
      Result := TPedido.Create(Q.FieldByName('ID').AsInteger);
      Result.Status := TStatusPedido(Q.FieldByName('STATUS').AsInteger);
    end;
  finally
    Q.Free
  end;
end;

procedure TRepositorioPedido.Salvar(const AObj: TPedido);
var
  Q: TFDQuery;
  Item: TItem;
begin
  FConn.StartTransaction;
  try
    Q := CriarQuery('UPDATE PEDIDO SET STATUS = :S WHERE ID = :ID');
    try
      Q.ParamByName('S').AsInteger := Ord(AObj.Status);
      Q.ParamByName('ID').AsInteger := AObj.Id;
      Q.ExecSQL;
    finally
      Q.Free;
    end;
    for Item in AObj.Itens do
    begin
      Q := CriarQuery('INSERT INTO ITEM (PEDIDO_ID, CODIGO, QTD, VALOR) VALUES (:P, :C, :Q, :V)');
      try
        Q.ParamByName('P').AsInteger := AObj.Id;
        Q.ParamByName('C').AsInteger := Item.Codigo;
        Q.ParamByName('Q').AsFloat := Item.Qtd;
        Q.ParamByName('V').AsFloat := Item.Valor;
        Q.ExecSQL;
      finally
        Q.Free
      end;
    end;
    FConn.Commit;
  except
    on E: EErroNegocio do
    begin
      FConn.Rollback;
      raise;
    end;
    on E: Exception do
    begin
      FConn.Rollback;
      Log('Falha ao salvar pedido %d: %s', [AObj.Id, E.Message]);
      raise;
    end;
  end;
end;

function TRepositorioPedido.Listar(const AFiltro: string = ''): TArray<TPedido>;
var
  Q: TFDQuery;
  L: TObjectList<TPedido>;
begin
  L := TObjectList<TPedido>.Create(False);
  try
    Q := CriarQuery(IfThen(AFiltro = '', 'SELECT ID FROM PEDIDO', 'SELECT ID FROM PEDIDO WHERE ' + AFiltro));
    try
      Q.Open;
      while not Q.Eof do
      begin
        L.Add(Buscar(Q.Fields[0].AsInteger));
        Q.Next;
      end;
    finally
      Q.Free;
    end;
    Result := L.ToArray;
  finally
    L.Free;
  end;
end;

function CalcularDesconto(const AValor: Double; ATipo: Integer; out ADesc: Double): Boolean;
label
  Fim;
begin
  Result := True;
  ADesc := 0;
  case ATipo of
    0: ADesc := 0;
    1, 2: ADesc := AValor * TAXAS[ATipo];
    3..5:
    begin
      ADesc := AValor * TAXAS[3];
      if ADesc > 1000 then ADesc := 1000;
    end;
    else
    begin
      Result := False;
      goto Fim;
    end;
  end;
  ADesc := RoundTo(ADesc, -2);
  Fim:
end;

procedure Log(const AFmt: string; const AArgs: array of const);
begin
  if not GLogAtivo then Exit;
  Inc(GNivel);
  try
{$IFDEF DEBUG}
    OutputDebugString(PChar(Format(AFmt, AArgs)));
{$ELSE}
    Writeln(FormatDateTime('hh:nn:ss', Now), ' ', Format(AFmt, AArgs));
{$ENDIF}
  finally
    Dec(GNivel);
  end;
end;

procedure Processar(const Pedidos: TArray<TPedido>);
var
  Total: Double;
  Maiores: TArray<TItem>;
  Somar: TProc<TPedido>;
  P: TPedido;
  Regex: TRegEx;
  Texto: string;
begin
  Total := 0;
  Somar := procedure(APedido: TPedido)
  begin
    Total := Total + APedido.Total;
  end;
  for P in Pedidos do Somar(P);
  Maiores := Pedidos[0].Filtrar(
    function(I: TItem): Boolean
    begin
      Result := I.Total > 100
    end
  );
  Regex := TRegEx.Create('^\d{3}-[A-Z]{2}$', [roIgnoreCase]);
  Texto := 'linha 1'#13#10'linha 2'#9'tab' + #32 + 'fim';
  if Regex.IsMatch(Texto) and (Length(Maiores) > 0) or not GLogAtivo then
    Log('Total=%.2f', [Total])
  else if Total > 1e6 then
    Log('Muito alto')
  else
    Log('Normal');
  repeat
    Dec(GNivel)
  until GNivel <= 0;
  with Pedidos[0] do
    if Status in [spAberto, spFaturado] then Notificar('ok');
end;

{$IFDEF CPUX86}
function SomarAsm(A, B: Integer): Integer;
asm
  mov eax,A
  add eax,B   // soma
end;
{$ENDIF}

initialization
  GNivel := 0;
{$IFDEF DEBUG}
  GLogAtivo := True; {$ENDIF}

finalization
  GLogAtivo := False;

end.
