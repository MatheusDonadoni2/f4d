"""Passo opcional que envolve em ``begin … end`` corpos de uma única instrução.

Trabalha sobre o texto de origem: descobre a estrutura das instruções (if/else, for, while, with, on…do, case, try,
repeat) e *insere* ``begin `` antes e ``; end`` depois do corpo. Nada é removido nem reordenado. O resultado segue
para o formatador normal, que cuida de indentação e quebras.

Cuidados:
* corpos que já são ``begin … end`` e a cadeia ``else if`` não são alterados;
* se houver diretiva de compilação ({$IFDEF …}) entre a palavra de controle e o fim do corpo, aquele corpo é deixado
  como está, pois inserir ``begin``/``end`` ali poderia desbalancear o código em alguma combinação de defines;
* qualquer problema inesperado devolve o texto original sem alterações.
"""

from __future__ import annotations

from bisect import bisect_left
from types import SimpleNamespace

from .lexer import ASM, COMMENT_KINDS, DIRECTIVE, IDENT, SYMBOL, Tok, tokenize

_TERMINATORS = frozenset({"else", "end", "until", "except", "finally"})
_OPENERS = frozenset({"begin", "try", "case", "asm"})


class _Giveup(Exception):
    pass


class _Blocker:
    def __init__(self, src: str, wrap_ctrl: bool, wrap_case: bool):
        toks = tokenize(src)
        self.s: list[Tok] = [t for t in toks if t.kind not in COMMENT_KINDS and t.kind != ASM]
        self.dirs = sorted(t.pos for t in toks if t.kind == DIRECTIVE)
        self.n = len(self.s)
        self.wrap_ctrl = wrap_ctrl
        self.wrap_case = wrap_case
        self.ins: list[tuple[int, int, str]] = []  # (posição, ordem, texto)
        self.depth = 0

    # ---------------------------------------------------------- utilitários
    def kw(self, i: int) -> str:
        if i >= self.n:
            return ""
        t = self.s[i]
        if t.kind != IDENT:
            return ""
        if i > 0 and self.s[i - 1].kind == SYMBOL and self.s[i - 1].text == ".":
            return ""
        return t.low

    def sym(self, i: int) -> str:
        return self.s[i].text if i < self.n and self.s[i].kind == SYMBOL else ""

    def _has_directive(self, a: int, b: int) -> bool:
        k = bisect_left(self.dirs, a)
        return k < len(self.dirs) and self.dirs[k] < b

    # --------------------------------------------------------------- partes
    def expr_until(self, i: int, stops: frozenset[str]) -> int:
        """Índice do primeiro token em ``stops`` (nível 0 de parênteses), ou -1 se a expressão não termina."""
        paren = 0
        while i < self.n:
            k = self.kw(i)
            if k in _OPENERS and k != "case":
                i = self.stmt(i)
                continue
            if paren == 0 and k in stops:
                return i
            t = self.sym(i)
            if t in ("(", "["):
                paren += 1
            elif t in (")", "]"):
                paren -= 1
            elif paren == 0 and (t == ";" or k in ("end", "until", "else", "except", "finally")):
                return -1
            i += 1
        return -1

    def simple_end(self, i: int) -> int:
        """Fim de uma instrução simples que começa em ``i`` (índice do ';' ou do terminador)."""
        paren = 0
        while i < self.n:
            k = self.kw(i)
            if k in _OPENERS:
                i = max(self.stmt(i), i + 1)
                continue
            t = self.sym(i)
            if t in ("(", "["):
                paren += 1
            elif t in (")", "]"):
                paren -= 1
            elif paren <= 0 and (t == ";" or k in _TERMINATORS):
                return i
            i += 1
        return self.n

    def stmt_list(self, i: int, terms: frozenset[str], handlers: bool = False) -> int:
        while i < self.n:
            k = self.kw(i)
            if k in terms:
                return i
            if self.sym(i) == ";" or (handlers and k == "else"):
                i += 1
                continue
            j = self.stmt(i, handlers)
            i = j if j > i else i + 1
        return self.n

    def body(self, i: int, wrap: bool, ctrl_end: Tok, allow_else_if: bool = False) -> int:
        """Corpo de if/else/for/while/with/on/case: insere begin/end se pedido. Retorna o índice após o corpo."""
        if i >= self.n:
            return i
        k = self.kw(i)
        if self.sym(i) == ";" or k in _TERMINATORS:
            return i  # corpo vazio
        if k == "begin" or (allow_else_if and k == "if"):
            return self.stmt(i)
        e = self.stmt(i)
        if wrap and e > i and not self._has_directive(ctrl_end.end, self.s[e - 1].end):
            self.ins.append((self.s[i].pos, len(self.ins), "begin "))
            self.ins.append((self.s[e - 1].end, len(self.ins), "; end"))
        return e

    # ------------------------------------------------------------ instruções
    def stmt(self, i: int, handlers: bool = False) -> int:
        self.depth += 1
        try:
            if self.depth > 150:
                raise _Giveup
            return self._stmt(i, handlers)
        finally:
            self.depth -= 1

    def _stmt(self, i: int, handlers: bool) -> int:
        if i >= self.n:
            return i
        k = self.kw(i)
        if k == "begin":
            j = self.stmt_list(i + 1, frozenset({"end"}))
            return j + 1 if self.kw(j) == "end" else j
        if k == "if":
            j = self.expr_until(i + 1, frozenset({"then"}))
            if j < 0:
                return self.simple_end(i)
            j = self.body(j + 1, self.wrap_ctrl, self.s[j])
            if self.kw(j) == "else":
                j = self.body(j + 1, self.wrap_ctrl, self.s[j], allow_else_if=True)
            return j
        if k in ("while", "for", "with") or (handlers and k == "on"):
            j = self.expr_until(i + 1, frozenset({"do"}))
            if j < 0:
                return self.simple_end(i)
            return self.body(j + 1, self.wrap_ctrl, self.s[j])
        if k == "try":
            j = self.stmt_list(i + 1, frozenset({"finally", "except", "end"}))
            if self.kw(j) in ("finally", "except"):
                is_except = self.kw(j) == "except"
                j = self.stmt_list(j + 1, frozenset({"end"}), handlers=is_except)
            return j + 1 if self.kw(j) == "end" else j
        if k == "case":
            j = self.expr_until(i + 1, frozenset({"of"}))
            if j < 0:
                return self.simple_end(i)
            j += 1
            while j < self.n and self.kw(j) not in ("end", "else"):
                c = self._label_colon(j)
                if c < 0:
                    j = max(self.simple_end(j), j + 1)
                else:
                    j = self.body(c + 1, self.wrap_case, self.s[c])
                if self.sym(j) == ";":
                    j += 1
            if self.kw(j) == "else":
                j = self.stmt_list(j + 1, frozenset({"end"}))
            return j + 1 if self.kw(j) == "end" else j
        if k == "repeat":
            j = self.stmt_list(i + 1, frozenset({"until"}))
            if self.kw(j) == "until":
                return self.simple_end(j + 1)
            return j
        if k == "asm":
            j = i + 1
            while j < self.n and self.kw(j) != "end":
                j += 1
            return j + 1
        return self.simple_end(i)

    def _label_colon(self, i: int) -> int:
        paren = 0
        while i < self.n:
            t = self.sym(i)
            if t in ("(", "["):
                paren += 1
            elif t in (")", "]"):
                paren -= 1
            elif paren == 0 and t == ":":
                return i
            elif paren == 0 and (t == ";" or self.kw(i) in _TERMINATORS):
                return -1
            i += 1
        return -1

    # ---------------------------------------------------------------- topo
    def run(self) -> None:
        i = 0
        while i < self.n:
            k = self.kw(i)
            if k == "begin":
                i = max(self.stmt(i), i + 1)
            elif k == "asm":
                i = max(self.stmt(i), i + 1)
            elif k in ("initialization", "finalization"):
                i = self.stmt_list(i + 1, frozenset({"finalization", "end"}))
            else:
                i += 1


def add_begin_end(src: str, options: SimpleNamespace) -> str:
    """Devolve ``src`` com begin/end inseridos conforme as opções (ou ``src`` se nada a fazer)."""
    ctrl = bool(getattr(options, "always_begin_end", False))
    case = bool(getattr(options, "begin_end_case_branches", False))
    if not (ctrl or case):
        return src
    b = _Blocker(src, ctrl, case)
    try:
        b.run()
    except (_Giveup, RecursionError):
        return src
    if not b.ins:
        return src
    parts: list[str] = []
    last = 0
    for pos, _order, text in sorted(b.ins, key=lambda x: (x[0], x[1])):
        parts.append(src[last:pos])
        parts.append(text)
        last = pos
    parts.append(src[last:])
    return "".join(parts)
