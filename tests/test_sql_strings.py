"""SQL dentro de strings Delphi: formatação, layouts (+ e ''' ''') e as proteções."""
from pathlib import Path

import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text
from formatador.delphi.lexer import STRING, tokenize
from formatador.delphi.sqlstrings import _encode_lit, decode_literal
from formatador.sql.lexer import signature as sql_signature


def fmt(src: str, layout: str = "keep", on: bool = True, safety: bool = True, **sql):
    cfg = Config.default()
    cfg.data["delphi"]["sql_strings"]["format_sql_strings"] = on
    cfg.data["delphi"]["sql_strings"]["sql_string_layout"] = layout
    cfg.data["sql"]["casing"].update(sql)
    return format_text("delphi", src, cfg, safety=safety), cfg


def out(src: str, layout: str = "keep", **kw) -> str:
    return fmt(src, layout, **kw)[0].text


# ------------------------------------------------------------------ literais

def test_decode_literal():
    assert decode_literal("'a''b'#13#10'c'") == "a'b\nc"
    assert decode_literal("'x'#$41#9") == "xA\t"
    assert decode_literal("'''\n  a\n   b\n  '''") == "a\n b"      # recuo do fecho é retirado
    assert decode_literal("'abc") is None                          # sem fechar
    assert decode_literal("Foo") is None


def test_encode_literal_roundtrip():
    for text in ["a'b", "linha1\nlinha2", "tab\taqui", "", "'", "x'\n'y", "\n\n"]:
        assert decode_literal(_encode_lit(text)) == text


def test_lexer_aceita_literal_multilinha_com_varias_aspas():
    src = "x := '''''\n  a ''' b\n  ''''';\ny := '''\n  c\n  ''';\nz := '''';\n"
    strings = [t.text for t in tokenize(src) if t.kind == STRING]
    assert strings == ["'''''\n  a ''' b\n  '''''", "'''\n  c\n  '''", "''''"]


# ------------------------------------------------------------------ liga/desliga

def test_desligado_por_padrao_nao_mexe():
    src = "begin\n  Q.SQL.Text := 'select a from t where x = 1';\nend.\n"
    cfg = Config.default()
    assert cfg.options("delphi").format_sql_strings is False
    assert format_text("delphi", src, cfg).text == src
    assert out(src, on=False) == src


# ------------------------------------------------------------------ onde reconhece

def test_sql_text_com_cadeia_de_strings():
    res = out("begin\n  Q.SQL.Text := 'select a, b from t ' + 'where x = 1 and nome = ''Joao''';\nend.\n", "concat")
    assert res == (
        "begin\n"
        "  Q.SQL.Text :=\n"
        "    'SELECT ' +\n"
        "    '    a, ' +\n"
        "    '    b ' +\n"
        "    'FROM t ' +\n"
        "    'WHERE x = 1 ' +\n"
        "    '    AND nome = ''Joao''';\n"
        "end.\n")


def test_sequencia_de_sql_add_vira_um_sql_so():
    src = ("begin\n  Q.SQL.Add('select a, b from t');\n  Q.SQL.Add('where x = 1 and y = 2');\n"
           "  Q.SQL.Add('order by a');\nend.\n")
    assert out(src) == (
        "begin\n"
        "  Q.SQL.Add('SELECT');\n"
        "  Q.SQL.Add('    a,');\n"
        "  Q.SQL.Add('    b');\n"
        "  Q.SQL.Add('FROM t');\n"
        "  Q.SQL.Add('WHERE x = 1');\n"
        "  Q.SQL.Add('    AND y = 2');\n"
        "  Q.SQL.Add('ORDER BY a');\n"
        "end.\n")


def test_sql_add_pode_virar_literal_de_varias_linhas():
    src = "begin\n  Q.SQL.Add('select a from t');\n  Q.SQL.Add('where x = 1 and y = 2');\nend.\n"
    assert out(src, "multiline") == (
        "begin\n"
        "  Q.SQL.Add('''\n"
        "    SELECT a\n"
        "    FROM t\n"
        "    WHERE x = 1\n"
        "        AND y = 2\n"
        "    ''');\n"
        "end.\n")


def test_constante_e_variavel_com_nome_de_sql():
    src = ("const\n  SQL_LISTA = 'select codigo, descricao from produtos where ativo = 1';\n  Titulo = 'select a from t where x = 1';\n"
           "begin\n  sQuery := 'update t set a = 1, b = 2 where id = 3';\nend.\n")
    res = out(src, "multiline")
    assert "SQL_LISTA = '''" in res and "FROM produtos" in res
    assert "sQuery := '''" in res and "UPDATE t" in res
    assert "Titulo = 'select a from t where x = 1';" in res        # nome sem sql/query: não mexe


def test_chamadas_de_execucao():
    res = out("begin\n  Q.ExecSQL('delete from t where x = 1 and y = 2');\nend.\n", "concat")
    assert "'DELETE FROM t ' +" in res and "'WHERE x = 1 ' +" in res


# ------------------------------------------------------------------ partes que não são texto

def test_expressoes_de_codigo_ficam_no_lugar():
    src = "begin\n  Q.Open('select a from t where x = ' + IntToStr(X) + ' and n = ' + QuotedStr(S));\nend.\n"
    res = out(src, "multiline")                       # com código no meio não dá para usar '''
    assert "IntToStr(X)" in res and "QuotedStr(S)" in res
    assert "'''" not in res
    assert res.count("IntToStr(X)") == 1 and res.count("QuotedStr(S)") == 1


def test_marcadores_do_format_sao_preservados():
    src = "begin\n  Q.SQL.Text := Format('update t set a = %s, b = %d where id = %d', [A, B, C]);\nend.\n"
    res = out(src, "multiline")
    for spec in ("%s", "%d"):
        assert spec in res
    assert res.count("%d") == 2 and "[A, B, C]" in res


def test_like_com_percentual_e_aspas():
    src = "begin\n  Q.SQL.Text := 'select a from t where n like ''%' + S + '%'' and m like ''%d%''';\nend.\n"
    res = out(src)
    assert "LIKE ''%' + S + '%''" in res and "LIKE ''%d%''" in res


def test_codigos_de_caractere_e_slinebreak():
    src = "begin\n  Q.SQL.Text := 'select a from t where n = ' + #39 + 'x' + #39 + sLineBreak + 'and b = 1';\nend.\n"
    res = out(src, "concat")
    assert "''x''" in res and "AND b = 1" in res


def test_comentario_de_linha_nao_engole_o_resto():
    src = "begin\n  Q.SQL.Text := 'select a -- pega a' + #13#10 + 'from t where x = 1 and y = 2';\nend.\n"
    concat = out(src, "concat")
    assert "-- pega a'#13#10 +" in concat                           # a quebra fica explícita
    assert "-- pega a\n    FROM t" in out(src, "multiline")


# ------------------------------------------------------------------ o que NÃO deve mexer

@pytest.mark.parametrize("src", [
    "begin\n  if Q.SQL.Text = 'select a from t where x = 1' then Foo;\nend.\n",
    "begin\n  B := Q.SQL.Text = 'select a from t where x = 1';\nend.\n",
    "begin\n  ShowMessage('select a from t where x = 1');\nend.\n",
    "begin\n  Memo.Lines.Add('select a from t where x = 1');\nend.\n",
    "begin\n  Msg := 'select a from t where x = 1';\nend.\n",
    "begin\n  Q.SQL.Text := 'Salvar alterações?';\nend.\n",
    "begin\n  if A then Q.SQL.Add('select a from t where x = 1 and y = 2');\nend.\n",
])
def test_nao_mexe_fora_de_contexto_de_sql(src):
    assert out(src) == src


def test_add_depois_de_comentario_ou_condicao_nao_entra_no_grupo():
    src = ("begin\n  Q.SQL.Add('select a from t');\n  // filtro\n  Q.SQL.Add('where x = 1 and y = 2');\nend.\n")
    res = out(src)
    assert "Q.SQL.Add('SELECT a');" in res and "Q.SQL.Add('FROM t');" in res
    assert "Q.SQL.Add('where x = 1 and y = 2');" in res           # separado por comentário: fica como está


def test_codigo_quebrado_nao_gera_erro():
    src = "begin\n  Q.SQL.Text := 'select a from t where x = 1 +\n  Q.SQL.Add('select a from');\n  Q.SQL.Add('select 1 from t where '\nend;\n"
    res, _ = fmt(src)
    assert isinstance(res.text, str)


# ------------------------------------------------------------------ layouts

def test_manter_respeita_o_que_ja_existe():
    src = ("begin\n  Q.SQL.Text := 'select a from t where x = 1' + ' and y = 2';\n"
           "  R.SQL.Text := '''\n    select a from t where x = 1 and y = 2\n    ''';\nend.\n")
    res = out(src, "keep")
    assert "Q.SQL.Text :=\n    'SELECT a ' +" in res
    assert "R.SQL.Text := '''\n    SELECT a\n" in res


def test_literal_usa_mais_aspas_quando_o_sql_tem_aspas_triplas():
    src = "begin\n  Q.SQL.Text := 'select ''''''a'''''' from t where x = 1 and y = 2';\nend.\n"
    res = out(src, "multiline")
    assert "'''''\n" in res                                        # 5 aspas na abertura
    assert decode_literal(res.split(":= ", 1)[1].split(";\nend")[0]) is not None


def test_sql_de_uma_linha_continua_em_uma_linha():
    src = "begin\n  Q.SQL.Text := 'select 1';\nend.\n"
    assert out(src, "multiline") == "begin\n  Q.SQL.Text := 'SELECT 1';\nend.\n"


def test_usa_as_opcoes_de_sql():
    src = "begin\n  Q.SQL.Text := 'select a from t';\nend.\n"
    res = out(src, "concat", keyword_case="lower")
    assert "'select a ' +" in res and "'from t'" in res and "SELECT" not in res


def test_tabs_e_entrada_crlf():
    lf = "begin\n  Q.SQL.Text := 'select a from t where x = 1 and y = 2';\nend.\n"
    cfg = Config.default()
    cfg.data["delphi"]["sql_strings"].update(format_sql_strings=True, sql_string_layout="multiline")
    cfg.data["delphi"]["indentation"]["use_tabs"] = True
    res = format_text("delphi", lf, cfg).text
    assert "\n\t\tSELECT a\n" in res
    assert "\n\t\t''';\nend." in res
    assert format_text("delphi", lf.replace("\n", "\r\n"), cfg).text == res     # CRLF na entrada dá o mesmo resultado


# ------------------------------------------------------------------ garantias

SAMPLES = [
    "begin\n  Q.SQL.Text := 'select a, b from t ' + 'where x = 1 and nome = ''Joao''';\nend.\n",
    "begin\n  Q.SQL.Add('select a from t');\n  Q.SQL.Add('where x = ' + IntToStr(X));\nend.\n",
    "begin\n  Q.SQL.Text := Format('select %s from t where id = %d', [C, I]);\nend.\n",
    "begin\n  Q.SQL.Text := 'select a -- c' + #13#10 + 'from t';\nend.\n",
    "begin\n  Q.SQL.Text := '''\n   select a from t where x = 1\n   ''';\nend.\n",
    "const\n  SQL_X = 'insert into t (a, b) values (1, ''x'')';\nbegin\nend.\n",
    "begin\n  Q.SQL.Text := 'select ação from cadastro where descrição = ''ÓTIMO'' and a = 1';\nend.\n",
]


@pytest.mark.parametrize("layout", ["keep", "concat", "multiline"])
@pytest.mark.parametrize("src", SAMPLES)
def test_idempotente_e_sem_avisos(src, layout):
    res, cfg = fmt(src, layout)
    assert res.ok and not res.warnings, res.warnings
    again = format_text("delphi", res.text, cfg)
    assert again.text == res.text


@pytest.mark.parametrize("layout", ["keep", "concat", "multiline"])
def test_o_sql_nao_muda_so_o_formato(layout):
    """O SQL decodificado do resultado tem os mesmos tokens do original."""
    src = "begin\n  Q.SQL.Text := 'select a, b from t t1 inner join u on u.id = t1.id where x = 1 and (y = 2 or z = 3) order by a';\nend.\n"
    res = out(src, layout)
    body = res.split(":=", 1)[1].rsplit(";", 1)[0].strip()
    toks = tokenize(body)
    text = "".join(decode_literal(t.text) or "" for t in toks if t.kind == STRING)
    original = "select a, b from t t1 inner join u on u.id = t1.id where x = 1 and (y = 2 or z = 3) order by a"
    assert sql_signature(text) == sql_signature(original)


def test_sem_verificacao_de_seguranca_tambem_formata():
    src = "begin\n  Q.SQL.Text := 'select a from t where x = 1 and y = 2';\nend.\n"
    assert "'SELECT a ' +" in out(src, "concat", safety=False)


def test_arvore_de_exemplos_continua_igual_ao_ligar_a_opcao():
    raiz = Path(__file__).resolve().parents[1] / "exemplos" / "calculadora"
    arquivos = [p for p in raiz.rglob("*.pas")]
    assert arquivos
    for p in arquivos:
        src = p.read_text(encoding="utf-8", errors="replace")
        for layout in ("keep", "multiline"):
            res, cfg = fmt(src, layout)
            assert res.ok, (p.name, res.warnings)
            assert not [w for w in res.warnings if "alterado" not in w], (p.name, res.warnings)
            assert format_text("delphi", res.text, cfg).text == res.text, p.name
