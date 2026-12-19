unit ufrmHistorico;
interface
uses Winapi.Windows,System.SysUtils,System.Classes,Vcl.Forms,Vcl.Controls,Vcl.ComCtrls,Vcl.StdCtrls,uTipos,uRepositorioHistorico,uFormatacao;
type
TfrmHistorico=class(TForm)
lvwItens:TListView;
btnFechar:TButton;
btnExportar:TButton;
dlgSalvar:TSaveDialog;
procedure FormShow(Sender:TObject);
procedure btnFecharClick(Sender:TObject);
procedure btnExportarClick(Sender:TObject);
procedure lvwItensColumnClick(Sender:TObject;Column:TListColumn);
private
FRepositorio:TRepositorioHistorico;
FOrdemCrescente:Boolean;
procedure Carregar;
public
property Repositorio:TRepositorioHistorico read FRepositorio write FRepositorio;
end;
implementation
{$R *.dfm}
procedure TfrmHistorico.FormShow(Sender:TObject);begin Carregar end;
procedure TfrmHistorico.Carregar;
var Item:THistoricoItem;L:TListItem;
begin
if FRepositorio=nil then Exit;
lvwItens.Items.BeginUpdate;
try
lvwItens.Items.Clear;
for Item in FRepositorio.Listar(Date-30,Now,toSoma,'') do
begin
L:=lvwItens.Items.Add;
L.Caption:=FormatDateTime('dd/mm/yyyy hh:nn',Item.DataHora);
L.SubItems.Add(NomeOperacao(Item.Operacao));
L.SubItems.Add(Item.Expressao);
L.SubItems.Add(FormatarResultado(Item.Resultado));
end;
finally lvwItens.Items.EndUpdate;
end;
end;
procedure TfrmHistorico.btnFecharClick(Sender:TObject);begin Close end;
procedure TfrmHistorico.btnExportarClick(Sender:TObject);
var Linhas:TStringList;I:Integer;
begin
if not dlgSalvar.Execute then Exit;
Linhas:=TStringList.Create;
try
for I:=0 to lvwItens.Items.Count-1 do
Linhas.Add(lvwItens.Items[I].Caption+';'+lvwItens.Items[I].SubItems.CommaText);
Linhas.SaveToFile(dlgSalvar.FileName);
finally Linhas.Free end;
end;
procedure TfrmHistorico.lvwItensColumnClick(Sender:TObject;Column:TListColumn);
begin
FOrdemCrescente:=not FOrdemCrescente;
lvwItens.CustomSort(nil,Column.Index);
end;
end.
