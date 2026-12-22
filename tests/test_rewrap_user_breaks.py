"""Listas de parâmetros já quebradas pelo usuário que passam da coluna máxima: quebra padrão no lugar das quebras dele."""
import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text


def fmt(src: str, col: int = 50, **lb):
    cfg = Config.default()
    cfg.data["delphi"]["line_breaks"]["wrap_column"] = col
    cfg.data["delphi"]["line_breaks"].update(lb)
    return format_text("delphi", src, cfg), cfg


def out(src: str, col: int = 50, **lb) -> str:
    return fmt(src, col, **lb)[0].text


TORTA = ("begin\n  Total := Calcular(ValorUm, ValorDois,\n       ValorTres, ValorQuatro,\n"
         "    ValorCinco, ValorSeis);\nend.\n")
CORRIDA = "begin\n  Total := Calcular(ValorUm, ValorDois, ValorTres, ValorQuatro, ValorCinco, ValorSeis);\nend.\n"


def test_quebras_tortas_viram_a_quebra_padrao():
    esperado = out(CORRIDA)
    assert out(TORTA) == esperado                       # igual a quem nunca quebrou nada
    assert esperado == ("begin\n  Total := Calcular(ValorUm, ValorDois, ValorTres,\n"
                        "    ValorQuatro, ValorCinco, ValorSeis);\nend.\n")


def test_quebra_depois_do_parentese_tambem_e_refeita():
    src = "begin\n  Total := Calcular(\n        ValorUm,   ValorDois,\n  ValorTres, ValorQuatro, ValorCinco, ValorSeis);\nend.\n"
    assert out(src) == out(CORRIDA)


def test_lista_que_cabe_na_linha_mantem_as_quebras_do_usuario():
    src = "begin\n  Total := Somar(A,\n        B,\n     C);\nend.\n"
    assert out(src) == "begin\n  Total := Somar(A,\n    B,\n    C);\nend.\n"


def test_desligado_mantem_o_comportamento_antigo():
    res = out(TORTA, rewrap_long_user_breaks=False)
    assert res != out(CORRIDA)
    assert "ValorTres, ValorQuatro,\n" in res           # a quebra do usuário continua onde estava


def test_sem_manter_quebras_nada_a_fazer():
    assert out(TORTA, keep_user_breaks=False) == out(CORRIDA, keep_user_breaks=False)


def test_comentario_na_lista_impede_a_juncao():
    src = "begin\n  Total := Calcular(ValorUm, ValorDois, // primeiro\n       ValorTres, ValorQuatro,\n    ValorCinco, ValorSeis);\nend.\n"
    res = out(src)
    assert "// primeiro\n" in res and res.count("\n") >= 5


def test_diretiva_na_lista_impede_a_juncao():
    src = ("begin\n  Total := Calcular(ValorUm, ValorDois,\n{$IFDEF X}\n       ValorTres,\n{$ENDIF}\n"
           "    ValorCinco, ValorSeis, ValorSete, ValorOito);\nend.\n")
    res = out(src)
    assert "\n{$IFDEF X}\n" in res and "\n{$ENDIF}\n" in res


def test_metodo_anonimo_na_lista_nao_e_mexido():
    src = ("begin\n  Maiores := Pedidos.Filtrar(function(I: TItem): Boolean begin\n    Result := I.Total > 100\n  end,"
           " OutroArgumentoLongo, MaisUmArgumentoLongo, MaisOutro);\nend.\n")
    res = out(src)
    assert "begin\n      Result := I.Total > 100\n    end," in res


def test_chamadas_aninhadas():
    src = "begin\n  Total := Somar(Calcular(ValorUm,\n        ValorDois), Calcular(ValorTres,\n    ValorQuatro, ValorCinco), ValorSeis);\nend.\n"
    res = out(src)
    assert res == out("begin\n  Total := Somar(Calcular(ValorUm, ValorDois), Calcular(ValorTres, ValorQuatro, ValorCinco), ValorSeis);\nend.\n")
    assert "Calcular(ValorUm, ValorDois)" in res


def test_chamada_em_if_e_while():
    src = ("begin\n  if Validar(ValorUm, ValorDois,\n        ValorTres, ValorQuatro, ValorCinco) then\n    Gravar;\nend.\n")
    corrida = "begin\n  if Validar(ValorUm, ValorDois, ValorTres, ValorQuatro, ValorCinco) then\n    Gravar;\nend.\n"
    assert out(src) == out(corrida)


ASSINATURA = ("procedure TForm1.Gravar(const ANome, ASobrenome: string;\n       AIdade: Integer;\n"
              "    var AResultado: Boolean; const AObservacao: string);\nbegin\nend.\n")


def test_assinatura_e_refeita_pelo_padrao():
    corrida = ("procedure TForm1.Gravar(const ANome, ASobrenome: string; AIdade: Integer; var AResultado: Boolean; "
               "const AObservacao: string);\nbegin\nend.\n")
    res = out(ASSINATURA)
    assert res == out(corrida)
    assert max(len(ln) for ln in res.split("\n")) <= 50       # quebra também depois de ';', não só de ','


@pytest.mark.parametrize("opts", [
    {"wrap_call_args_one_per_line": True},
    {"wrap_signature_params_by_type": True},
    {"wrap_call_args_one_per_line": True, "wrap_signature_params_by_type": True},
])
def test_modos_de_um_por_linha_nao_dependem_das_quebras_do_usuario(opts):
    assert out(TORTA, **opts) == out(CORRIDA, **opts)
    assert out(ASSINATURA, **opts) == out(
        ASSINATURA.replace("\n       ", " ").replace("\n    ", " "), **opts)


@pytest.mark.parametrize("src", [TORTA, ASSINATURA, CORRIDA,
                                 "begin\n  Total := Somar(Calcular(ValorUm,\n        ValorDois), ValorTres,\n    ValorQuatro, ValorCinco);\nend.\n"])
@pytest.mark.parametrize("opts", [{}, {"wrap_call_args_one_per_line": True}, {"rewrap_long_user_breaks": False}])
def test_idempotente_e_sem_avisos(src, opts):
    res, cfg = fmt(src, **opts)
    assert res.ok and not res.warnings, res.warnings
    assert format_text("delphi", res.text, cfg).text == res.text


def test_com_tabs():
    cfg = Config.default()
    cfg.data["delphi"]["line_breaks"]["wrap_column"] = 50
    cfg.data["delphi"]["indentation"]["use_tabs"] = True
    a = format_text("delphi", TORTA, cfg).text
    b = format_text("delphi", CORRIDA, cfg).text
    assert a == b and "\t" in a


def test_literal_de_varias_linhas_na_lista_impede_a_juncao():
    """O ''' escrito na linha de baixo do '(' fica onde está, mesmo com o texto do literal passando da coluna."""
    src = ("procedure T.A;\nbegin\n    Q.SQL.Add(\n        '''\n            SELECT a\n            FROM t\n"
           "            WHERE x = 1\n                AND y = 2\n        ''');\nend;\n")
    for opts in ({}, {"rewrap_long_user_breaks": False}):
        cfg = Config.default()
        cfg.data["delphi"]["indentation"]["indent_size"] = 4
        cfg.data["delphi"]["line_breaks"].update(opts)
        res = format_text("delphi", src, cfg)
        assert res.ok and not res.warnings
        assert "    Q.SQL.Add(\n        '''\n" in res.text
        assert format_text("delphi", res.text, cfg).text == res.text
