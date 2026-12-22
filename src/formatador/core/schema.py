"""Definição única de todas as opções de formatação.

A interface gráfica, a validação de importação/exportação de JSON, a CLI e o
JSON Schema são todos gerados a partir das listas abaixo. Para criar uma nova
opção basta acrescentar um ``Option`` na linguagem desejada.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

LANGUAGES = ("delphi", "sql")


@dataclass(frozen=True)
class Option:
    key: str
    group: str
    type: str  # "bool" | "int" | "enum"
    default: Any
    label: str
    description: str = ""
    choices: tuple[tuple[str, str], ...] = ()  # (valor, rótulo)
    min: int | None = None
    max: int | None = None

    def choice_values(self) -> tuple[str, ...]:
        return tuple(v for v, _ in self.choices)


def _b(key, group, default, label, desc=""):
    return Option(key, group, "bool", default, label, desc)


def _i(key, group, default, label, desc="", lo=0, hi=1000):
    return Option(key, group, "int", default, label, desc, (), lo, hi)


def _e(key, group, default, label, choices, desc=""):
    return Option(key, group, "enum", default, label, desc, tuple(choices))


CASE4 = (
    ("lower", "minúsculas"),
    ("upper", "MAIÚSCULAS"),
    ("capitalize", "Primeira Maiúscula"),
    ("preserve", "Manter como está"),
)
CASE3_SQL = (
    ("upper", "MAIÚSCULAS"),
    ("lower", "minúsculas"),
    ("capitalize", "Primeira Maiúscula"),
    ("preserve", "Manter como está"),
)
CASE_CANON = (
    ("canonical", "Forma padrão (Integer, String, True…)"),
    ("lower", "minúsculas"),
    ("upper", "MAIÚSCULAS"),
    ("preserve", "Manter como está"),
)
EOL = (
    ("auto", "Manter o do arquivo"),
    ("crlf", "Windows (CRLF)"),
    ("lf", "Unix (LF)"),
)

GROUP_LABELS = {
    "indentation": "Indentação",
    "spaces": "Espaços",
    "line_breaks": "Quebras de linha",
    "blocks": "Blocos begin/end",
    "capitalization": "Capitalização",
    "alignment": "Alinhamento",
    "comments": "Comentários e diretivas",
    "file": "Arquivo",
    "general": "Geral",
    "casing": "Capitalização",
    "lists": "Listas e vírgulas",
    "clauses": "Cláusulas, JOIN e condições",
    "parentheses": "Parênteses e subconsultas",
    "case_expr": "Expressão CASE",
    "ddl": "CREATE TABLE / DDL",
    "sql_strings": "SQL dentro de strings",
}

DELPHI_OPTIONS: list[Option] = [
    # --- Indentação
    _i("indent_size", "indentation", 2, "Tamanho da indentação", "Espaços por nível.", 1, 16),
    _b("use_tabs", "indentation", False, "Usar TAB", "Indentar com TAB em vez de espaços."),
    _i("continuation_indent", "indentation", 1, "Indentação de continuação (níveis)",
       "Níveis extras nas linhas que continuam uma instrução.", 0, 4),
    _b("indent_case_labels", "indentation", True, "Indentar rótulos do case",
       "Rótulos do case ficam um nível dentro de 'case'."),
    _b("case_begin_aligned", "indentation", True, "begin do ramo do case alinhado ao rótulo",
       "Ligado: '1:' e o 'begin' ficam no mesmo nível (também no 'else'), e o corpo um nível dentro. "
       "Desligado: o 'begin' fica um nível dentro do rótulo. Vale quando o 'begin' vai para linha própria."),
    _b("indent_visibility", "indentation", False, "Indentar private/public/…",
       "Seções de visibilidade ficam um nível dentro da classe."),
    _b("indent_nested_routines", "indentation", True, "Indentar rotinas aninhadas"),
    # --- Espaços
    _b("space_around_operators", "spaces", True, "Espaço em volta de operadores", "+ - * / = <> < > and or…"),
    _b("space_around_assign", "spaces", True, "Espaço em volta de :="),
    _b("space_after_comma", "spaces", True, "Espaço depois da vírgula"),
    _b("space_before_colon", "spaces", False, "Espaço antes de ':'"),
    _b("space_after_colon", "spaces", True, "Espaço depois de ':'"),
    _b("space_before_paren_after_keywords", "spaces", True, "Espaço entre palavra reservada e '('",
       "Ex.: 'if (x)', 'while (y)', 'not (z)'."),
    _i("space_before_trailing_comment", "spaces", 1, "Espaços antes de comentário no fim da linha", "", 0, 16),
    # --- Quebras de linha
    _b("keep_user_breaks", "line_breaks", True, "Manter quebras de linha existentes",
       "Respeita as quebras que o autor colocou dentro de uma instrução."),
    _e("begin_style", "line_breaks", "always", "Posição do 'begin' após then/do/else",
       (("always", "Sempre em nova linha"), ("never", "Sempre na mesma linha"),
        ("preserve", "Manter como está")),
       "Em nova linha: 'if x then' / 'begin'. Na mesma linha: 'if x then begin'."),
    _b("break_between_statements", "line_breaks", True, "Uma instrução por linha"),
    _b("break_after_section_keyword", "line_breaks", True, "Quebra após var/const/type/uses"),
    _b("uses_one_per_line", "line_breaks", False, "Uma unit por linha no 'uses'"),
    _i("max_blank_lines", "line_breaks", 1, "Máximo de linhas em branco seguidas", "", 0, 10),
    _b("blank_line_before_routine", "line_breaks", True, "Linha em branco antes de cada procedure/function"),
    _i("wrap_column", "line_breaks", 120, "Coluna de quebra automática (0 = desligada)",
       "Linhas maiores são quebradas após vírgulas.", 0, 400),
    _b("rewrap_long_user_breaks", "line_breaks", True, "Refazer as quebras do usuário em listas que passam da coluna máxima",
       "Se os parâmetros de uma chamada ou assinatura já estavam quebrados em várias linhas, mas juntos passam da "
       "coluna de quebra, as quebras do usuário são ignoradas e o texto é reposicionado pela quebra padrão. Se a lista "
       "cabe na linha, as quebras do usuário ficam como estão (nas assinaturas, veja a opção seguinte). Só vale com "
       "'Manter quebras de linha existentes' ligada."),
    _b("join_signature_when_fits", "line_breaks", True, "Juntar os parâmetros da assinatura em uma linha quando cabem",
       "Se os parâmetros de uma declaração ou implementação de método estão em várias linhas mas, juntos, cabem na "
       "coluna de quebra, a assinatura vira uma linha só. Se não couberem, vale a opção anterior. Só vale com "
       "'Manter quebras de linha existentes' ligada e com a coluna de quebra diferente de 0. Assinaturas com "
       "comentário ou diretiva no meio não mudam."),
    _b("blank_lines_around_wrapped_signature", "line_breaks", False,
       "Linha em branco antes e depois de assinatura quebrada em várias linhas",
       "Separa do código vizinho a declaração (ou o cabeçalho da implementação) de um método cujos parâmetros ficam "
       "em mais de uma linha. Não coloca linha em branco logo depois de 'private', 'public' etc., nem antes do 'end' "
       "da classe, nem entre o cabeçalho e o 'begin' ou 'var' do corpo."),
    _b("wrap_call_args_one_per_line", "line_breaks", False, "Um argumento por linha ao passar da coluna máxima",
       "Se uma chamada passar da coluna de quebra, quebra depois do '(' e coloca cada argumento em uma linha, "
       "com o ')' em linha própria. Chamadas que cabem na linha não mudam. Um '(' que já tem quebra depois dele "
       "continua com um argumento por linha."),
    _b("wrap_signature_params_by_type", "line_breaks", False, "Parâmetros da assinatura por tipo ao passar da coluna máxima",
       "Se a assinatura de um método passar da coluna de quebra, quebra depois do '(' e coloca cada grupo de "
       "parâmetros do mesmo tipo (o que termina em ';') em uma linha, com o ')' em linha própria. O formatador "
       "não junta nem separa parâmetros: usa os grupos como estão no código."),
    # --- Blocos
    _b("always_begin_end", "blocks", False, "Sempre usar begin/end",
       "Envolve em begin…end o corpo de uma única instrução de if/then, else, for, while, with e on…do. "
       "'else if' continua encadeado e não é alterado."),
    _b("blank_line_before_blocks", "blocks", False, "Linha em branco antes de blocos",
       "Separa do código anterior os blocos de várias linhas: for, while, with, if, try, case e repeat. "
       "Não coloca linha em branco logo depois de um begin/then/do, nem separa 'else' do seu 'if'."),
    _b("blank_line_after_blocks", "blocks", False, "Linha em branco depois de blocos",
       "Separa do código seguinte os blocos de várias linhas (veja a opção anterior). Não afeta o último "
       "bloco antes de um 'end'."),
    _e("anonymous_method_layout", "blocks", "expanded", "Métodos anônimos",
       (("expanded", "Expandido (begin e end em linhas próprias)"), ("compact", "Compacto (begin na linha do cabeçalho)")),
       "Expandido: como argumento, o método começa em nova linha depois do '(' e o ')' fecha em linha própria; "
       "'begin' e 'end' ficam alinhados com o cabeçalho."),
    _b("begin_end_case_branches", "blocks", False, "Também nos ramos do case",
       "Envolve em begin…end também o corpo de cada ramo do case. Funciona de forma independente da opção acima."),
    # --- Capitalização
    _e("keyword_case", "capitalization", "lower", "Palavras reservadas", CASE4),
    _e("directive_case", "capitalization", "lower", "Diretivas (override, virtual, …)", CASE4),
    _e("type_case", "capitalization", "canonical", "Tipos padrão (Integer, String, …)", CASE_CANON),
    _e("constant_case", "capitalization", "canonical", "Constantes (True, False, nil)", CASE_CANON),
    # --- Alinhamento
    _b("align_declarations", "alignment", False, "Alinhar tipos em declarações", "Alinha os ':' de var/campos."),
    _b("align_assignments", "alignment", False, "Alinhar atribuições seguidas", "Alinha os ':=' de linhas consecutivas."),
    _b("align_trailing_comments", "alignment", False, "Alinhar comentários no fim da linha"),
    # --- Comentários e diretivas
    _b("directives_at_column_zero", "comments", True, "Diretivas de compilação na coluna 0",
       "{$IFDEF}, {$ENDIF}… sozinhas na linha ficam coladas à esquerda."),
    # --- SQL dentro de strings
    _b("format_sql_strings", "sql_strings", False, "Formatar o SQL dentro das strings",
       "Formata, com as opções de SQL, o texto SQL que está em strings: Query.SQL.Text := '...', sequências de "
       "Query.SQL.Add('...'), ExecSQL, Format('...') e constantes com sql/query no nome. Partes que não são texto "
       "(IntToStr(X), QuotedStr(S)) e marcadores do Format (%s, %d) ficam onde estão. Só mexe em texto que começa "
       "com um comando SQL (select, insert, update…); se não puder garantir que o SQL continua igual, deixa como estava."),
    _e("sql_string_layout", "sql_strings", "keep", "Como escrever o SQL formatado",
       (("keep", "Como o código já estava"), ("concat", "Uma linha por pedaço, com +  ('...' +)"),
        ("multiline", "Literal de várias linhas  ('''...''', Delphi 12+)")),
       "Concatenação: cada linha do SQL vira um pedaço entre aspas, unidos com +. Várias linhas: um literal ''' ... ''' "
       "(só no Delphi 12 e mais novos), escrito por inteiro nas linhas de baixo: o ''' um nível dentro da instrução, "
       "o SQL mais um nível e o ''' de fechamento alinhado ao de abertura. "
       "'Como o código já estava' mantém ''' onde o código já usa e usa + nos demais. "
       "Trechos com partes de código (IntToStr(X)) sempre usam +, porque o literal ''' não aceita código dentro."),
    # --- Arquivo
    _e("line_ending", "file", "auto", "Fim de linha", EOL),
    _b("final_newline", "file", True, "Terminar o arquivo com uma quebra de linha"),
]

SQL_OPTIONS: list[Option] = [
    # --- Geral
    _e("dialect", "general", "generic", "Dialeto",
       (("generic", "Genérico (ANSI)"), ("tsql", "SQL Server (T-SQL)"), ("postgresql", "PostgreSQL"),
        ("mysql", "MySQL / MariaDB"), ("oracle", "Oracle (PL/SQL)"), ("sqlite", "SQLite"),
        ("firebird", "Firebird")),
       "Reservado para regras específicas de cada banco. Por enquanto não altera o resultado: [ ], ` `, GO e variáveis @ já são reconhecidos em qualquer dialeto."),
    _b("remove_comments", "comments", False, "Remover comentários"),
    # --- Capitalização
    _e("keyword_case", "casing", "upper", "Palavras reservadas", CASE3_SQL),
    _e("function_case", "casing", "upper", "Funções (COUNT, SUM, …)", CASE3_SQL),
    _e("datatype_case", "casing", "upper", "Tipos de dados (INT, VARCHAR, …)", CASE3_SQL),
    _e("literal_case", "casing", "upper", "NULL / TRUE / FALSE", CASE3_SQL),
    _e("identifier_case", "casing", "preserve", "Identificadores (tabelas, colunas)", CASE3_SQL),
    # --- Indentação
    _i("indent_size", "indentation", 4, "Tamanho da indentação", "", 1, 16),
    _b("use_tabs", "indentation", False, "Usar TAB"),
    # --- Listas
    _e("comma_position", "lists", "trailing", "Posição da vírgula",
       (("trailing", "No fim da linha  (a,\\n b)"), ("leading", "No início da linha  (a\\n, b)"))),
    _e("select_list_layout", "lists", "one_per_line", "Lista do SELECT",
       (("one_per_line", "Um item por linha"), ("compact", "Tudo em uma linha quando couber"))),
    _b("select_first_item_on_new_line", "lists", True, "Primeiro item do SELECT em nova linha"),
    _b("list_clauses_one_per_line", "lists", True, "GROUP BY / ORDER BY / SET: um item por linha"),
    _b("insert_columns_one_per_line", "lists", False, "INSERT: colunas e VALUES um por linha"),
    # --- Cláusulas
    _b("indent_joins", "clauses", True, "Indentar JOIN abaixo do FROM"),
    _b("on_new_line", "clauses", True, "ON em nova linha"),
    _e("logical_operator_position", "clauses", "before", "AND / OR no início ou fim da linha",
       (("before", "No início da linha"), ("after", "No fim da linha"))),
    _b("indent_conditions", "clauses", True, "Indentar condições AND/OR"),
    _b("first_condition_on_new_line", "clauses", False, "Primeira condição do WHERE em nova linha"),
    _b("semicolon_on_new_line", "clauses", False, "';' em linha própria"),
    _i("blank_lines_between_statements", "clauses", 1, "Linhas em branco entre comandos", "", 0, 5),
    _b("dense_operators", "clauses", False, "Operadores sem espaços (a=b)"),
    # --- Parênteses
    _i("expression_width", "parentheses", 60, "Largura máxima de expressão em uma linha",
       "Parênteses/listas menores que isso ficam na mesma linha.", 10, 300),
    _b("closing_paren_new_line", "parentheses", True, "')' de subconsulta em linha própria"),
    _b("space_inside_parentheses", "parentheses", False, "Espaço dentro dos parênteses"),
    _b("space_before_function_paren", "parentheses", False, "Espaço antes do '(' de funções"),
    # --- CASE
    _e("case_layout", "case_expr", "auto", "Layout do CASE",
       (("auto", "Automático (cabendo, em uma linha)"), ("expanded", "Sempre expandido"),
        ("inline", "Sempre em uma linha"))),
    # --- DDL
    _b("create_table_one_column_per_line", "ddl", True, "CREATE TABLE: uma coluna por linha"),
    _b("align_column_definitions", "ddl", True, "Alinhar nome e tipo das colunas"),
    # --- Arquivo
    _e("line_ending", "file", "auto", "Fim de linha", EOL),
    _b("final_newline", "file", True, "Terminar o arquivo com uma quebra de linha"),
]

SCHEMAS: dict[str, list[Option]] = {"delphi": DELPHI_OPTIONS, "sql": SQL_OPTIONS}


def groups(lang: str) -> list[tuple[str, list[Option]]]:
    """Grupos na ordem de definição: [(group_key, [options])]."""
    out: dict[str, list[Option]] = {}
    for opt in SCHEMAS[lang]:
        out.setdefault(opt.group, []).append(opt)
    return list(out.items())


def defaults(lang: str) -> dict[str, dict[str, Any]]:
    result: dict[str, dict[str, Any]] = {}
    for opt in SCHEMAS[lang]:
        result.setdefault(opt.group, {})[opt.key] = opt.default
    return result


def option_index(lang: str) -> dict[tuple[str, str], Option]:
    return {(o.group, o.key): o for o in SCHEMAS[lang]}


def coerce(opt: Option, value: Any) -> tuple[Any, str | None]:
    """Valida ``value`` para ``opt``. Retorna (valor_válido, erro|None)."""
    if opt.type == "bool":
        if isinstance(value, bool):
            return value, None
        if isinstance(value, str) and value.lower() in ("true", "false", "1", "0", "yes", "no", "sim", "nao", "não"):
            return value.lower() in ("true", "1", "yes", "sim"), None
        if isinstance(value, int) and value in (0, 1):
            return bool(value), None
        return opt.default, f"valor booleano esperado, recebido {value!r}"
    if opt.type == "int":
        if isinstance(value, bool) or not isinstance(value, (int, str)):
            return opt.default, f"número inteiro esperado, recebido {value!r}"
        try:
            n = int(value)
        except ValueError:
            return opt.default, f"número inteiro esperado, recebido {value!r}"
        if opt.min is not None and n < opt.min:
            return opt.min, f"valor {n} abaixo do mínimo {opt.min}; ajustado"
        if opt.max is not None and n > opt.max:
            return opt.max, f"valor {n} acima do máximo {opt.max}; ajustado"
        return n, None
    if opt.type == "enum":
        if isinstance(value, str) and value in opt.choice_values():
            return value, None
        return opt.default, f"valor {value!r} inválido; permitidos: {', '.join(opt.choice_values())}"
    return value, None


def json_schema() -> dict:
    """JSON Schema do arquivo de configuração (para autocompletar no editor)."""
    def prop(o: Option) -> dict:
        p: dict[str, Any] = {"description": f"{o.label}. {o.description}".strip(), "default": o.default}
        if o.type == "bool":
            p["type"] = "boolean"
        elif o.type == "int":
            p["type"] = "integer"
            if o.min is not None:
                p["minimum"] = o.min
            if o.max is not None:
                p["maximum"] = o.max
        else:
            p["enum"] = list(o.choice_values())
        return p

    langs = {}
    for lang in LANGUAGES:
        gprops = {}
        for g, opts in groups(lang):
            gprops[g] = {
                "type": "object",
                "description": GROUP_LABELS.get(g, g),
                "properties": {o.key: prop(o) for o in opts},
                "additionalProperties": False,
            }
        langs[lang] = {"type": "object", "properties": gprops, "additionalProperties": False}
    return {
        "$schema": "http://json-schema.org/draft-07/schema#",
        "title": "Configuração do Formatador Delphi/SQL",
        "type": "object",
        "properties": {
            "$schema": {"type": "string"},
            "format": {"const": "formatador-delphi-sql"},
            "version": {"type": "integer"},
            "name": {"type": "string"},
            **langs,
        },
        "additionalProperties": True,
    }


def iter_options(lang: str) -> Iterable[Option]:
    return iter(SCHEMAS[lang])
