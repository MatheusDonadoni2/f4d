program Calculadora;
uses
  Vcl.Forms,
  ufrmCalculadora in 'src\ui\forms\ufrmCalculadora.pas' {frmCalculadora},
  ufrmHistorico in 'src\ui\forms\ufrmHistorico.pas' {frmHistorico},
  ufraTeclado in 'src\ui\frames\ufraTeclado.pas' {fraTeclado: TFrame},
  uTipos in 'src\core\uTipos.pas',
  uCalculadora in 'src\componente\uCalculadora.pas';
{$R *.res}
begin
  Application.Initialize;Application.MainFormOnTaskbar:=True;
  Application.CreateForm(TfrmCalculadora,frmCalculadora);
  Application.Run;
end.
