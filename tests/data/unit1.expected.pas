unit Unit1;

interface

uses
  System.SysUtils, System.Classes;

type
  TFoo = class(TObject)
  private
    FName: string;
    FAge: Integer;
  public
    constructor Create(const AName: string);
    procedure DoIt(a, b: Integer); virtual;
    property Name: string read FName write FName;
  end;

implementation

uses
  Vcl.Dialogs;

var
  GCount: Integer;
  GName: string;

{ TFoo }

constructor TFoo.Create(const AName: string);
begin
  inherited Create;
  FName := AName;
end;

procedure TFoo.DoIt(a, b: Integer);
var
  i: Integer;
  s: string;
begin
  if a > b then
  begin
    for i := 0 to 10 do
      s := s + IntToStr(i);
  end
  else
    Exit;
  case a of
    1: Foo;
    2:
    begin
      Bar;
      Baz
    end;
    else
      Qux;
  end;
  try
    DoSomething(a, b);
  except
    on E: Exception do
      ShowMessage(E.Message);
  end;
  repeat
    Inc(i);
  until i > 10;
  x := -1 + (a * b) - Foo(-2);
  if (a = 1) and not (b = 2) then ShowMessage('x'); // trailing
end;

initialization
  GCount := 0;

end.
