"""Assinaturas de método: juntar os parâmetros quando cabem e linha em branco ao redor das que ficam quebradas."""
import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text


def fmt(src: str, **lb) -> str:
    cfg = Config.default()
    cfg.data["delphi"]["line_breaks"].update(lb)
    res = format_text("delphi", src, cfg)
    assert res.ok and not res.warnings, res.warnings
    assert format_text("delphi", res.text, cfg).text == res.text, "não é idempotente"
    return res.text


QUEBRADA = ("unit U;\ninterface\ntype\n  TCalc = class\n    function Somar(A: Integer;\n       B: Integer;\n"
            "          C: Integer): Integer;\n    procedure Curto(A,\n      B: Integer);\n  end;\nimplementation\n"
            "function TCalc.Somar(A: Integer;\n       B: Integer;\n          C: Integer): Integer;\nbegin\nend;\nend.\n")


# ------------------------------------------------------------------ juntar quando cabe

def test_padrao_junta_declaracao_e_implementacao_que_cabem():
    res = fmt(QUEBRADA)
    assert "    function Somar(A: Integer; B: Integer; C: Integer): Integer;\n" in res
    assert "    procedure Curto(A, B: Integer);\n" in res
    assert "function TCalc.Somar(A: Integer; B: Integer; C: Integer): Integer;\n" in res


def test_desligada_mantem_as_quebras_do_usuario():
    res = fmt(QUEBRADA, join_signature_when_fits=False)
    assert "    function Somar(A: Integer;\n      B: Integer;\n      C: Integer): Integer;\n" in res
    assert "    procedure Curto(A,\n      B: Integer);\n" in res


def test_so_junta_se_couber_na_coluna_maxima():
    # 40 colunas: a assinatura junta tem 53 → não cabe, então segue a quebra padrão (e não vira uma linha)
    res = fmt(QUEBRADA, wrap_column=40)
    assert "function Somar(A: Integer; B: Integer; C: Integer): Integer;" not in res
    assert all(len(l) <= 40 or "Somar" not in l for l in res.split("\n"))


def test_sem_coluna_maxima_nao_junta():
    assert "    function Somar(A: Integer;\n" in fmt(QUEBRADA, wrap_column=0)


def test_sem_manter_quebras_junta_tudo_como_antes():
    assert "    function Somar(A: Integer; B: Integer; C: Integer): Integer;\n" in fmt(QUEBRADA, keep_user_breaks=False)


def test_chamada_que_cabe_continua_com_as_quebras_do_usuario():
    src = "begin\n  Resultado := Calcular(A,\n      B, C);\nend.\n"
    assert fmt(src) == "begin\n  Resultado := Calcular(A,\n    B, C);\nend.\n"


@pytest.mark.parametrize("src", [
    "type\n  TC = class\n    procedure Gravar(A: Integer; // primeiro\n      B: string);\n  end;\n",
    "type\n  TC = class\n    procedure Gravar(A: Integer;\n      {$IFDEF X} B: string {$ENDIF});\n  end;\n",
    "type\n  TC = class\n    procedure Gravar(A: Integer;\n      { meio } B: string);\n  end;\n",
])
def test_comentario_ou_diretiva_no_meio_nao_junta(src):
    res = fmt(src)
    assert "Gravar(A: Integer; B" not in res
    assert res.count("\n") >= src.count("\n")


def test_fim_da_assinatura_com_diretivas_entra_na_conta():
    src = "type\n  TC = class\n    procedure Gravar(A: Integer;\n      B: string); override;\n  end;\n"
    assert "    procedure Gravar(A: Integer; B: string); override;\n" in fmt(src)


# ------------------------------------------------------------------ linha em branco ao redor

CLASSE = ("unit U;\ninterface\ntype\n  TCalc = class\n  private\n    procedure Longo(const ANome: string; AValor: Double; AAtivo: Boolean);\n"
          "    procedure Curto;\n  public\n    // soma tudo\n    function Somar(A: Integer; B: Integer; C: Integer; D: Integer; E: Integer): Integer;\n"
          "    procedure Outro;\n    function Ultimo(const ANome: string; AValor: Double; AAtivo: Boolean): string;\n  end;\n"
          "implementation\nfunction TCalc.Somar(A: Integer; B: Integer; C: Integer; D: Integer; E: Integer): Integer;\nvar\n  X: Integer;\n"
          "begin\n  Result := A;\nend;\nend.\n")


def test_padrao_nao_coloca_linhas_em_branco():
    res = fmt(CLASSE, wrap_column=50)
    assert "AAtivo: Boolean);\n    procedure Curto;" in res


def test_linhas_em_branco_antes_e_depois_da_assinatura_quebrada():
    res = fmt(CLASSE, wrap_column=50, blank_lines_around_wrapped_signature=True)
    assert "AValor: Double; AAtivo: Boolean);\n\n    procedure Curto;\n" in res           # depois
    assert "      E: Integer): Integer;\n\n    procedure Outro;\n\n    function Ultimo(" in res
    assert "    procedure Outro;\n\n    function Ultimo" in res                        # antes da quebrada


def test_nao_separa_logo_depois_de_private_nem_antes_do_end_nem_do_corpo():
    res = fmt(CLASSE, wrap_column=50, blank_lines_around_wrapped_signature=True)
    assert "  private\n    procedure Longo(" in res                                     # nada logo após 'private'
    assert "AAtivo: Boolean): string;\n  end;" in res                                   # nada antes do 'end' da classe
    assert "E: Integer): Integer;\nvar\n" in res                                        # nada entre o cabeçalho e o 'var'
    assert "  public\n    // soma tudo\n    function Somar(" in res                      # comentário colado na assinatura


def test_assinatura_que_cabe_em_uma_linha_nao_ganha_linhas_em_branco():
    src = "type\n  TC = class\n    procedure A;\n    procedure B(X: Integer; Y: Integer);\n    procedure C;\n  end;\n"
    assert fmt(src, blank_lines_around_wrapped_signature=True) == src


def test_assinatura_quebrada_pelo_usuario_tambem_e_separada():
    src = ("type\n  TC = class\n    procedure A;\n    procedure B(X: Integer;\n      Y: Integer);\n    procedure C;\n  end;\n")
    res = fmt(src, join_signature_when_fits=False, blank_lines_around_wrapped_signature=True)
    assert "    procedure A;\n\n    procedure B(X: Integer;\n      Y: Integer);\n\n    procedure C;\n" in res


def test_funciona_com_um_argumento_por_linha():
    src = "type\n  TC = class\n    procedure A;\n    procedure B(const ANome: string; AValor: Double; AAtivo: Boolean);\n    procedure C;\n  end;\n"
    res = fmt(src, wrap_column=40, wrap_signature_params_by_type=True, blank_lines_around_wrapped_signature=True)
    assert "    procedure A;\n\n    procedure B(\n" in res and ");\n\n    procedure C;\n" in res
