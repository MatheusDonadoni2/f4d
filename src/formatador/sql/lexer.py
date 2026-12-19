"""Analisador léxico tolerante para SQL (vários dialetos). Nunca falha."""

from __future__ import annotations

import re
from dataclasses import dataclass

WORD, NUMBER, STRING, QIDENT, VAR = "word", "number", "string", "qident", "var"
OP, PUNCT = "op", "punct"
LINE_COMMENT, BLOCK_COMMENT = "line_comment", "block_comment"
COMMENTS = (LINE_COMMENT, BLOCK_COMMENT)


@dataclass
class Tok:
    kind: str
    text: str
    nl_before: int = 0
    ws_before: bool = False
    up: str = ""  # maiúsculas (WORD)
    role: str = ""  # kw | func | type | literal | ident (preenchido pelo formatador)

    def __repr__(self) -> str:  # pragma: no cover
        return f"{self.kind}:{self.text!r}"


_ws = re.compile(r"\s+")
_line_c = re.compile(r"--[^\n]*|#(?![>\w#])[^\n]*")
_block_c = re.compile(r"/\*.*?(?:\*/|\Z)", re.S)
_string_std = re.compile(r"'(?:[^']|'')*(?:'|\Z)", re.S)
_string = _string_std
_dollar = re.compile(r"\$([A-Za-z_]\w*)?\$.*?\$\1\$", re.S)
_dq = re.compile(r'"(?:[^"]|"")*(?:"|\Z)', re.S)
_bt = re.compile(r"`(?:[^`]|``)*(?:`|\Z)", re.S)
_br = re.compile(r"\[[^\[\]\n]*\]")
_number = re.compile(r"0[xX][0-9A-Fa-f]+|\d+(?:\.\d+)?(?:[eE][+-]?\d+)?|\.\d+(?:[eE][+-]?\d+)?")
_word = re.compile(r"(?:@@?|##?)?[^\W\d][\w$#@]*|@@?\w+|##?\w+", re.U)
_bind = re.compile(r":[^\W\d]\w*|\$\d+|\?\d*", re.U)
_ops = (
    "->>", "<=>", "!~*", "<<=", ">>=", "||", "::", "->", "#>>", "#>", "<>", "!=", "<=", ">=", ":=", "+=", "-=", "*=", "/=",
    "%=", "&&", "**", "<<", ">>", "=>", "!<", "!>", "~*", "!~", "@>", "<@",
)
_prefix_chars = "NnEeXxBbUu"


def tokenize(src: str) -> list[Tok]:
    toks: list[Tok] = []
    i, n = 0, len(src)
    nl, ws = 0, False
    prev_end_char = ""
    while i < n:
        c = src[i]
        if c.isspace():
            m = _ws.match(src, i)
            nl += m.group(0).count("\n")
            ws = True
            i = m.end()
            continue
        kind, end = OP, i + 1
        if c == "-" and src.startswith("--", i):
            m = _line_c.match(src, i)
            kind, end = LINE_COMMENT, m.end()
        elif c == "/" and src.startswith("/*", i):
            m = _block_c.match(src, i)
            kind, end = BLOCK_COMMENT, m.end()
        elif c == "#" and not ws and False:
            pass
        elif c == "'":
            m = _string.match(src, i)
            kind, end = STRING, m.end()
        elif c == '"':
            m = _dq.match(src, i)
            kind, end = QIDENT, m.end()
        elif c == "`":
            m = _bt.match(src, i)
            kind, end = QIDENT, m.end()
        elif c == "[" and not (prev_end_char.isalnum() or prev_end_char in "_)]\"") and _br.match(src, i):
            m = _br.match(src, i)
            kind, end = QIDENT, m.end()
        elif c == "$" and (m := _dollar.match(src, i)):
            kind, end = STRING, m.end()
        elif c.isdigit() or (c == "." and i + 1 < n and src[i + 1].isdigit() and not prev_end_char.isalnum()
                             and prev_end_char not in ")]\"_"):
            m = _number.match(src, i)
            kind, end = NUMBER, m.end()
        elif c.isalpha() or c in "_@#" or (c == "&" and False):
            m = _word.match(src, i)
            if m:
                end = m.end()
                kind = WORD
                text = src[i:end]
                if end < n and src[end] == "'" and text in ("N", "n", "E", "e", "X", "x", "B", "b", "U&"):
                    mm = _string_std.match(src, end) if text.lower() != "e" else _string.match(src, end)
                    end, kind = mm.end(), STRING
                elif text[0] in "@#":
                    kind = VAR if text[0] == "@" else WORD
            else:
                kind, end = OP, i + 1
        elif c == ":" and not src.startswith("::", i) and not src.startswith(":=", i) and (m := _bind.match(src, i)) \
                and not (prev_end_char.isalnum() or prev_end_char in "_)]"):
            kind, end = VAR, m.end()
        elif (c == "$" or c == "?") and (m := _bind.match(src, i)):
            kind, end = VAR, m.end()
        elif c in "(),;.":
            kind, end = PUNCT, i + 1
        else:
            for s in _ops:
                if src.startswith(s, i):
                    end = i + len(s)
                    break
        text = src[i:end]
        t = Tok(kind, text, nl, ws)
        if kind == WORD:
            t.up = text.upper()
        toks.append(t)
        prev_end_char = text[-1]
        nl, ws = 0, False
        i = end
    return toks


def signature(src: str) -> list[tuple[str, str]]:
    """Tokens significativos para a checagem de segurança.

    Palavras (não entre aspas) ignoram maiúsculas/minúsculas; strings,
    identificadores entre aspas e comentários são comparados exatamente.
    """
    sig = []
    for t in tokenize(src):
        if t.kind == WORD:
            sig.append((WORD, t.up))
        elif t.kind == BLOCK_COMMENT:
            sig.append((t.kind, "\n".join(ln.strip() for ln in t.text.strip().split("\n"))))
        elif t.kind == LINE_COMMENT:
            sig.append((t.kind, t.text.rstrip()))
        elif t.kind in (STRING, QIDENT):
            sig.append((t.kind, t.text.rstrip()))  # literal sem fechamento vai até o fim do texto
        else:
            sig.append((t.kind, t.text))
    return sig
