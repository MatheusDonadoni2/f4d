unit uExemploLimpo;
interface
uses
  System.SysUtils;
type
  TMedia = class
  private
    FSoma: Double;
    FQtd: Integer;
  public
    procedure Adicionar(AValor: Double);
    function Valor: Double;
  end;
implementation

procedure TMedia.Adicionar(AValor: Double);
begin
  FSoma := FSoma + AValor;
  Inc(FQtd);
end;

function TMedia.Valor: Double;
begin
  if FQtd = 0 then Result := 0
  else Result := FSoma / FQtd;
end;
end.
