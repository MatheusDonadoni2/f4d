unit ufraTeclado;

interface

uses
  System.SysUtils, System.Classes, Vcl.Controls, Vcl.Forms, Vcl.StdCtrls, Vcl.ExtCtrls;

type
  TfraTeclado = class(TFrame)
    gridTeclas: TGridPanel;
    btn0, btn1, btn2, btn3, btn4, btn5, btn6, btn7, btn8, btn9: TButton;
    btnVirgula, btnPontoVirgula, btnSinal: TButton;
    procedure TeclaClick(Sender: TObject);
    procedure btnSinalClick(Sender: TObject);
  private
    FVisor: TEdit;
  public
    property Visor: TEdit read FVisor write FVisor;
  end;

implementation

{$R *.dfm}

procedure TfraTeclado.TeclaClick(Sender: TObject);
begin
  if FVisor=nil then Exit;
  if Sender is TButton then FVisor.SelText:=(Sender as TButton).Caption;
  FVisor.SetFocus;
end;

procedure TfraTeclado.btnSinalClick(Sender: TObject);
begin
  if FVisor = nil then Exit;
  if (FVisor.Text <> '') and (FVisor.Text[1] = '-') then FVisor.Text := Copy(FVisor.Text, 2, MaxInt)
  else FVisor.Text := '-' + FVisor.Text;
end;

end.
