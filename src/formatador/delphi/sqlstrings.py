"""SQL dentro de strings Delphi: encontra, formata com o motor SQL e escreve de volta.

Roda depois do layout do Delphi (``engine.py``). Reconhece, por onde o texto aparece:

* ``Q.SQL.Text := '...' + '...';``  e  ``Q.CommandText := ...``
* ``Q.SQL.Add('...');`` em sequência: as linhas viram um só SQL e voltam como várias chamadas ``Add``
* ``ExecSQL('...')``, ``Execute``, ``Open``, ``Format('...', [...])``, e constantes/variáveis com sql/query no nome
* literais de várias linhas do Delphi 12 (``'''`` … ``'''``)

Partes que não são texto fixo (``IntToStr(X)``, ``QuotedStr(S)``…) e marcadores do ``Format`` (``%s``, ``%d``…) viram
identificadores provisórios enquanto o SQL é formatado e voltam no mesmo lugar.

Nada é trocado sem prova: o SQL novo precisa ter os mesmos tokens do antigo (``sql.lexer.signature``), os
provisórios precisam aparecer uma vez cada e, depois de escrito, o Delphi é lido de novo e conferido. Se qualquer
checagem falhar, o trecho fica como estava e um aviso é devolvido.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from types import SimpleNamespace

from ..sql.formatter import format_sql_text
from ..sql.lexer import signature as sql_signature
from .lexer import COMMENT_KINDS, IDENT, STRING, SYMBOL, Tok, tokenize

# ---------------------------------------------------------------- reconhecimento do contexto

_STARTS = re.compile(
    r"\s*(select|insert|update|delete|with|merge|create|alter|drop|truncate|exec|execute|grant|revoke|explain)\b", re.I)
_COMPANION = {
    "select": r"\b(from|into|where|union)\b",
    "insert": r"\binto\b",
    "update": r"\bset\b",
    "delete": r"\bfrom\b",
    "with": r"\bas\s*\(",
    "merge": r"\busing\b",
    "create": r"\b(table|index|view|procedure|function|trigger|sequence|database|schema|domain|generator|exception)\b",
    "alter": r"\b(table|index|view|procedure|function|trigger|sequence|database|schema|domain|generator|exception)\b",
    "drop": r"\b(table|index|view|procedure|function|trigger|sequence|database|schema|domain|generator|exception)\b",
    "truncate": r"\btable\b",
    "grant": r"\bto\b",
    "revoke": r"\bfrom\b",
    "explain": r"\bselect\b",
}
_NAME_HINT = re.compile(r"sql|query|qry|consulta|script", re.I)
_STRONG_CALL = {"execsql", "executesql", "executedirect", "opensql", "runsql"}
_WEAK_CALL = {"execute", "open", "format", "query", "openquery"}

_PH = re.compile(r"ZZF4D([ES])(\d+)ZZ", re.I)
_FMT_SPEC = re.compile(r"%(?:\d+:)?[-+ 0#]*(?:\d+|\*)?(?:\.(?:\d+|\*))?[sdfgxpceumSDFGXPCEUM]")
_CODE = re.compile(r"#(?:\$([0-9A-Fa-f]+)|(\d+))")

_ABORT_SYMS = ("=", "<>", "<", ">", "<=", ">=", ":=", "..")
_ABORT_WORDS = {"and", "or", "xor", "then", "do", "of", "to", "downto", "in", "is", "as", "div", "mod", "shl", "shr"}
_END_WORDS = {"end", "else", "until", "finally", "except"}
_BOUNDARY = {";", "begin", "try", "finally", "except"}


def _starts_like_sql(text: str, strict: bool) -> bool:
    m = _STARTS.match(text)
    if not m:
        return False
    if not strict:
        return True
    comp = _COMPANION.get(m.group(1).lower())
    return bool(comp and re.search(comp, text, re.I))


# ---------------------------------------------------------------- decodificação / codificação de literais

def decode_literal(text: str) -> str | None:
    """Valor de um token STRING do Delphi (``'a''b'#13#10`` ou ``'''…'''``). ``None`` se não for válido."""
    if text.startswith("'''") and "\n" in text:
        return _decode_multiline(text)
    out: list[str] = []
    i, n = 0, len(text)
    try:
        while i < n:
            c = text[i]
            if c == "'":
                i += 1
                while True:
                    if i >= n:
                        return None
                    if text[i] == "'":
                        if i + 1 < n and text[i + 1] == "'":
                            out.append("'")
                            i += 2
                            continue
                        i += 1
                        break
                    out.append(text[i])
                    i += 1
            elif c == "#":
                m = _CODE.match(text, i)
                if not m:
                    return None
                out.append(chr(int(m.group(1), 16) if m.group(1) else int(m.group(2))))
                i = m.end()
            else:
                return None
    except (ValueError, OverflowError):
        return None
    return "".join(out).replace("\r\n", "\n").replace("\r", "\n")


def _decode_multiline(text: str) -> str | None:
    m = re.match(r"('+)[ \t]*\n", text)
    if not m:
        return None
    q = len(m.group(1))
    body = text[m.end():]
    close = re.search(r"\n?([ \t]*)'{%d}\Z" % q, body)
    if not close:
        return None
    indent = close.group(1)
    content = body[:close.start()]
    lines = content.split("\n") if content else []
    out = []
    for ln in lines:
        ln = ln.rstrip("\r")
        if not ln.strip():
            out.append("")
        elif ln.startswith(indent):
            out.append(ln[len(indent):])
        else:
            return None
    return "\n".join(out)


def _encode_lit(text: str) -> str:
    """Texto -> literal Delphi em uma linha (quebras viram ``#13#10``)."""
    parts: list[str] = []
    buf: list[str] = []

    def flush() -> None:
        if buf:
            parts.append("'" + "".join(buf).replace("'", "''") + "'")
            buf.clear()

    for ch in text:
        if ch == "\n":
            flush()
            parts.append("#13#10")
        elif ord(ch) < 32 and ch != "\t":
            flush()
            parts.append(f"#{ord(ch)}")
        else:
            buf.append(ch)
    flush()
    return "".join(parts) or "''"


def _multiline_block(lines: list[str], open_indent: str, unit: str) -> str:
    """Literal ``'''…'''`` escrito por inteiro nas linhas de baixo.

    ::

        <open_indent>'''
        <open_indent><unit>SELECT …
        <open_indent>'''

    O ``'''`` de fechamento fica alinhado ao de abertura; o SQL entra um nível dentro. Como o Delphi tira da string o
    recuo do fechamento, cada linha do valor começa com ``unit`` (inofensivo no SQL).
    """
    content = "\n".join(lines)
    run = max((len(m.group(0)) for m in re.finditer(r"'+", content)), default=0)
    n = 3 if run < 3 else (run + 1 if (run + 1) % 2 == 1 else run + 2)
    q = "'" * n
    inner = open_indent + unit
    body = "\n".join((inner + ln) if ln.strip() else "" for ln in lines)
    return f"{open_indent}{q}\n{body}\n{open_indent}{q}"


# ---------------------------------------------------------------- cadeias de strings

@dataclass
class _Chain:
    elems: list[tuple[str, str]]  # ("lit", texto) | ("expr", código Delphi)
    last: int                     # índice do último token da cadeia
    multiline: bool               # o primeiro literal era um '''…'''


def _is_sym(t: Tok | None, *texts: str) -> bool:
    return t is not None and t.kind == SYMBOL and t.text in texts


def _parse_chain(toks: list[Tok], i: int, text: str) -> _Chain | None:
    n = len(toks)
    first = decode_literal(toks[i].text)
    if first is None or (i + 1 < n and _is_sym(toks[i + 1], ".", "[")):
        return None
    elems: list[tuple[str, str]] = [("lit", first)]
    last, j = i, i + 1
    while j < n and _is_sym(toks[j], "+"):
        k = j + 1
        if k >= n or toks[k].kind in COMMENT_KINDS:
            return None
        if toks[k].kind == STRING and not (k + 1 < n and _is_sym(toks[k + 1], ".", "[")):
            lit = decode_literal(toks[k].text)
            if lit is None:
                return None
            elems.append(("lit", lit))
            last, j = k, k + 1
            continue
        depth, m = 0, k
        while m < n:
            t = toks[m]
            if t.kind in COMMENT_KINDS:
                return None
            if t.kind == SYMBOL:
                if t.text in ("(", "["):
                    depth += 1
                elif t.text in (")", "]"):
                    if depth == 0:
                        break
                    depth -= 1
                elif depth == 0 and t.text in ("+", ";", ","):
                    break
                elif depth == 0 and t.text in _ABORT_SYMS:
                    return None
            elif t.kind == IDENT and depth == 0:
                if t.low in _ABORT_WORDS:
                    return None
                if t.low in _END_WORDS:
                    break
            m += 1
        if m == k:
            return None
        code = text[toks[k].pos:toks[m - 1].end]
        if code.strip().lower() == "slinebreak":
            elems.append(("lit", "\n"))
        else:
            elems.append(("expr", code))
        last, j = m - 1, m
    nxt = toks[last + 1] if last + 1 < n else None
    if nxt is not None and not (_is_sym(nxt, ";", ")", ",", "]") or (nxt.kind == IDENT and nxt.low in _END_WORDS)):
        return None  # a cadeia faz parte de uma expressão maior
    return _Chain(elems, last, "\n" in toks[i].text)


def _dotted(toks: list[Tok], k: int) -> tuple[list[str], int]:
    """Nomes (minúsculos) da cadeia A.B.C que termina no token ``k`` e o índice do primeiro."""
    start = k
    names = [toks[k].low]
    while start >= 2 and _is_sym(toks[start - 1], ".") and toks[start - 2].kind == IDENT:
        start -= 2
        names.insert(0, toks[start].low)
    return names, start


def _classify(toks: list[Tok], pi: int) -> tuple[str, list[str], int] | None:
    op = toks[pi]
    if op.kind != SYMBOL:
        return None
    if op.text in ("(", ":=") and pi > 0 and toks[pi - 1].kind == IDENT:
        names, start = _dotted(toks, pi - 1)
        return ("call" if op.text == "(" else "assign"), names, start
    if op.text == "=":
        k = pi - 1
        if k >= 2 and toks[k].kind == IDENT and _is_sym(toks[k - 1], ":") and toks[k - 2].kind == IDENT:
            k -= 2
        elif not (k >= 0 and toks[k].kind == IDENT):
            return None
        before = toks[k - 1] if k >= 1 else None
        if before is not None and not (_is_sym(before, ";") or (before.kind == IDENT and before.low in
                                                                  ("const", "var", "resourcestring"))):
            return None
        return "const", [toks[k].low], k
    return None


def _strength(kind: str, names: list[str]) -> str | None:
    last, last2 = names[-1], tuple(names[-2:])
    if kind == "assign":
        if last2 == ("sql", "text") or last in ("commandtext", "sqltext"):
            return "strong"
        if _NAME_HINT.search(last):
            return "hint"
    elif kind == "const":
        if _NAME_HINT.search(last):
            return "hint"
    elif kind == "call":
        if last2 in (("sql", "add"), ("sql", "append")) or last in _STRONG_CALL:
            return "strong"
        if last in _WEAK_CALL or _NAME_HINT.search(last):
            return "weak"
    return None


# ---------------------------------------------------------------- bloco de SQL

class _Block:
    """Um SQL a formatar: o texto com identificadores provisórios no lugar das partes que não são texto fixo."""

    def __init__(self) -> None:
        self.exprs: list[str] = []
        self.specs: dict[str, str] = {}

    def add(self, elems: list[tuple[str, str]]) -> str:
        out = []
        for kind, value in elems:
            if kind == "expr":
                self.exprs.append(value)
                out.append(f"ZZF4DE{len(self.exprs) - 1}ZZ")
            else:
                def protect(m: re.Match) -> str:
                    key = f"ZZF4DS{len(self.specs)}ZZ"
                    self.specs[key.upper()] = m.group(0)
                    return key
                out.append(_FMT_SPEC.sub(protect, value))
        return "".join(out)

    def restore_specs(self, text: str) -> str:
        return _PH.sub(lambda m: self.specs.get(m.group(0).upper(), m.group(0)), text)

    def lines(self, formatted: str) -> list[list[tuple[str, str]]]:
        """Cada linha do SQL formatado como lista de ("lit", texto) | ("expr", código)."""
        result = []
        for line in formatted.split("\n"):
            parts: list[tuple[str, str]] = []
            pos = 0
            for m in _PH.finditer(line):
                if m.start() > pos:
                    parts.append(("lit", line[pos:m.start()]))
                if m.group(1).upper() == "E":
                    parts.append(("expr", self.exprs[int(m.group(2))]))
                else:
                    parts.append(("lit", self.specs[m.group(0).upper()]))
                pos = m.end()
            if pos < len(line):
                parts.append(("lit", line[pos:]))
            merged: list[tuple[str, str]] = []
            for part in parts:
                if merged and merged[-1][0] == "lit" and part[0] == "lit":
                    merged[-1] = ("lit", merged[-1][1] + part[1])
                else:
                    merged.append(part)
            result.append(merged)
        return result


def _code(parts: list[tuple[str, str]]) -> str:
    return " + ".join(_encode_lit(v) if k == "lit" else v for k, v in parts) or "''"


def _rebuild(code: str, block: _Block) -> str | None:
    """Lê de volta o Delphi escrito e devolve o SQL (com os provisórios das partes de código)."""
    toks = tokenize(code)
    if not toks or toks[0].kind != STRING:
        return None
    ch = _parse_chain(toks, 0, code)
    if ch is None or ch.last != len(toks) - 1:
        return None
    out, e = [], 0
    for kind, value in ch.elems:
        if kind == "expr":
            out.append(f"ZZF4DE{e}ZZ")
            e += 1
        else:
            out.append(value)
    return "".join(out)


def _has_line_comment(sql: str) -> bool:
    return any(k == "line_comment" for k, _ in sql_signature(sql))


# ---------------------------------------------------------------- a passada

def _unit(opts: SimpleNamespace) -> str:
    return "\t" if getattr(opts, "use_tabs", False) else " " * int(getattr(opts, "indent_size", 2))


def _line_indent(text: str, pos: int) -> str:
    start = text.rfind("\n", 0, pos) + 1
    m = re.match(r"[ \t]*", text[start:])
    return m.group(0)


def rewrite(text: str, opts: SimpleNamespace, sql_opts: SimpleNamespace) -> tuple[str, list[str]]:
    """Formata o SQL das strings de ``text`` (Delphi já formatado). Devolve (texto novo, avisos)."""
    toks = tokenize(text)
    n = len(toks)
    layout = getattr(opts, "sql_string_layout", "keep")
    unit = _unit(opts)
    cont = max(int(getattr(opts, "continuation_indent", 1)), 0)   # níveis de recuo das linhas de continuação
    edits: list[tuple[int, int, str]] = []
    notes: list[str] = []

    def line_of(pos: int) -> int:
        return text.count("\n", 0, pos) + 1

    def format_block(block: _Block, sql: str, strict: bool) -> str | None:
        """Formata e confere; devolve o SQL formatado (ainda com provisórios) ou None."""
        if not sql.strip() or not _starts_like_sql(block.restore_specs(sql), strict):
            return None
        try:
            out = format_sql_text(sql, sql_opts)
        except Exception as e:  # noqa: BLE001
            notes.append(f"SQL em string não alterado: erro ao formatar ({type(e).__name__})")
            return None
        out = "\n".join(ln.rstrip() for ln in out.replace("\r\n", "\n").split("\n")).strip("\n")
        if sql_signature(sql) != sql_signature(out):
            notes.append("SQL em string não alterado: a formatação mudaria o conteúdo do SQL")
            return None
        found = sorted(int(m.group(2)) for m in _PH.finditer(out) if m.group(1).upper() == "E")
        if found != list(range(len(block.exprs))) or out.upper().count("ZZF4DS") != len(block.specs):
            notes.append("SQL em string não alterado: uma parte de código ou marcador (%s) se perdeu na formatação")
            return None
        return out

    i = 0
    while i < n:
        t = toks[i]
        pi = i - 1
        if t.kind != STRING or pi < 0 or toks[pi].kind != SYMBOL or toks[pi].text not in ("(", ":=", "="):
            i += 1
            continue
        ctx = _classify(toks, pi)
        strength = _strength(ctx[0], ctx[1]) if ctx else None
        ch = _parse_chain(toks, i, text) if strength else None
        if ch is None:
            i += 1
            continue
        kind, names, start = ctx
        strict = strength != "strong"
        multiline_in = ch.multiline

        # ---- sequência de X.SQL.Add('…');
        if kind == "call" and tuple(names[-2:]) in (("sql", "add"), ("sql", "append")):
            prev = next((toks[k] for k in range(start - 1, -1, -1) if toks[k].kind not in COMMENT_KINDS), None)
            statement_ok = prev is None or prev.text.lower() in _BOUNDARY
            if (statement_ok and _is_sym(toks[ch.last + 1] if ch.last + 1 < n else None, ")")
                    and _is_sym(toks[ch.last + 2] if ch.last + 2 < n else None, ";")):
                head = [x.text.lower() for x in toks[start:pi + 1]]
                chains = [ch]
                cur = ch.last + 2
                while True:
                    s2 = cur + 1
                    if [x.text.lower() for x in toks[s2:s2 + len(head)]] != head:
                        break
                    ci = s2 + len(head)
                    if ci >= n or toks[ci].kind != STRING:
                        break
                    c2 = _parse_chain(toks, ci, text)
                    if c2 is None or not (_is_sym(toks[c2.last + 1] if c2.last + 1 < n else None, ")")
                                          and _is_sym(toks[c2.last + 2] if c2.last + 2 < n else None, ";")):
                        break
                    chains.append(c2)
                    cur = c2.last + 2
                block = _Block()
                sql = "\n".join(block.add(c.elems) for c in chains)
                out = format_block(block, sql, strict=False)
                if out is not None:
                    parts = block.lines(out)
                    callee = text[toks[start].pos:toks[pi].end]
                    indent = _line_indent(text, toks[start].pos)
                    use_ml = (layout == "multiline" or (layout == "keep" and multiline_in)) and not block.exprs
                    if use_ml and len(parts) > 1:
                        body = ["".join(v for _, v in p_) for p_ in parts]
                        open_indent = indent + unit * cont
                        block_text = _multiline_block(body, open_indent, unit)
                        new = f"{callee}\n{block_text});"
                    else:
                        new = ("\n" + indent).join(f"{callee}{_code(p_)});" for p_ in parts)
                    # prova: ler de volta cada linha e comparar com o SQL formatado
                    back = []
                    ok = True
                    if not (use_ml and len(parts) > 1):
                        eidx = 0
                        for p_ in parts:
                            rb = _rebuild(_code(p_), block)
                            if rb is None:
                                ok = False
                                break
                            # renumera os provisórios na ordem em que aparecem
                            def renum(m: re.Match) -> str:
                                nonlocal eidx
                                r = f"ZZF4DE{eidx}ZZ"
                                eidx += 1
                                return r
                            back.append(re.sub(r"ZZF4DE\d+ZZ", renum, rb))
                        ok = ok and sql_signature("\n".join(back)) == sql_signature(block.restore_specs(out))
                    else:
                        dec = decode_literal(block_text[len(open_indent):])
                        ok = dec is not None and sql_signature(dec) == sql_signature(block.restore_specs(out))
                    if ok:
                        edits.append((toks[start].pos, toks[cur].end, new))
                    else:
                        notes.append(f"linha {line_of(toks[start].pos)}: SQL em string não alterado (conferência final falhou)")
                i = cur + 1
                continue
            i += 1
            continue

        # ---- cadeia única: := '…' + '…';  /  Chamada('…' + '…')
        if kind == "const" and not _is_sym(toks[ch.last + 1] if ch.last + 1 < n else None, ";"):
            i += 1
            continue
        block = _Block()
        sql = block.add(ch.elems)
        out = format_block(block, sql, strict=strict)
        if out is None:
            i = ch.last + 1
            continue
        parts = block.lines(out)
        indent = _line_indent(text, toks[pi].pos)
        lead = " " if toks[pi].text in (":=", "=") else ""
        use_ml = (layout == "multiline" or (layout == "keep" and multiline_in)) and not block.exprs and len(parts) > 1
        newline_sep = _has_line_comment(sql)
        if len(parts) == 1:
            code = _code(parts[0])
            new = lead + code
        elif use_ml:
            open_indent = indent + unit * cont
            block_text = _multiline_block(["".join(v for _, v in p_) for p_ in parts], open_indent, unit)
            code = block_text[len(open_indent):]
            new = "\n" + block_text
        else:
            frags = []
            for idx, p_ in enumerate(parts):
                p_ = list(p_)
                if idx < len(parts) - 1:
                    sep = "\n" if newline_sep else " "
                    if p_ and p_[-1][0] == "lit":
                        p_[-1] = ("lit", p_[-1][1] + sep)
                    else:
                        p_.append(("lit", sep))
                frags.append(_code(p_))
            code = " +\n".join(indent + unit + f for f in frags)
            new = "\n" + code
            code = " + ".join(frags)
        # prova: ler de volta
        back = _rebuild(code, block) if not use_ml else decode_literal(code)
        want = block.restore_specs(out)
        if back is None or sql_signature(back) != sql_signature(want):
            notes.append(f"linha {line_of(toks[i].pos)}: SQL em string não alterado (conferência final falhou)")
            i = ch.last + 1
            continue
        edits.append((toks[pi].end, toks[ch.last].end, new))
        i = ch.last + 1

    if not edits:
        return text, notes
    for a, b, new in sorted(edits, reverse=True):
        text = text[:a] + new + text[b:]
    return text, notes
