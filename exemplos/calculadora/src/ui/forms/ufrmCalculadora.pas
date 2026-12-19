unit ufrmCalculadora;

interface

uses
  Winapi.Windows, Winapi.Messages, System.SysUtils, System.Classes, Vcl.Graphics, Vcl.Controls, Vcl.Forms,
  Vcl.Dialogs, Vcl.StdCtrls, Vcl.ExtCtrls, uTipos, uCalculadora, ufraTeclado, uFormatacao;

type
  TfrmCalculadora = class(TForm)
    pnlTopo: TPanel;
    edtVisor: TEdit;
    cmbOperacao: TComboBox;
    lblStatus: TLabel;
    btnCalcular: TButton;
    btnLimpar: TButton;
    btnHistorico: TButton;
    fraTeclado1: TfraTeclado;
    Calculadora1: TCalculadora;
    procedure FormCreate(Sender: TObject);
    procedure btnCalcularClick(Sender: TObject);
    procedure btnLimparClick(Sender: TObject);
    procedure btnHistoricoClick(Sender: TObject);
    procedure Calculadora1Calculou(Sender: TObject; const AResultado: TResultadoCalculo);
    procedure edtVisorKeyPress(Sender: TObject; var Key: Char);
  private
    procedure PreencherOperacoes;
    procedure AtualizarStatus(const AMsg: string; AErro: Boolean = False);
  public
    { Public declarations }
  end;

var
  frmCalculadora: TfrmCalculadora;

implementation

{$R *.dfm}

uses ufrmHistorico;

procedure TfrmCalculadora.FormCreate(Sender: TObject);
begin
  PreencherOperacoes;
  fraTeclado1.Visor:=edtVisor;
end;

procedure TfrmCalculadora.PreencherOperacoes;
var T: TTipoOperacao;
begin
  cmbOperacao.Items.BeginUpdate;
  try
    cmbOperacao.Items.Clear;
    for T := Low(TTipoOperacao) to High(TTipoOperacao) do cmbOperacao.Items.AddObject(NomeOperacao(T), TObject(Ord(T)));
    cmbOperacao.ItemIndex := 0;
  finally cmbOperacao.Items.EndUpdate end;
end;

procedure TfrmCalculadora.AtualizarStatus(const AMsg: string; AErro: Boolean);
begin
  lblStatus.Caption:=AMsg;
  if AErro then lblStatus.Font.Color:=clRed else lblStatus.Font.Color:=clWindowText;
end;

procedure TfrmCalculadora.btnCalcularClick(Sender: TObject);
var
  Partes: TArray<string>;
  S: string;
begin
  Calculadora1.Limpar;
  Calculadora1.Operacao := TTipoOperacao(Integer(cmbOperacao.Items.Objects[cmbOperacao.ItemIndex]));
  Partes := edtVisor.Text.Split([';']);
  for S in Partes do
    if Trim(S) <> '' then Calculadora1.AdicionarOperando(SomenteNumeros(S));
  Calculadora1.Calcular;
end;

procedure TfrmCalculadora.Calculadora1Calculou(Sender: TObject; const AResultado: TResultadoCalculo);
begin
  if AResultado.Sucesso then begin
    edtVisor.Text := FormatarResultado(AResultado.Valor);
    AtualizarStatus('OK');
  end else AtualizarStatus(AResultado.Mensagem, True);
end;

procedure TfrmCalculadora.btnLimparClick(Sender: TObject);
begin
  edtVisor.Clear; Calculadora1.Limpar; AtualizarStatus('');
end;

procedure TfrmCalculadora.btnHistoricoClick(Sender: TObject);
begin
  with TfrmHistorico.Create(Self) do
  try
    ShowModal;
  finally
    Free;
  end;
end;

procedure TfrmCalculadora.edtVisorKeyPress(Sender: TObject; var Key: Char);
begin
  if not CharInSet(Key, ['0'..'9', ',', '.', ';', '-', #8, #13]) then
  begin
    Key := #0;
    Beep;
  end
  else if Key = #13 then
  begin
    Key := #0;
    btnCalcular.Click;
  end;
end;

end.
