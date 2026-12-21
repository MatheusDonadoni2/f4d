"""Analisador léxico tolerante para Object Pascal / Delphi.

Nunca falha: qualquer caractere desconhecido vira um token SYMBOL. Isso permite
formatar código incompleto ou inválido.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

IDENT, NUMBER, STRING, SYMBOL = "ident", "number", "string", "symbol"
LINE_COMMENT, BLOCK_COMMENT, DIRECTIVE, ASM = "line_comment", "block_comment", "directive", "asm"
COMMENT_KINDS = (LINE_COMMENT, BLOCK_COMMENT, DIRECTIVE)


@dataclass
class Tok:
    kind: str
    text: str
    nl_before: int = 0  # quebras de linha antes do token
    ws_before: bool = False  # havia espaço em branco antes
    low: str = ""  # minúsculas (somente IDENT)
    role: str = ""  # kw | directive | type | const | gen_open | gen_close (preenchido pelo formatador)
    prev: "Tok | None" = None  # token significativo anterior (preenchido pelo formatador)
    pos: int = 0  # posição inicial no texto de origem
    end: int = 0  # posição final (exclusiva)

    def __repr__(self) -> str:  # pragma: no cover
        return f"{self.kind}:{self.text!r}"


_ws_re = re.compile(r"[ \t\f\v\r\n]+")
_line_comment_re = re.compile(r"//[^\n]*")
_directive_re = re.compile(r"\{\$[^}]*\}|\(\*\$.*?\*\)", re.S)
_brace_comment_re = re.compile(r"\{[^}]*\}?", re.S)
_paren_comment_re = re.compile(r"\(\*.*?(?:\*\)|\Z)", re.S)
_string_re = re.compile(
    r"(?:'(?:[^'\n]|'')*'|'[^'\n]*|#\$[0-9A-Fa-f]+|#\d+)+"
)
_number_re = re.compile(r"\$[0-9A-Fa-f_]+|%[01_]+|\d[\d_]*(?:\.\d[\d_]*)?(?:[eE][+-]?\d+)?")
_ident_re = re.compile(r"&?[^\W\d]\w*|&\w+", re.UNICODE)
_multi_sym = (":=", "<=", ">=", "<>", "..", "**", "><")
_asm_scan_re = re.compile(
    r"//[^\n]*|\{[^}]*\}|\(\*.*?\*\)|'(?:[^'\n]|'')*'|\bend\b|[^/{(\'e]+|.", re.S | re.I
)
_asm_end_re = re.compile(r"\bend\b", re.I)


def _scan_asm(src: str, pos: int) -> int:
    """Retorna a posição do 'end' que fecha um bloco asm iniciado em ``pos``."""
    n = len(src)
    while pos < n:
        m = _asm_scan_re.match(src, pos)
        if not m:
            break
        if m.group(0).lower() == "end" and _is_word_boundary(src, m.start(), m.end()):
            return m.start()
        pos = m.end()
    return n


def _is_word_boundary(src: str, a: int, b: int) -> bool:
    before = src[a - 1] if a > 0 else " "
    after = src[b] if b < len(src) else " "
    return not (before.isalnum() or before == "_") and not (after.isalnum() or after == "_")


def tokenize(src: str) -> list[Tok]:
    toks: list[Tok] = []
    i, n = 0, len(src)
    nl = 0
    ws = False
    prev_sig_text = ""
    while i < n:
        c = src[i]
        if c in " \t\f\v\r\n":
            m = _ws_re.match(src, i)
            seg = m.group(0)
            nl += seg.count("\n")
            ws = True
            i = m.end()
            continue
        kind = SYMBOL
        end = i + 1
        if c == "/" and src.startswith("//", i):
            end = _line_comment_re.match(src, i).end()
            kind = LINE_COMMENT
        elif c == "{":
            m = _directive_re.match(src, i)
            if m:
                kind = DIRECTIVE
            else:
                m = _brace_comment_re.match(src, i)
                kind = BLOCK_COMMENT
            end = m.end()
        elif c == "(" and src.startswith("(*", i):
            m = _directive_re.match(src, i)
            if m:
                kind = DIRECTIVE
            else:
                m = _paren_comment_re.match(src, i)
                kind = BLOCK_COMMENT
            end = m.end()
        elif c == "'" and (q := _quote_run(src, i)) >= 3 and q % 2 == 1 and _only_ws_to_eol(src, i + q):
            # literal de várias linhas (Delphi 12): abre com um número ímpar de aspas (3, 5, 7…) no fim da linha
            close = re.compile(r"\n[ \t]*" + "'" * q).search(src, i + q)
            end = close.end() if close else n
            kind = STRING
        elif c == "'" or (c == "#" and i + 1 < n and (src[i + 1].isdigit() or src[i + 1] == "$")):
            m = _string_re.match(src, i)
            if m:
                end, kind = m.end(), STRING
        elif c.isdigit() or (c in "$%" and i + 1 < n and (src[i + 1] in "0123456789abcdefABCDEF" if c == "$" else src[i + 1] in "01")):
            m = _number_re.match(src, i)
            if m:
                end, kind = m.end(), NUMBER
        elif c.isalpha() or c == "_" or (c == "&" and i + 1 < n and (src[i + 1].isalnum() or src[i + 1] == "_")):
            m = _ident_re.match(src, i)
            if m:
                end, kind = m.end(), IDENT
        else:
            for s in _multi_sym:
                if src.startswith(s, i):
                    end = i + len(s)
                    break
        text = src[i:end]
        tok = Tok(kind, text, nl, ws, pos=i, end=end)
        if kind == IDENT:
            tok.low = text.lower()
        toks.append(tok)
        nl, ws = 0, False
        i = end
        if kind not in COMMENT_KINDS:
            if kind == IDENT and tok.low == "asm" and prev_sig_text != ".":
                stop = _scan_asm(src, i)
                body = src[i:stop]
                if body.strip():
                    body = body.rstrip(" \t\n")
                    toks.append(Tok(ASM, body, 0, False, pos=i, end=stop))
                    i = stop
            prev_sig_text = text
    return toks


def _quote_run(src: str, pos: int) -> int:
    """Quantas aspas simples seguidas começam em ``pos``."""
    j = pos
    while j < len(src) and src[j] == "'":
        j += 1
    return j - pos


def _only_ws_to_eol(src: str, pos: int) -> bool:
    j = src.find("\n", pos)
    seg = src[pos:] if j < 0 else src[pos:j]
    return seg.strip() == ""


def signature(src: str) -> list[tuple[str, str]]:
    """Sequência de tokens significativos (para a checagem de segurança).

    Identificadores são comparados sem diferenciar maiúsculas/minúsculas, pois
    Delphi não diferencia. Comentários e strings são comparados exatamente
    (comentários de bloco multi-linha ignoram apenas a indentação das linhas).
    """
    sig = []
    for t in tokenize(src):
        if t.kind == IDENT:
            sig.append((IDENT, t.low))
        elif t.kind in (BLOCK_COMMENT, DIRECTIVE):
            sig.append((t.kind, "\n".join(ln.strip() for ln in t.text.strip().split("\n"))))
        elif t.kind == ASM:
            sig.append((ASM, "\n".join(ln.strip() for ln in t.text.split("\n") if ln.strip())))
        elif t.kind == LINE_COMMENT:
            sig.append((t.kind, t.text.rstrip()))
        else:
            sig.append((t.kind, t.text))
    return sig
