unit uExcecoes;

interface

uses
  System.SysUtils, uTipos;

type
  ECalculoError = class(Exception)
  private
    FTipo:TTipoOperacao;
  public
    constructor Create(ATipo:TTipoOperacao;const AMsg:string);
    property Tipo:TTipoOperacao read FTipo;
  end;

  EDivisaoPorZero=class(ECalculoError)
  public constructor Create;
  end;
  EOperandosInvalidos = class( ECalculoError )
  public
    constructor CreateFmt(ATipo:TTipoOperacao;const AFormato:string;const AArgs:array of const);
  end;

implementation

constructor ECalculoError.Create(ATipo:TTipoOperacao;const AMsg:string);
begin
  inherited Create(AMsg);FTipo:=ATipo;
end;

constructor EDivisaoPorZero.Create;
begin inherited Create(toDivisao,'Divisao por zero') end;

constructor EOperandosInvalidos.CreateFmt(ATipo:TTipoOperacao;const AFormato:string;const AArgs:array of const);
begin
  inherited Create(ATipo,Format(AFormato,AArgs));
end;

end.
