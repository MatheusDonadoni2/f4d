"""Realce de sintaxe simples para os editores (Delphi e SQL)."""

from __future__ import annotations

import re

from PySide6.QtCore import QRegularExpression  # noqa: F401  (mantém dependência explícita do Qt)
from PySide6.QtGui import QColor, QFont, QSyntaxHighlighter, QTextCharFormat

from ..delphi.keywords import RESERVED as DELPHI_KEYWORDS
from ..sql.keywords import DATATYPES, FUNCTIONS, KEYWORDS, LITERALS


def _fmt(color: str, bold: bool = False, italic: bool = False) -> QTextCharFormat:
    f = QTextCharFormat()
    f.setForeground(QColor(color))
    if bold:
        f.setFontWeight(QFont.Weight.Bold)
    f.setFontItalic(italic)
    return f


LIGHT = {"kw": "#5B3FD6", "str": "#0F8A5F", "com": "#9AA1AE", "num": "#C2410C", "type": "#0E7490", "func": "#9A3412",
         "dir": "#A16207"}
DARK = {"kw": "#A78BFA", "str": "#5FD3A3", "com": "#6B7385", "num": "#FDBA74", "type": "#5CC8E0", "func": "#F2C94C",
        "dir": "#E6B450"}

_TOKEN = re.compile(
    r"(?P<lc>//[^\n]*|--[^\n]*)"
    r"|(?P<dir>\{\$[^}]*\}?)"
    r"|(?P<bs>\{)|(?P<ps>\(\*)|(?P<cs>/\*)"
    r"|(?P<str>'(?:[^']|'')*'?)"
    r"|(?P<qid>\"[^\"]*\"?|\[[^\]\n]*\])"
    r"|(?P<num>\$[0-9A-Fa-f]+|\b\d+(?:\.\d+)?\b)"
    r"|(?P<word>[^\W\d]\w*)"
)


class CodeHighlighter(QSyntaxHighlighter):
    def __init__(self, document, language: str, dark: bool):
        super().__init__(document)
        self.language = language
        pal = DARK if dark else LIGHT
        self.f = {k: _fmt(v, bold=(k == "kw"), italic=(k == "com")) for k, v in pal.items()}

    # estados: 0 normal, 1 comentário { }, 2 comentário (* *), 3 comentário /* */
    def highlightBlock(self, text: str) -> None:
        state = self.previousBlockState()
        if state < 0:
            state = 0
        pos = 0
        n = len(text)
        while pos < n:
            if state:
                end_tok = {1: "}", 2: "*)", 3: "*/"}[state]
                j = text.find(end_tok, pos)
                if j < 0:
                    self.setFormat(pos, n - pos, self.f["com"])
                    pos = n
                else:
                    self.setFormat(pos, j + len(end_tok) - pos, self.f["com"])
                    pos = j + len(end_tok)
                    state = 0
                continue
            m = _TOKEN.search(text, pos)
            if not m:
                break
            kind = m.lastgroup
            s, e = m.start(), m.end()
            if kind == "lc":
                if m.group().startswith("--") and self.language == "delphi":
                    pos = e
                    continue
                if m.group().startswith("//") and self.language == "sql":
                    pos = e
                    continue
                self.setFormat(s, e - s, self.f["com"])
            elif kind == "dir":
                if self.language == "delphi":
                    self.setFormat(s, e - s, self.f["dir"])
                    if not m.group().endswith("}"):
                        state = 1
            elif kind == "bs":
                if self.language == "delphi":
                    j = text.find("}", e)
                    if j < 0:
                        self.setFormat(s, n - s, self.f["com"])
                        state = 1
                        e = n
                    else:
                        self.setFormat(s, j + 1 - s, self.f["com"])
                        e = j + 1
            elif kind == "ps":
                if self.language == "delphi":
                    j = text.find("*)", e)
                    if j < 0:
                        self.setFormat(s, n - s, self.f["com"])
                        state = 2
                        e = n
                    else:
                        self.setFormat(s, j + 2 - s, self.f["com"])
                        e = j + 2
            elif kind == "cs":
                if self.language == "sql":
                    j = text.find("*/", e)
                    if j < 0:
                        self.setFormat(s, n - s, self.f["com"])
                        state = 3
                        e = n
                    else:
                        self.setFormat(s, j + 2 - s, self.f["com"])
                        e = j + 2
            elif kind == "str":
                self.setFormat(s, e - s, self.f["str"])
            elif kind == "qid":
                if self.language == "sql":
                    self.setFormat(s, e - s, self.f["type"])
            elif kind == "num":
                self.setFormat(s, e - s, self.f["num"])
            elif kind == "word":
                w = m.group().upper() if self.language == "sql" else m.group().lower()
                if self.language == "delphi":
                    if w in DELPHI_KEYWORDS:
                        self.setFormat(s, e - s, self.f["kw"])
                else:
                    if w in KEYWORDS:
                        self.setFormat(s, e - s, self.f["kw"])
                    elif w in DATATYPES:
                        self.setFormat(s, e - s, self.f["type"])
                    elif w in LITERALS:
                        self.setFormat(s, e - s, self.f["num"])
                    elif w in FUNCTIONS and text[e:e + 1] == "(":
                        self.setFormat(s, e - s, self.f["func"])
            pos = e
        self.setCurrentBlockState(state)
