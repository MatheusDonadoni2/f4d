"""Exemplos "antes e depois" de cada opção.

Cada opção tem um trecho de código de entrada. O "depois" é gerado pelo próprio formatador, uma vez para cada
valor possível da opção (as demais ficam no padrão). Assim o exemplo nunca fica diferente do comportamento real.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache
from typing import Any

from . import schema
from .config import Config
from .engine import format_text


@dataclass(frozen=True)
class Example:
    source: str
    values: tuple | None = None   # valores a mostrar (padrão: todos os de enum, True/False em bool)
    note: str | None = None       # observação exibida abaixo
    show_eol: bool = False        # mostra o fim de cada linha (↵) e se há quebra no final do arquivo
    static: dict | None = None    # texto fixo por valor (quando o efeito não aparece no texto formatado)
    base: dict | None = None      # opções fixas do exemplo, {grupo: {chave: valor}} (ex.: coluna de quebra menor)


@dataclass
class Variant:
    value: Any
    label: str
    text: str


@dataclass
class Rendered:
    source: str
    variants: list[Variant]
    note: str | None = None


_BODY = "begin\n{}\nend."

DELPHI: dict[tuple[str, str], Example] = {
    ("indentation", "indent_size"): Example("begin\nif A then\nFoo(B);\nend.", (2, 4, 8)),
    ("indentation", "use_tabs"): Example("begin\nif A then\nFoo(B);\nend.",
                                         note="→ representa um caractere TAB."),
    ("indentation", "continuation_indent"): Example("begin\nResultado := PrimeiroValor +\nSegundoValor;\nend.",
                                                    (0, 1, 2)),
    ("indentation", "indent_case_labels"): Example("begin\ncase X of\n1: Foo;\n2: Bar;\nend;\nend."),
    ("indentation", "case_begin_aligned"): Example(
        "begin\ncase X of\n1: begin A; B; end;\nelse begin C; end;\nend;\nend."),
    ("indentation", "indent_visibility"): Example("type\nTFoo = class\nprivate\nFx: Integer;\npublic\nprocedure P;\nend;"),
    ("indentation", "indent_nested_routines"): Example(
        "procedure Externa;\nprocedure Interna;\nbegin\nFoo;\nend;\nbegin\nInterna;\nend;"),
    ("spaces", "space_around_operators"): Example("begin\nX := A+B*C-D;\nend."),
    ("spaces", "space_around_assign"): Example("begin\nX:=1;\nY:=X;\nend."),
    ("spaces", "space_after_comma"): Example("begin\nFoo(A,B,C);\nend."),
    ("spaces", "space_before_colon"): Example("var\nNome:string;\nIdade:Integer;"),
    ("spaces", "space_after_colon"): Example("var\nNome:string;\nIdade:Integer;"),
    ("spaces", "space_before_paren_after_keywords"): Example("begin\nif(A>B)and(C)then\nwhile(X>0)do Dec(X);\nend."),
    ("spaces", "space_before_trailing_comment"): Example("begin\nFoo; // chama Foo\nend.", (0, 1, 3)),
    ("line_breaks", "keep_user_breaks"): Example("begin\nFoo(A,\nB);\nX := 1;\nend."),
    ("line_breaks", "begin_style"): Example(
        "if A then begin\nFoo;\nend;\nif B then\nbegin\nBar;\nend;"),
    ("line_breaks", "break_between_statements"): Example("begin Foo; Bar; Baz; end."),
    ("line_breaks", "break_after_section_keyword"): Example("var X: Integer;\nbegin\nX := 1;\nend."),
    ("line_breaks", "uses_one_per_line"): Example("uses SysUtils, Classes, Forms;"),
    ("line_breaks", "max_blank_lines"): Example("begin\nFoo;\n\n\n\nBar;\nend.", (0, 1, 2)),
    ("line_breaks", "blank_line_before_routine"): Example(
        "procedure A;\nbegin\nFoo;\nend;\nprocedure B;\nbegin\nBar;\nend;"),
    ("line_breaks", "wrap_column"): Example(
        "begin\nFoo(Alpha, Beta, Gamma, Delta, Epsilon);\nend.", (0, 30),
        note="Só quebra em vírgulas. 0 desliga a quebra automática."),
    ("line_breaks", "wrap_call_args_one_per_line"): Example(
        "begin\nCriar(Cliente, Produto, Quantidade, Desconto);\nend.",
        base={"line_breaks": {"wrap_column": 40}},
        note="Exemplo com a coluna de quebra em 40. Sem a opção, a quebra acontece após as vírgulas."),
    ("line_breaks", "wrap_signature_params_by_type"): Example(
        "function F(A, B: string; C: Integer; D: Boolean);",
        base={"line_breaks": {"wrap_column": 40}},
        note="Exemplo com a coluna de quebra em 40. Parâmetros do mesmo tipo (A, B: string) ficam juntos."),
    ("blocks", "always_begin_end"): Example(
        "begin\nif A then Foo;\nfor I := 0 to 9 do Bar(I);\nif B then X else Y;\nend.",
        note="'else if' continua encadeado, e corpos que já têm begin não mudam."),
    ("blocks", "blank_line_before_blocks"): Example(
        "begin\nFoo;\nfor I := 0 to 9 do\nbegin\nBar(I);\nend;\nBaz;\nend.",
        note="Vale para for, while, with, if, try, case e repeat de várias linhas."),
    ("blocks", "blank_line_after_blocks"): Example("begin\nFoo;\nfor I := 0 to 9 do\nbegin\nBar(I);\nend;\nBaz;\nend."),
    ("blocks", "anonymous_method_layout"): Example(
        "begin\nX := L.Run(procedure(S: string) begin W(S) end);\nend."),
    ("blocks", "begin_end_case_branches"): Example("begin\ncase X of\n1: Foo;\n2: Bar;\nend;\nend."),
    ("capitalization", "keyword_case"): Example("Begin\nIF a Then Foo;\nEND."),
    ("capitalization", "directive_case"): Example("type\nTFoo = class\nprocedure P; Override;\nfunction F: Integer; VIRTUAL;\nend;"),
    ("capitalization", "type_case"): Example("var\nA: integer;\nB: STRING;\nC: boolean;"),
    ("capitalization", "constant_case"): Example("begin\nX := TRUE;\nY := False;\nZ := NIL;\nend."),
    ("alignment", "align_declarations"): Example("var\nA: Integer;\nNomeLongo: string;\nB: Boolean;"),
    ("alignment", "align_assignments"): Example("begin\nA := 1;\nNomeLongo := 2;\nB := 3;\nend."),
    ("alignment", "align_trailing_comments"): Example("begin\nA := 1; // um\nNomeLongo := 22; // dois\nend."),
    ("comments", "directives_at_column_zero"): Example("begin\nFoo;\n{$IFDEF DEBUG}\nLog;\n{$ENDIF}\nend."),
    ("line_breaks", "rewrap_long_user_breaks"): Example(
        "begin\nTotal := Calcular(ValorUm, ValorDois,\n       ValorTres, ValorQuatro,\n  ValorCinco, ValorSeis);\nend.",
        base={"line_breaks": {"wrap_column": 44}},
        note="Coluna máxima 44. Desligado: as quebras que você fez ficam, e a automática se soma a elas."),
    ("line_breaks", "join_signature_when_fits"): Example(
        "type\nTC = class\nprocedure Ver(A: Integer;\n      B: string;\n   C: Byte);\nend;",
        note="Os parâmetros cabem na coluna máxima: ligado, a assinatura vira uma linha só."),
    ("line_breaks", "blank_lines_around_wrapped_signature"): Example(
        "type\nTC = class\nprocedure Curto;\nprocedure Gravar(const ANome: string; AValor: Double);\nprocedure Outro;\nend;",
        base={"line_breaks": {"wrap_column": 40}},
        note="Coluna máxima 40. Só a assinatura que ocupa mais de uma linha é separada."),
    ("sql_strings", "format_sql_strings"): Example(
        "begin\nQ.SQL.Text := 'select a from t where x = 1';\nShowMessage('Select an item from the list');\nend.",
        note="Só o SQL é formatado; mensagens e outros textos ficam como estão."),
    ("sql_strings", "sql_string_layout"): Example(
        "begin\nQ.SQL.Text := 'select a, b from t where x = 1' + ' and y = 2';\n"
        "R.SQL.Text := '''\n  select a from t where x = 1 and y = 2\n  ''';\nend.",
        base={"sql_strings": {"format_sql_strings": True}},
        note="No 'Como o código já estava', o primeiro trecho segue com + e o segundo segue com '''."),
    ("file", "line_ending"): Example(
        "begin\nFoo;\nend.", static={
            "auto": "Mantém o fim de linha que o arquivo já usa\n(CRLF no Windows, se o arquivo for novo).",
            "crlf": "Todas as linhas terminam com CRLF\n(\\r\\n, padrão do Windows).",
            "lf": "Todas as linhas terminam com LF\n(\\n, padrão Unix/Git)."}),
    ("file", "final_newline"): Example("begin\nFoo;\nend.", show_eol=True, note="↵ = quebra de linha; [fim] = fim do arquivo."),
}

SQL: dict[tuple[str, str], Example] = {
    ("general", "dialect"): Example(
        "select a from t", static={},
        note="Reservado para regras específicas de cada banco. Por enquanto não altera o resultado: [ ], ` `, GO "
             "e variáveis @ já são reconhecidos em qualquer dialeto."),
    ("comments", "remove_comments"): Example("select a -- primeira\nfrom t /* tabela */"),
    ("casing", "keyword_case"): Example("Select a From t Where b = 1"),
    ("casing", "function_case"): Example("select count(*), Sum(x), coalesce(a, b) from t"),
    ("casing", "datatype_case"): Example("create table t (id Int, nome varchar(10))"),
    ("casing", "literal_case"): Example("select 1 from t where a is Null and b = true"),
    ("casing", "identifier_case"): Example("select Nome, Cidade from Clientes"),
    ("indentation", "indent_size"): Example("select a, b from t where x = 1 and y = 2", (2, 4, 8)),
    ("indentation", "use_tabs"): Example("select a, b from t where x = 1 and y = 2",
                                         note="→ representa um caractere TAB."),
    ("lists", "comma_position"): Example("select a, b, c from t"),
    ("lists", "select_list_layout"): Example("select a, b, c from t"),
    ("lists", "select_first_item_on_new_line"): Example("select a, b from t"),
    ("lists", "list_clauses_one_per_line"): Example("select a from t group by a, b order by a, b"),
    ("lists", "insert_columns_one_per_line"): Example("insert into t (a, b, c) values (1, 2, 3)"),
    ("clauses", "indent_joins"): Example("select a from t inner join u on t.id = u.id"),
    ("clauses", "on_new_line"): Example("select a from t inner join u on t.id = u.id"),
    ("clauses", "logical_operator_position"): Example("select a from t where x = 1 and y = 2 or z = 3"),
    ("clauses", "indent_conditions"): Example("select a from t where x = 1 and y = 2"),
    ("clauses", "first_condition_on_new_line"): Example("select a from t where x = 1 and y = 2"),
    ("clauses", "semicolon_on_new_line"): Example("select a from t where x = 1;"),
    ("clauses", "blank_lines_between_statements"): Example(
        "select a from t; select b from u;", (0, 1, 2),
        note="Comandos curtos de uma linha em sequência ficam juntos; a opção vale quando algum ocupa várias linhas."),
    ("clauses", "dense_operators"): Example("select a from t where x = 1 and y >= 2"),
    ("parentheses", "expression_width"): Example(
        "select coalesce(aaaa, bbbb, cccc, dddd) from t", (20, 60),
        note="Expressões em parênteses mais largas que isso são quebradas em várias linhas."),
    ("parentheses", "closing_paren_new_line"): Example("select a from t where id in (select id from u)"),
    ("parentheses", "space_inside_parentheses"): Example("select a from t where id in (1, 2, 3)"),
    ("parentheses", "space_before_function_paren"): Example("select count(*), upper(nome) from t"),
    ("case_expr", "case_layout"): Example(
        "select case when a = 1 then 'um' else 'outro' end from t",
        note="Automático: em uma linha se couber na largura de expressão; senão, expande."),
    ("ddl", "create_table_one_column_per_line"): Example("create table t (id int, nome varchar(10))"),
    ("ddl", "align_column_definitions"): Example("create table t (id int, nome varchar(10))"),
    ("file", "line_ending"): DELPHI[("file", "line_ending")],
    ("file", "final_newline"): Example("select a from t", show_eol=True, note="↵ = quebra de linha; [fim] = fim do arquivo."),
}

EXAMPLES = {"delphi": DELPHI, "sql": SQL}


def has_example(lang: str, group: str, key: str) -> bool:
    return (group, key) in EXAMPLES[lang]


def _values(opt: schema.Option, ex: Example) -> list:
    if ex.values is not None:
        return list(ex.values)
    if opt.type == "bool":
        return [True, False]
    if opt.type == "enum":
        return [v for v, _ in opt.choices]
    return []


def value_label(opt: schema.Option, value: Any) -> str:
    if opt.type == "bool":
        return "Ligado" if value else "Desligado"
    if opt.type == "enum":
        return dict(opt.choices).get(value, str(value))
    return str(value)


def visible(text: str, show_eol: bool) -> str:
    """Torna visíveis TABs e (opcionalmente) fins de linha e o fim do arquivo."""
    text = text.replace("\t", "→   ")
    if show_eol:
        had_final = text.endswith("\n")
        lines = text.split("\n")
        if had_final:
            lines = lines[:-1]
            text = "\n".join(l + "↵" for l in lines) + "\n[fim]"
        else:
            text = "\n".join(l + "↵" for l in lines[:-1] + [""]).rsplit("↵", 1)[0]
            text = "\n".join([l + "↵" for l in lines[:-1]] + [lines[-1] + "[fim]"])
    return text.rstrip("\n")


@lru_cache(maxsize=None)
def render(lang: str, group: str, key: str) -> Rendered | None:
    ex = EXAMPLES[lang].get((group, key))
    if ex is None:
        return None
    opt = schema.option_index(lang)[(group, key)]
    variants: list[Variant] = []
    if ex.static is not None:
        for value, text in ex.static.items():
            variants.append(Variant(value, value_label(opt, value), text))
        return Rendered(ex.source, variants if ex.static else [], ex.note)
    for value in _values(opt, ex):
        cfg = Config.default()
        for bg, bopts in (ex.base or {}).items():
            cfg.data[lang][bg].update(bopts)
        cfg.data[lang][group][key] = value
        res = format_text(lang, ex.source, cfg)
        text = res.text if res.ok else ex.source
        variants.append(Variant(value, value_label(opt, value), visible(text, ex.show_eol)))
    return Rendered(ex.source.replace("\t", "→   "), variants, ex.note)
