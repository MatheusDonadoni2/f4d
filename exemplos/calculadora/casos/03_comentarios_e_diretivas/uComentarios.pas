{*******************************************************
  Unit de teste de comentarios e diretivas de compilacao
  Autor: time de calculo   Data: 2024-01-15
*******************************************************}
unit uComentarios;

{$IFDEF FPC}{$MODE DELPHI}{$ENDIF}
{$IFDEF MSWINDOWS}{$DEFINE USA_WINDOWS}{$ENDIF}

interface

uses
  System.SysUtils, // basico
  System.Classes,  { listas }
{$IFDEF USA_WINDOWS}
  Winapi.Windows,
{$ENDIF}
  System.Math;

type
  (* tipos *)
  TOpcao = (opA, // primeira
            opB, { segunda }
            opC);

  TTeste = class
  private
    FValor: Integer; // valor interno
    {$IFDEF DEBUG}
    FLog: TStringList;
    {$ENDIF}
  public
    procedure Executar; // faz o trabalho
    function Obter: Integer;  {$IFDEF USA_WINDOWS} stdcall; {$ENDIF}
  end;

implementation

procedure TTeste.Executar;
begin
  // comentario sozinho
  FValor:=1;// colado no codigo
  { bloco }  FValor:=FValor+1;  (* outro bloco *)
  {$IFDEF DEBUG}
  FLog.Add('executou');
  {$ELSE}
  FValor:=FValor+2; // release
  {$ENDIF}
  if FValor>3 then // grande
    FValor:=3
  else // pequeno
    FValor:=FValor*2;
  /// <summary>comentario de documentacao</summary>
  FValor := FValor;   //   espacos antes
end;

function TTeste.Obter: Integer;
begin
  Result:=FValor
end; // fim

{$REGION 'Auxiliares'}
function Auxiliar(A:Integer):Integer;
begin
  Result:=A; // {$IFDEF X} nao e diretiva, e comentario
end;
{$ENDREGION}

end.
