"""Formatador de Object Pascal / Delphi baseado em tokens e linhas lógicas.

Não constrói uma árvore sintática completa: mantém uma pilha de blocos
(begin/try/case/class/section/rotina…) suficiente para calcular indentação e
quebras, e por isso tolera código incompleto ou inválido.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

from .keywords import (
    BINARY_OPS, CONSTS, PROPERTY_WORDS, RESERVED, ROUTINE_DIRECTIVES, ROUTINE_WORDS,
    SECTION_WORDS, SPACE_BEFORE_BRACKET, SPACE_BEFORE_PAREN, STD_TYPES, UNIT_PART_WORDS,
    VISIBILITY_WORDS,
)
from .blocks import add_begin_end
from .lexer import (
    ASM, BLOCK_COMMENT, COMMENT_KINDS, DIRECTIVE, IDENT, LINE_COMMENT, NUMBER, STRING, SYMBOL,
    Tok, tokenize,
)

STMT_FRAMES = ("begin", "try", "case", "caseelse", "repeat", "top")
ANON_FRAMES = ("begin", "try", "case", "caseelse", "repeat")  # onde um procedure/function é método anônimo
BLOCK_KINDS = ("begin", "try", "case", "class", "record", "intf", "asm")
DECL_FRAMES = ("section", "class", "record", "intf")
NON_DECL_WORDS = ROUTINE_WORDS | {"property", "class", "constructor", "destructor"} | VISIBILITY_WORDS | SECTION_WORDS
GENERIC_BAD = RESERVED - {"array", "of", "class", "constructor", "record", "string"}
HEADING_SKIP = {"abstract", "sealed"}
SIG_WORDS = ("procedure", "function", "constructor", "destructor", "operator")


def _paren_kind(toks: list[Tok], k: int) -> str | None:
    """Classifica o '(' em toks[k]: 'sig' (parâmetros de rotina/tipo procedural), 'call' (argumentos) ou None."""
    j = k - 1
    while j >= 0 and toks[j].kind in COMMENT_KINDS:
        j -= 1
    if j < 0:
        return None
    p = toks[j]
    if p.kind == IDENT and p.low in ("procedure", "function"):
        return "sig"  # método anônimo ou tipo procedural
    if p.kind == SYMBOL and p.role == "gen_close":  # Nome<T>(...)
        depth = 0
        while j >= 0:
            u = toks[j]
            if u.kind == SYMBOL and u.role == "gen_close":
                depth += 1
            elif u.kind == SYMBOL and u.role == "gen_open":
                depth -= 1
                if depth == 0:
                    break
            j -= 1
        j -= 1
        while j >= 0 and toks[j].kind in COMMENT_KINDS:
            j -= 1
        if j < 0:
            return None
        p = toks[j]
    if p.kind != IDENT or p.low in RESERVED:
        return None
    q = j
    while q >= 2 and toks[q - 1].kind == SYMBOL and toks[q - 1].text == "." and toks[q - 2].kind == IDENT:
        q -= 2
    r = q - 1
    while r >= 0 and toks[r].kind in COMMENT_KINDS:
        r -= 1
    if r >= 0 and toks[r].kind == IDENT and toks[r].low in SIG_WORDS:
        return "sig"
    return "call"


class Frame:
    __slots__ = ("kind", "open", "content", "paren", "ctrl", "part", "closes_parent", "name", "await_of",
                 "fresh", "anon")

    def __init__(self, kind: str, open_: int, content: int, paren: int):
        self.kind = kind
        self.open = open_
        self.content = content
        self.paren = paren
        self.ctrl: list[list] = []  # [tipo, indentação do controlador, aguardando corpo]
        self.part: str | None = None
        self.closes_parent = False
        self.name = ""
        self.await_of = False
        self.fresh = True
        self.anon: dict | None = None  # método anônimo que este bloco begin..end pertence


@dataclass
class Line:
    toks: list[Tok]
    indent: int = 0
    blank_before: int = 0
    kind: str = "code"  # code | comment | directive | asm
    align: str = ""  # "" | decl | assign
    text: str = ""  # usado em linhas verbatim (asm)
    routine: bool = False  # cabeçalho de rotina com corpo
    list_item: bool = False  # item de lista uses/exports: quebras automáticas não recuam mais
    cont: bool = False  # linha de continuação de uma instrução (já recuada um nível a mais)


@dataclass
class Row:
    text: str
    indent: int
    blank_before: int = 0
    kind: str = "code"
    align: str = ""
    colon_pos: int = -1
    assign_pos: int = -1
    comment_pos: int = -1


def _case(text: str, mode: str) -> str:
    if mode == "lower":
        return text.lower()
    if mode == "upper":
        return text.upper()
    if mode == "capitalize":
        return text[:1].upper() + text[1:].lower()
    return text


class DelphiFormatter:
    def __init__(self, options: SimpleNamespace):
        self.o = options
        self._marks: set[int] = set()   # posições de '(' que devem ser expandidos (um argumento por linha)
        self._new_marks: set[int] = set()
        self._joins: set[int] = set()   # posições de '(' cujas quebras do usuário devem ser ignoradas (lista longa demais)
        self._new_joins: set[int] = set()

    # ------------------------------------------------------------------ API
    def format(self, text: str) -> str:
        if not tokenize(text):
            return ""
        self._marks = set()
        self._joins = set()
        # A renderização sabe o tamanho real das linhas: quando acha um '(' que precisa ser expandido e que não
        # fecha na própria linha (ex.: método anônimo de várias linhas), marca-o e o layout é refeito. O mesmo vale
        # para listas de parâmetros que o usuário já quebrou à mão mas que, juntas, passam da coluna máxima.
        for _ in range(8):
            self._new_marks = set()
            self._new_joins = set()
            toks = tokenize(text)
            self._apply_joins(toks)
            lines = self._layout(toks)
            self._find_joins(lines)
            self._blank_around_blocks(lines)
            rows = self._render(lines)
            if not (self._new_marks - self._marks) and not (self._new_joins - self._joins):
                break
            self._marks |= self._new_marks
            self._joins |= self._new_joins
        self._align(rows)
        return self._emit(rows)

    # ------------------------------------------------- listas longas com quebras do usuário
    def _apply_joins(self, toks: list[Tok]) -> None:
        """Ignora as quebras de linha do usuário dentro dos '(' marcados em ``_joins``."""
        if not self._joins:
            return
        stack: list[bool] = []
        inside = 0
        for t in toks:
            if inside and t.nl_before and t.kind not in COMMENT_KINDS:
                t.nl_before = 0
            if t.kind == SYMBOL:
                if t.text == "(":
                    joined = t.pos in self._joins
                    stack.append(joined)
                    inside += joined
                elif t.text == ")" and stack:
                    inside -= stack.pop()

    def _find_joins(self, lines: list[Line]) -> None:
        """Acha listas de parâmetros que o usuário quebrou em várias linhas e cujas quebras não valem.

        * Passam, juntas, da coluna máxima: o texto é reposicionado pela quebra padrão.
        * Assinaturas de método que, juntas, cabem na coluna máxima: viram uma linha só
          (``join_signature_when_fits``).

        Chamadas que cabem na linha mantêm as quebras do usuário."""
        o = self.o
        limit = o.wrap_column
        rewrap = getattr(o, "rewrap_long_user_breaks", True)
        fit = getattr(o, "join_signature_when_fits", True)
        if not (limit and o.keep_user_breaks and (rewrap or fit)):
            return
        unit = 1 if o.use_tabs else o.indent_size
        stack: list[dict] = []
        for li, ln in enumerate(lines):
            if ln.kind != "code" or ln.list_item:
                for e in stack:
                    e["bad"] = True
                continue
            for k, t in enumerate(ln.toks):
                if (t.kind in COMMENT_KINDS or (t.kind == IDENT and t.low in ("begin", "end", "asm"))
                        or (t.kind == STRING and "\n" in t.text)):   # literal de várias linhas não se reposiciona
                    for e in stack:
                        e["bad"] = True
                if t.kind != SYMBOL:
                    continue
                if t.text == "(":
                    stack.append({"tok": t, "li": li, "kind": _paren_kind(ln.toks, k), "bad": False})
                elif t.text == ")" and stack:
                    e = stack.pop()
                    if (e["li"] == li or e["bad"] or e["kind"] not in ("call", "sig")
                            or e["tok"].pos in self._joins):
                        continue
                    group = lines[e["li"]:li + 1]
                    if not all(g.kind == "code" and not g.list_item for g in group):
                        continue
                    width = group[0].indent * unit
                    prev = None
                    for g in group:
                        for x in g.toks:
                            if prev is not None and (self._need_space(prev, x) or self._merges(prev, x)):
                                width += 1
                            width += len(self._cap(x))
                            prev = x
                    if width > limit:
                        if rewrap:
                            self._new_joins.add(e["tok"].pos)
                    elif fit and e["kind"] == "sig":
                        self._new_joins.add(e["tok"].pos)

    # --------------------------------------------------------------- layout
    def _find_generics(self, toks: list[Tok]) -> None:
        n = len(toks)
        sig = [i for i, t in enumerate(toks) if t.kind not in COMMENT_KINDS]
        pos_of = {i: k for k, i in enumerate(sig)}
        for k, i in enumerate(sig):
            t = toks[i]
            if t.kind != SYMBOL or t.text != "<" or t.role or k == 0:
                continue
            p = toks[sig[k - 1]]
            if p.kind != IDENT or p.low in RESERVED:
                continue
            depth, opens, close = 0, [], None
            j = k
            while j < len(sig) and j - k < 40:
                u = toks[sig[j]]
                if u.kind == SYMBOL and u.text == "<":
                    depth += 1
                    opens.append(sig[j])
                elif u.kind == SYMBOL and u.text == ">":
                    depth -= 1
                    if depth == 0:
                        close = j
                        break
                    if depth < 0:
                        break
                elif u.kind == IDENT:
                    if u.low in GENERIC_BAD:
                        break
                elif u.kind == SYMBOL and u.text in (",", ".", ":", "^"):
                    pass
                else:
                    break
                j += 1
            if close is None:
                continue
            nxt = toks[sig[close + 1]] if close + 1 < len(sig) else None
            ok = nxt is None or nxt.text in (";", ")", "(", ".", ",", "=", ":", ">", "]", ":=", "[", "^") or (
                nxt.kind == IDENT and nxt.low in ("of", "do", "then", "read", "write", "end", "begin", "is", "as",
                                                  "default", "stored", "index", "implements"))
            if not ok:
                continue
            for oi in opens:
                toks[oi].role = "gen_open"
            toks[sig[close]].role = "gen_close"
            # fecha também os '>' internos de aninhamento
            depth = 0
            for jj in range(k, close + 1):
                u = toks[sig[jj]]
                if u.kind == SYMBOL and u.text == "<":
                    depth += 1
                elif u.kind == SYMBOL and u.text == ">":
                    u.role = "gen_close"
                    depth -= 1

    def _layout(self, toks: list[Tok]) -> list[Line]:
        o = self.o
        n = len(toks)
        self._find_generics(toks)
        sig = [i for i, t in enumerate(toks) if t.kind not in COMMENT_KINDS and t.kind != ASM]
        next_sig: dict[int, int | None] = {}
        for a, i in enumerate(sig):
            next_sig[i] = sig[a + 1] if a + 1 < len(sig) else None

        def peek(i: int) -> Tok | None:
            j = next_sig.get(i)
            return toks[j] if j is not None else None

        frames: list[Frame] = [Frame("top", 0, 0, 0)]
        lines: list[Line] = []
        cur: Line | None = None
        stmt_start = 1  # 0 não; 1 suave (após ';'); 2 rígido (após abridores); 3 sem quebra forçada
        stmt_indent = 0
        depth = 0
        prev: Tok | None = None
        class_heading: Frame | None = None
        helper_active = False
        in_header = ""  # "", "routine" ou "property"
        label_expr = False
        force_next = False
        attr_at_start = False
        class_pending: int | None = None
        directive_seen = False
        cont_lv = o.continuation_indent
        expanded_anon = getattr(o, "anonymous_method_layout", "expanded") == "expanded"
        anon_stack: list[dict] = []      # métodos anônimos abertos (cabeçalho ou corpo)
        pending_close: dict | None = None  # método anônimo que acabou de fechar com 'end'
        after_anon_comma: dict | None = None
        exp_calls = bool(getattr(o, "wrap_call_args_one_per_line", False))
        exp_sigs = bool(getattr(o, "wrap_signature_params_by_type", False))
        marks = self._marks
        exp_stack: list[dict] = []  # '(' com quebra logo depois: um argumento/grupo por linha
        gen_depth = 0

        def top() -> Frame:
            return frames[-1]

        def awaiting():
            f = frames[-1]
            if f.ctrl and f.ctrl[-1][2]:
                return f.ctrl[-1]
            return None

        def body_indent() -> int:
            f = frames[-1]
            ent = awaiting()
            if ent is not None:
                return ent[1] + 1
            if f.kind == "proc":
                return f.open
            return f.content

        def pop_sections(also_caseelse: bool = False) -> None:
            kinds = ("section", "caseelse") if also_caseelse else ("section",)
            while len(frames) > 1 and frames[-1].kind in kinds:
                frames.pop()

        ENDERS = ROUTINE_WORDS | SECTION_WORDS | UNIT_PART_WORDS | {"begin", "asm", "class", "end"}

        def comment_indent(idx: int = -1) -> int:
            f = frames[-1]
            if f.kind == "section" and idx >= 0:
                nj = idx + 1
                while nj < n and toks[nj].kind in COMMENT_KINDS:
                    nj += 1
                if nj < n and toks[nj].kind == IDENT and toks[nj].low in ENDERS:
                    k = len(frames) - 1
                    while k > 0 and frames[k].kind == "section":
                        k -= 1
                    g = frames[k]
                    return g.open if g.kind == "proc" else g.content
            if stmt_start == 0 and awaiting() is None and prev is not None:
                return stmt_indent + (cont_lv if depth > f.paren or prev.text not in (";",) else 0)
            return body_indent()

        def routine_has_body(i: int) -> bool:
            f = frames[-1]
            if f.kind in ("class", "record", "intf"):
                return False
            if f.kind == "top" and f.part == "interface":
                return False
            j, d = i, 0
            while j < n:
                t = toks[j]
                if t.kind == SYMBOL:
                    if t.text in "([":
                        d += 1
                    elif t.text in ")]":
                        d -= 1
                    elif t.text == ";" and d == 0:
                        break
                j += 1
            j += 1
            while j < n:
                t = toks[j]
                if t.kind in COMMENT_KINDS:
                    j += 1
                    continue
                if t.kind == IDENT and t.low in ROUTINE_DIRECTIVES:
                    if t.low in ("forward", "external"):
                        return False
                    d = 0
                    while j < n and not (toks[j].kind == SYMBOL and toks[j].text == ";" and d == 0):
                        if toks[j].kind == SYMBOL and toks[j].text in "([":
                            d += 1
                        elif toks[j].kind == SYMBOL and toks[j].text in ")]":
                            d -= 1
                        j += 1
                    j += 1
                    continue
                break
            return True

        def class_opener(i: int, w: str, p: Tok | None) -> str | None:
            if w == "record":
                return "record"
            if w not in ("class", "interface", "dispinterface", "object"):
                return None
            q = p
            if q is not None and q.low == "packed":
                q = q.prev
            if q is None or q.text != "=":
                return None
            if w == "object":
                return "record"
            if w == "dispinterface":
                return "intf"
            j = next_sig.get(i)
            while j is not None and toks[j].low in HEADING_SKIP:
                j = next_sig.get(j)
            if j is not None and toks[j].text == "(":
                d = 0
                while j is not None:
                    u = toks[j]
                    if u.text == "(":
                        d += 1
                    elif u.text == ")":
                        d -= 1
                        if d == 0:
                            break
                    j = next_sig.get(j)
                j = next_sig.get(j) if j is not None else None
            if j is None:
                return None
            u = toks[j]
            if u.text == ";" or u.low == "of":
                return None
            return "class" if w == "class" else "intf"

        for i, t in enumerate(toks):
            # ------------------------------------------------ comentários
            if t.kind in COMMENT_KINDS:
                directive_seen = directive_seen or t.kind == DIRECTIVE
                if t.nl_before == 0 and cur is not None:
                    cur.toks.append(t)
                    continue
                blank = min(max(t.nl_before - 1, 0), o.max_blank_lines) if lines else 0
                if t.kind == DIRECTIVE and o.directives_at_column_zero:
                    cur = Line([t], 0, blank, "directive")
                else:
                    cur = Line([t], comment_indent(i), blank, "comment")
                lines.append(cur)
                continue

            if t.kind == ASM:
                raw = t.text
                body = raw.split("\n")
                if body and body[0].strip() == "":
                    body = body[1:]
                for ln in body:
                    lines.append(Line([], 0, 0, "asm", text=ln.rstrip()))
                cur = None
                stmt_start = 0
                continue

            # ---------------------------------------------- tokens de código
            t.prev = prev
            member = prev is not None and prev.text == "." and prev.kind == SYMBOL
            w = t.low if (t.kind == IDENT and not member) else ""
            f = top()
            d0 = depth == f.paren
            force = False
            lvl: int | None = None
            cont = False
            push_ctrl_ent = None
            line_started_stmt = False

            # primeiro membro de class/record
            if class_heading is not None and f is class_heading:
                if w == "end":
                    class_heading = None
                elif d0 and not (w in HEADING_SKIP or t.text in ("(", "[") or (helper_active and t.nl_before == 0)):
                    class_heading = None
                    stmt_start = 2
                    helper_active = False

            ent = awaiting()

            # --------------------------------------------- métodos anônimos
            anon_force: int | None = None
            anon_restore: int | None = None
            anon_begin: dict | None = None
            anon_decl: dict | None = None
            if pending_close is not None:
                pc, pending_close = pending_close, None
                if expanded_anon and pc["arg"] and t.kind == SYMBOL:
                    if t.text == ")":
                        anon_force = pc["outer"]
                    elif t.text == ",":
                        after_anon_comma = pc
            elif after_anon_comma is not None:
                anon_force = after_anon_comma["outer"] + 1
                after_anon_comma = None
            if w in ("procedure", "function") and prev is not None and prev.kind == SYMBOL \
                    and prev.text in ("(", ",", ":=") and top().kind in ANON_FRAMES:
                entry = {"depth": depth, "outer": stmt_indent, "arg": prev.text != ":=", "state": "header",
                         "lvl": None, "hdr": cur.indent if cur is not None else stmt_indent}
                anon_stack.append(entry)
                if entry["arg"] and expanded_anon:
                    entry["lvl"] = anon_force = entry["hdr"] = stmt_indent + 1
            elif w in ("var", "const") and anon_stack and anon_stack[-1]["state"] in ("header", "decl") \
                    and depth == anon_stack[-1]["depth"]:
                # seção local do método anônimo: 'var' no nível do cabeçalho, declarações um nível dentro
                anon_decl = anon_stack[-1]
                anon_decl["state"] = "decl"
                anon_force = anon_decl["hdr"]
            elif w == "begin" and anon_stack and anon_stack[-1]["state"] in ("header", "decl") \
                    and depth == anon_stack[-1]["depth"]:
                anon_begin = anon_stack[-1]
                was_decl = anon_begin["state"] == "decl"
                anon_begin["state"] = "body"
                if expanded_anon or was_decl:
                    anon_force = anon_begin["hdr"]

            # ---------------------------------------------------- fechadores
            if d0 and w == "end":
                pop_sections(True)
                f = top()
                if f.kind in BLOCK_KINDS:
                    lvl = f.open
                    frames.pop()
                    if f.anon is not None:
                        anon_restore = f.anon["outer"]
                        pending_close = f.anon
                        if f.anon in anon_stack:
                            anon_stack.remove(f.anon)
                    if f.closes_parent and top().kind == "proc":
                        frames.pop()
                else:
                    lvl = f.open if f.kind in ("top", "proc") else f.content
                force = True
                stmt_start = 0
            elif d0 and w == "until" and any(x.kind == "repeat" for x in frames):
                while top().kind != "repeat":
                    frames.pop()
                f = frames.pop()
                lvl = f.open
                force = True
                stmt_start = 0
            elif d0 and w in ("finally", "except") and any(x.kind == "try" for x in frames):
                while top().kind != "try":
                    frames.pop()
                f = top()
                f.part = w
                f.ctrl.clear()
                lvl = f.open
                force = True
                stmt_start = 2
            elif d0 and w == "else":
                tgt = None
                for e in reversed(f.ctrl):
                    if e[0] == "then":
                        tgt = e
                        break
                if tgt is not None:
                    del f.ctrl[f.ctrl.index(tgt) + 1:]
                    lvl = tgt[1]
                    tgt[0], tgt[2] = "else", True
                    force = not (o.begin_style == "never" and prev is not None and prev.low == "end")
                    if o.begin_style == "preserve" and t.nl_before == 0:
                        force = False
                    stmt_start = 0
                elif f.kind == "case" or (f.kind == "try" and f.part == "except"):
                    lvl = f.content
                    force = True
                    frames.append(Frame("caseelse", lvl, lvl + 1, depth))
                    stmt_start = 2
                else:
                    lvl = body_indent()
                    force = True
                    stmt_start = 0
            elif d0 and stmt_start:
                line_started_stmt = True
                lvl = None
                if w in UNIT_PART_WORDS and f.kind in ("top", "section"):
                    pop_sections()
                    f = top()
                    f.part = w
                    f.content = 1 if w in ("initialization", "finalization") else 0
                    lvl = 0
                    stmt_start = 2
                    force = True
                elif w in SECTION_WORDS and f.kind in ("top", "proc", "section"):
                    pop_sections()
                    f = top()
                    lvl = f.open if f.kind == "proc" else f.content
                    force = True
                elif w in ROUTINE_WORDS or (w == "class" and (pk := peek(i)) is not None
                                            and pk.low in ROUTINE_WORDS | {"property"}):
                    pop_sections()
                    f = top()
                    if f.kind == "proc" and f.fresh and directive_seen:
                        frames.pop()
                        f = top()
                    if f.kind == "proc":
                        lvl = f.open + (1 if o.indent_nested_routines else 0)
                    elif f.kind in ("class", "record", "intf"):
                        lvl = f.content
                    else:
                        lvl = f.content
                    force = True
                elif w in ("begin", "asm") and f.kind == "section":
                    pop_sections()
                    f = top()
                    lvl = body_indent()
                    force = True
                elif w in VISIBILITY_WORDS and f.kind in ("class", "record", "intf"):
                    lvl = f.open + (1 if o.indent_visibility else 0)
                    f.content = f.open + (2 if o.indent_visibility else 1)
                    force = True
                elif w == "begin" and f.kind == "caseelse" and stmt_start == 2 and o.case_begin_aligned \
                        and f.fresh:
                    # 'else' + 'begin' do case: o begin fica no nível do 'else'
                    f.fresh = False
                    lvl = f.open
                    force = o.begin_style == "always" or (o.begin_style == "preserve" and t.nl_before > 0)
                else:
                    lvl = body_indent()
                    force = (stmt_start == 2 or (stmt_start == 1 and o.break_between_statements)
                             or (t.nl_before > 0 and o.keep_user_breaks))
                    if f.kind in ("section",) and f.name in ("uses", "exports") and cur is not None:
                        pass
                if lvl is None:
                    lvl = body_indent()
                if t.text == "[" and f.kind not in ("class", "record", "intf"):
                    attr_at_start = True
            else:
                # meio de instrução
                if d0 and ent is not None:
                    compound = w in ("begin", "try", "case", "repeat", "asm")
                    if ent[0] == "label" and w == "begin":
                        if o.begin_style == "always" or (o.begin_style == "preserve" and t.nl_before > 0):
                            force = True
                            lvl = ent[1] + (0 if o.case_begin_aligned else 1)
                        else:
                            force = False
                    elif compound:
                        if o.begin_style == "always" or (o.begin_style == "preserve" and t.nl_before > 0):
                            force = True
                            lvl = ent[1]
                        elif t.nl_before > 0 and w != "begin" and o.keep_user_breaks:
                            force = True
                            lvl = ent[1]
                    elif t.nl_before > 0 and o.keep_user_breaks:
                        force = True
                        lvl = ent[1] + 1
                elif t.nl_before > 0 and o.keep_user_breaks:
                    force = True
                    cont = True
                    lvl = stmt_indent
                    if f.kind == "section" and f.name in ("uses", "exports") and d0:
                        cont = False
                        lvl = f.content
                if force_next:
                    force = True
                    if lvl is None:
                        lvl = body_indent() if d0 else stmt_indent
                        cont = not d0 or f.kind not in ("section",)
                        if f.kind == "section" and f.name in ("uses", "exports"):
                            cont = False
                            lvl = f.content

            exp_force = False
            saved_stmt_indent = stmt_indent
            if exp_stack:
                while exp_stack and depth < exp_stack[-1]["depth"]:
                    exp_stack.pop()
            if exp_stack:
                ex = exp_stack[-1]
                if top() is ex["frame"] and depth >= ex["depth"]:
                    if t.kind == SYMBOL and t.text == ")" and depth == ex["depth"]:
                        force, lvl, cont, exp_force = True, ex["base"], False, True
                    elif ex["pending"] and depth == ex["depth"]:
                        ex["pending"] = False
                        force, lvl, cont, exp_force = True, ex["base"] + 1, False, True
                    elif force and cont:  # quebra do usuário no meio de um argumento
                        lvl = ex["base"] + 1

            force_next = False
            # um comentário de linha encerra a linha atual
            if not force and cur is not None and cur.toks and cur.toks[-1].kind == LINE_COMMENT:
                force = True
                if lvl is None:
                    lvl = stmt_indent
                    cont = True

            if anon_force is not None:
                force = True
                lvl = anon_force
                cont = False

            # -------------------------------------------------- emitir token
            if ent is not None and d0:
                ent[2] = False
            if (cur is None or force) or not cur.toks:
                blank = 0
                if t.nl_before > 1 and o.keep_user_breaks and lines:
                    blank = min(t.nl_before - 1, o.max_blank_lines)
                if lvl is None:
                    lvl = stmt_indent
                    cont = True
                total = lvl + (cont_lv if cont else 0)
                if cur is not None and cur.kind == "comment" and t.nl_before == 0 and not cur.toks[-1].kind == LINE_COMMENT:
                    cur.kind = "code"
                    cur.indent = total
                    cur.cont = cont
                    cur.toks.append(t)
                else:
                    cur = Line([t], total, blank, "code")
                    # linhas de continuação do cabeçalho de uma rotina com corpo contam como parte dele
                    cur.routine = in_header == "routine" and bool(lines) and lines[-1].routine
                    cur.cont = cont
                    cur.list_item = f.kind == "section" and f.name in ("uses", "exports") and d0
                    lines.append(cur)
                    if line_started_stmt or lvl is not None and not cont:
                        pass
                if not cont:
                    stmt_indent = lvl
                if line_started_stmt and f.kind in DECL_FRAMES and w not in NON_DECL_WORDS and not (
                        t.text in ("[",)):
                    cur.align = "decl"
                elif line_started_stmt and f.kind in ("begin", "try", "caseelse", "case", "repeat") and w not in RESERVED:
                    cur.align = "assign"
            else:
                cur.toks.append(t)
            if anon_restore is not None:
                stmt_indent = anon_restore
            elif exp_force and anon_force is None:
                stmt_indent = saved_stmt_indent

            # ----------------------------------------------- papéis de palavras
            if t.kind == IDENT and not member:
                if w in RESERVED:
                    t.role = "kw"
                elif w in STD_TYPES:
                    t.role = "type"
                elif w in CONSTS:
                    t.role = "const"
                elif d0 and in_header == "routine" and w in ROUTINE_DIRECTIVES and prev is not None and prev.text == ";":
                    t.role = "directive"
                elif d0 and in_header == "property" and w in PROPERTY_WORDS:
                    t.role = "directive"
                elif d0 and in_header == "routine" and w == "inline":
                    t.role = "directive"
                elif w == "on" and line_started_stmt and f.kind == "try" and f.part == "except":
                    t.role = "kw"
                elif w in VISIBILITY_WORDS and line_started_stmt and f.kind in ("class", "record", "intf"):
                    t.role = "kw"
                elif w in UNIT_PART_WORDS or (w in SECTION_WORDS):
                    t.role = "kw"

            # --------------------------------------- atualizações de estado
            if t.kind == SYMBOL and t.text == ";" and anon_stack:
                while anon_stack and anon_stack[-1]["state"] == "header" and depth <= anon_stack[-1]["depth"]:
                    anon_stack.pop()
            if t.kind == SYMBOL:
                tx = t.text
                if t.role == "gen_open":
                    gen_depth += 1
                elif t.role == "gen_close":
                    gen_depth -= 1
                elif exp_stack and tx in (",", ";"):
                    ex = exp_stack[-1]
                    if depth == ex["depth"] and gen_depth == ex["gen"] and top() is ex["frame"] and tx == ex["sep"]:
                        ex["pending"] = True
                if tx in "([":
                    depth += 1
                    if tx == "(" and (exp_calls or exp_sigs):
                        kind = _paren_kind(toks, i)
                        if (kind == "call" and exp_calls) or (kind == "sig" and exp_sigs):
                            j = i + 1
                            while j < n and toks[j].kind in COMMENT_KINDS:
                                j += 1
                            wanted = j < n and ((toks[j].nl_before > 0 and o.keep_user_breaks) or t.pos in marks)
                            if j < n and wanted and not (toks[j].kind == SYMBOL and toks[j].text == ")") \
                                    and cur is not None:
                                exp_stack.append({"depth": depth, "base": cur.indent, "frame": top(), "gen": gen_depth,
                                                  "sep": "," if kind == "call" else ";", "pending": True})
                elif tx in ")]":
                    if tx == ")" and exp_stack and depth == exp_stack[-1]["depth"] and top() is exp_stack[-1]["frame"]:
                        exp_stack.pop()
                    depth = max(depth - 1, 0)
                    if attr_at_start and tx == "]" and depth == top().paren:
                        attr_at_start = False
                        stmt_start = 3
                        in_header = ""
                elif d0 and tx == ";":
                    top().ctrl.clear()
                    label_expr = top().kind == "case"
                    stmt_start = 1
                    nxt = peek(i)
                    if in_header and nxt is not None and nxt.kind == IDENT and nxt.low in (
                            ROUTINE_DIRECTIVES | ({"default"} if in_header == "property" else set())):
                        stmt_start = 0
                    else:
                        in_header = ""
                        if top().kind == "proc":
                            top().fresh = True
                    directive_seen = False
                elif d0 and tx == ":" and label_expr and top().kind == "case":
                    top().ctrl.append(["label", stmt_indent, True])
                    label_expr = False
                    stmt_start = 0
                elif d0 and tx == "," and top().kind == "section" and top().name in ("uses", "exports") \
                        and o.uses_one_per_line:
                    force_next = True
            elif t.kind == IDENT and not member:
                f = top()
                if anon_decl is not None:
                    while top().kind == "section" and top().paren == depth and len(frames) > 1:
                        frames.pop()  # seção local anterior do mesmo método anônimo
                    sec = Frame("section", anon_decl["hdr"], anon_decl["hdr"] + 1, depth)
                    sec.name = w
                    frames.append(sec)
                    stmt_start = 2 if o.break_after_section_keyword else 3
                elif line_started_stmt and w in SECTION_WORDS and f.kind in ("top", "proc", "section") \
                        and (f.kind != "section" or True):
                    sec = Frame("section", lvl, lvl + 1, depth)
                    sec.name = w
                    # a seção começa no nível do cabeçalho (lvl é o nível da linha)
                    frames.append(sec)
                    # desligado: o primeiro item fica onde o usuário o colocou (estado 3 = só quebras do usuário)
                    stmt_start = 2 if o.break_after_section_keyword else 3
                    in_header = ""
                elif (line_started_stmt and (w in ROUTINE_WORDS or w == "class" and (pk2 := peek(i)) is not None
                                             and pk2.low in ROUTINE_WORDS | {"property"})) or (
                        class_pending is not None and w in ROUTINE_WORDS | {"property"}):
                    if w == "class":
                        stmt_start = 0
                        class_pending = lvl
                    elif w == "property":
                        in_header = "property"
                        stmt_start = 0
                        class_pending = None
                    else:
                        hl = class_pending if class_pending is not None else lvl
                        class_pending = None
                        in_header = "routine"
                        stmt_start = 0
                        if routine_has_body(i):
                            frames.append(Frame("proc", hl, hl, depth))
                            lines[-1].routine = True
                        lines[-1].align = ""
                elif line_started_stmt and w == "property":
                    in_header = "property"
                    stmt_start = 0
                elif w in UNIT_PART_WORDS and line_started_stmt:
                    stmt_start = 2
                elif w in VISIBILITY_WORDS and line_started_stmt and f.kind in ("class", "record", "intf"):
                    stmt_start = 0 if w == "strict" else 2
                elif w == "begin" and (d0 or True):
                    base = cur.indent if cur is not None else lvl or 0
                    nf = Frame("begin", base, base + 1, depth)
                    nf.anon = anon_begin
                    if top().kind == "proc" and top().fresh is not None:
                        nf.closes_parent = True
                        top().fresh = False
                    frames.append(nf)
                    stmt_start = 2
                elif w == "try" and top().kind in STMT_FRAMES:
                    base = cur.indent if cur is not None else 0
                    frames.append(Frame("try", base, base + 1, depth))
                    stmt_start = 2
                elif w == "repeat" and top().kind in STMT_FRAMES:
                    base = cur.indent if cur is not None else 0
                    frames.append(Frame("repeat", base, base + 1, depth))
                    stmt_start = 2
                elif w == "case" and top().kind in STMT_FRAMES:
                    base = cur.indent if cur is not None else 0
                    cf = Frame("case", base, base + (1 if o.indent_case_labels else 0), depth)
                    cf.await_of = True
                    frames.append(cf)
                    stmt_start = 0
                elif w == "asm" and top().kind in STMT_FRAMES + ("proc",):
                    base = cur.indent if cur is not None else 0
                    af = Frame("asm", base, base + 1, depth)
                    if top().kind == "proc":
                        af.closes_parent = True
                    frames.append(af)
                    stmt_start = 0
                elif w == "of" and d0 and top().kind == "case" and top().await_of:
                    top().await_of = False
                    stmt_start = 2
                    label_expr = True
                elif w in ("then", "do") and d0 and top().kind in STMT_FRAMES:
                    top().ctrl.append([w, stmt_indent, True])
                    stmt_start = 0
                elif w == "on" and line_started_stmt and top().kind == "try":
                    stmt_start = 0
                else:
                    k = class_opener(i, w, prev)
                    if k is not None and d0:
                        base = stmt_indent
                        cfr = Frame(k, base, base + 1, depth)
                        frames.append(cfr)
                        class_heading = cfr
                        helper_active = False
                        stmt_start = 0
                    elif w == "helper" and class_heading is not None:
                        helper_active = True
                    elif stmt_start in (1, 2, 3) and line_started_stmt:
                        stmt_start = 0
                    elif stmt_start == 1:
                        stmt_start = 0
            else:
                if stmt_start in (1, 2, 3) and line_started_stmt and not (t.kind == SYMBOL):
                    stmt_start = 0
            # tokens não-símbolo (números, strings) também encerram "início de instrução"
            if stmt_start and line_started_stmt and t.kind != SYMBOL and t.kind != IDENT:
                stmt_start = 0
            if t.kind == SYMBOL and stmt_start in (1, 2, 3) and line_started_stmt and t.text not in (";", "[", "(") :
                stmt_start = 0
            if line_started_stmt and t.kind == SYMBOL and t.text == "(" and stmt_start in (1, 2, 3):
                stmt_start = 0
            prev = t
            if t.kind != DIRECTIVE:
                directive_seen = False if t.kind != SYMBOL else directive_seen

        # blank_line_before_routine é tratado na renderização
        return lines

    # ------------------------------------------- linhas em branco ao redor de blocos
    _BLOCK_STARTERS = frozenset({"for", "while", "with", "if", "try", "case", "repeat"})
    _BLOCK_PARTS = frozenset({"begin", "end", "else", "except", "finally", "until"})

    @staticmethod
    def _first_word(ln: Line) -> str:
        if ln.kind != "code" or not ln.toks or ln.toks[0].kind != IDENT:
            return ""
        return ln.toks[0].low

    def _blank_around_blocks(self, lines: list[Line]) -> None:
        """Insere linha em branco antes/depois de blocos de várias linhas (opções do grupo 'blocos')."""
        o = self.o
        before = bool(getattr(o, "blank_line_before_blocks", False))
        after = bool(getattr(o, "blank_line_after_blocks", False))
        if not (before or after):
            return
        n = len(lines)
        for i in range(n):
            kw = self._first_word(lines[i])
            if kw not in self._BLOCK_STARTERS:
                continue
            ind = lines[i].indent
            is_case = kw == "case"
            last = i
            closes = False
            k = i + 1
            while k < n:
                ln = lines[k]
                if ln.kind == "directive":      # diretivas são transparentes
                    k += 1
                    continue
                if ln.indent > ind:
                    last = k
                elif ln.indent == ind and ln.kind == "code":
                    w = self._first_word(ln)
                    if is_case:
                        last = k
                        if w == "end":
                            closes = True
                            break
                    elif w in self._BLOCK_PARTS:
                        last = k
                        if w in ("end", "until"):
                            closes = True
                    else:
                        break
                else:
                    break
                k += 1
            if not closes:
                continue
            if before:
                p = i - 1
                while p >= 0 and lines[p].kind == "comment" and lines[p].indent == ind:
                    p -= 1
                if p >= 0 and lines[p].kind == "code" and lines[p].indent >= ind:
                    lines[p + 1].blank_before = max(lines[p + 1].blank_before, 1)
            if after:
                nxt = last + 1
                probe = nxt
                while probe < n and lines[probe].kind == "directive":
                    probe += 1
                if probe < n and lines[probe].kind in ("code", "comment") and lines[probe].indent == ind:
                    lines[nxt].blank_before = max(lines[nxt].blank_before, 1)

    # --------------------------------------------------------------- render
    def _operand_end(self, p: Tok | None) -> bool:
        if p is None:
            return False
        if p.kind in (NUMBER, STRING):
            return True
        if p.kind == IDENT:
            return p.role != "kw" or p.low in ("nil",)
        if p.kind == SYMBOL:
            return p.text in (")", "]", "^") or p.role == "gen_close"
        return False

    def _unary(self, t: Tok) -> bool:
        return t.kind == SYMBOL and t.text in ("+", "-") and not self._operand_end(t.prev)

    def _prefix_caret(self, t: Tok) -> bool:
        return t.kind == SYMBOL and t.text == "^" and not self._operand_end(t.prev)

    _merge_cache: dict = {}

    def _merges(self, a: Tok, b: Tok) -> bool:
        """True se colar a e b (sem espaço) mudaria a tokenização (ex.: '<' '>' -> '<>')."""
        key = (a.kind, a.text, b.kind, b.text)
        hit = self._merge_cache.get(key)
        if hit is None:
            if a.kind in COMMENT_KINDS or b.kind in COMMENT_KINDS:
                hit = False
            else:
                hit = len(tokenize(a.text + b.text)) != 2
            if len(self._merge_cache) < 5000:
                self._merge_cache[key] = hit
        return hit

    def _need_space(self, a: Tok, b: Tok) -> bool:
        o = self.o
        at, bt = a.text, b.text
        if a.kind == SYMBOL:
            if at in ("(", "[", "@", ".", ".."):
                return False
            if a.role == "gen_open":
                return False
            if at == "^" and self._prefix_caret(a):
                return False
            if at in ("+", "-") and self._unary(a):
                return False
            if at == ",":
                return o.space_after_comma
            if at == ":":
                return o.space_after_colon
            if at == ":=":
                return o.space_around_assign
            if at in BINARY_OPS and not a.role:
                return o.space_around_operators
        if b.kind == SYMBOL:
            if bt in (",", ";", ")", "]", ".", ".."):
                return False
            if b.role in ("gen_open", "gen_close"):
                return False
            if bt == "^":
                return self._prefix_caret(b)
            if bt == ":":
                return o.space_before_colon
            if bt == ":=":
                return o.space_around_assign
            if bt == "(":
                if a.kind == IDENT:
                    return o.space_before_paren_after_keywords and a.role == "kw" and a.low in SPACE_BEFORE_PAREN
                if a.kind == SYMBOL:
                    return not (at in (")", "]") or a.role == "gen_close")
                return a.kind != STRING
            if bt == "[":
                if a.kind == IDENT:
                    return a.role == "kw" and a.low in SPACE_BEFORE_BRACKET
                if a.kind == SYMBOL:
                    return not (at in (")", "]") or a.role == "gen_close")
                return False
            if bt in BINARY_OPS:
                if self._unary(b):
                    return True
                return o.space_around_operators
        return True

    def _cap(self, t: Tok) -> str:
        o = self.o
        r = t.role
        if t.kind != IDENT or not r:
            return t.text
        if r == "kw":
            return _case(t.text, o.keyword_case)
        if r == "directive":
            return _case(t.text, o.directive_case)
        if r == "type":
            if o.type_case == "canonical":
                return STD_TYPES.get(t.low, t.text)
            return _case(t.text, o.type_case)
        if r == "const":
            if o.constant_case == "canonical":
                return CONSTS.get(t.low, t.text)
            return _case(t.text, o.constant_case)
        return t.text

    def _render(self, lines: list[Line]) -> list[Row]:
        o = self.o
        rows: list[Row] = []
        limit = o.wrap_column
        prev_line: Line | None = None
        starts: list[int] = []      # índice, em ``rows``, da primeira linha produzida por cada Line
        for ln in lines:
            starts.append(len(rows))
            if ln.kind == "asm":
                rows.append(Row(ln.text, 0, 0, "asm"))
                prev_line = ln
                continue
            blank = ln.blank_before
            if not rows:
                blank = 0
            first = ln.toks[0] if ln.toks else None
            # linha em branco antes de rotinas com corpo
            if (o.blank_line_before_routine and ln.routine and rows
                    and prev_line is not None and prev_line.kind in ("code",) and not prev_line.routine):
                blank = max(blank, 1)
            if ln.kind in ("comment", "directive"):
                text = "".join(self._join_comment_line(ln))
                rows.append(Row(text, ln.indent, blank, ln.kind))
                prev_line = ln
                continue
            parts: list[str] = []
            cands: list[int] = []
            pos = 0
            colon_pos = assign_pos = comment_pos = -1
            d = 0
            prev_tok: Tok | None = None
            chain: list[Tok] = []
            pstack: list[dict | None] = []
            pairs: list[dict] = []
            gen = 0
            for ti, t in enumerate(ln.toks):
                if t.kind in COMMENT_KINDS:
                    if prev_tok is None:
                        sp = 0
                    elif t.kind == LINE_COMMENT or t.nl_before == 0 and t.ws_before and False:
                        sp = o.space_before_trailing_comment
                    else:
                        sp = o.space_before_trailing_comment if t.kind == LINE_COMMENT or t is ln.toks[-1] else (
                            1 if t.ws_before else 0)
                    if prev_tok is not None and prev_tok.kind not in COMMENT_KINDS and comment_pos < 0 and \
                            (t.kind == LINE_COMMENT or t is ln.toks[-1]):
                        comment_pos = pos + sp
                    s = " " * sp + t.text.rstrip()
                    parts.append(s)
                    pos += len(s)
                    prev_tok = t
                    continue
                txt = self._cap(t)
                if prev_tok is not None and prev_tok.kind in COMMENT_KINDS:
                    sp = 1 if t.ws_before else 0
                else:
                    sp = 1 if (prev_tok is not None and (self._need_space(prev_tok, t)
                                                         or self._merges(prev_tok, t))) else 0
                    if sp == 0 and prev_tok is not None and prev_tok.kind not in COMMENT_KINDS:
                        chain.append(t)
                        if len(chain) > 2 and len(tokenize("".join(x.text for x in chain))) != len(chain):
                            sp = 1
                            chain = [t]
                    else:
                        chain = [t]
                if sp:
                    parts.append(" ")
                    pos += 1
                if t.kind == SYMBOL:
                    if t.text in "([":
                        d += 1
                    elif t.text in ")]":
                        d -= 1
                    elif d == 0 and t.text == ":" and ln.align == "decl" and colon_pos < 0:
                        colon_pos = pos
                    elif d == 0 and t.text == ":=" and ln.align == "assign" and assign_pos < 0:
                        assign_pos = pos - (1 if sp else 0) if False else pos
                parts.append(txt)
                pos += len(txt)
                if t.kind == SYMBOL:
                    tx = t.text
                    if t.role == "gen_open":
                        gen += 1
                    elif t.role == "gen_close":
                        gen -= 1
                    elif tx == "(":
                        pstack.append({"kind": _paren_kind(ln.toks, ti), "lo": pos - 1, "open_end": pos, "seps": [],
                                       "gen": gen, "depth": len(pstack), "hi": None, "tpos": t.pos})
                    elif tx == "[":
                        pstack.append(None)
                    elif tx in (")", "]"):
                        if pstack:
                            pr = pstack.pop()
                            if pr is not None and tx == ")":
                                pr["hi"] = pos - 1
                                pairs.append(pr)
                    elif tx in (",", ";") and pstack and pstack[-1] is not None and gen == pstack[-1]["gen"]:
                        pr = pstack[-1]
                        if (tx == "," and pr["kind"] == "call") or (tx == ";" and pr["kind"] == "sig"):
                            pr["seps"].append(pos)
                if t.kind == SYMBOL and (t.text == "," or (
                        t.text == ";" and pstack and pstack[-1] is not None and pstack[-1]["kind"] == "sig")):
                    cands.append(pos)
                prev_tok = t
            text = "".join(parts)
            indent_chars = ln.indent * (1 if o.use_tabs else o.indent_size)
            if (limit and pstack and "\n" not in text and indent_chars + len(text) > limit and not ln.list_item
                    and not any(x.kind == DIRECTIVE for x in ln.toks)):
                for pr in pstack:  # '(' que não fecha nesta linha (ex.: método anônimo de várias linhas)
                    if pr is not None and pr["seps"] and pr["tpos"] not in self._marks and (
                            (pr["kind"] == "call" and getattr(o, "wrap_call_args_one_per_line", False))
                            or (pr["kind"] == "sig" and getattr(o, "wrap_signature_params_by_type", False))):
                        self._new_marks.add(pr["tpos"])
                        break
            plan = None
            if (limit and pairs and "\n" not in text and indent_chars + len(text) > limit and not ln.list_item
                    and (getattr(o, "wrap_call_args_one_per_line", False)
                         or getattr(o, "wrap_signature_params_by_type", False))
                    and not any(x.kind == DIRECTIVE for x in ln.toks)):
                plan = self._expand(text, pairs, cands, ln.indent, limit)
            if plan:
                for k, (ptxt, plvl) in enumerate(plan):
                    rows.append(Row(ptxt, ln.indent + plvl, blank if k == 0 else 0, "code"))
            elif limit and "\n" not in text and indent_chars + len(text) > limit and cands:
                # linhas de continuação já estão recuadas: o que sobra da quebra fica no mesmo nível (é o que a
                # formatação seguinte reconstrói a partir das quebras que acabou de receber)
                extra_lv = 0 if ln.list_item or ln.cont else o.continuation_indent
                pieces = self._wrap(text, cands, indent_chars, limit, extra_lv * (1 if o.use_tabs else o.indent_size))
                rows.append(Row(pieces[0], ln.indent, blank, "code"))
                for extra in pieces[1:]:
                    rows.append(Row(extra, ln.indent + extra_lv, 0, "code"))
            else:
                rows.append(Row(text, ln.indent, blank, "code", ln.align, colon_pos, assign_pos, comment_pos))
            prev_line = ln
        if getattr(o, "blank_lines_around_wrapped_signature", False):
            self._blank_around_signatures(lines, starts, rows)
        return rows

    # ------------------------------- linhas em branco ao redor de assinaturas quebradas
    _BODY_STARTERS = frozenset({"begin", "var", "const", "type", "label", "asm", "end", "forward"})

    def _signature_groups(self, lines: list[Line]) -> list[tuple[int, int]]:
        """Pares (primeira, última) de Lines de cada cabeçalho de rotina: de ``procedure/function/...`` até o ``;``."""
        groups: list[tuple[int, int]] = []
        n = len(lines)
        i = 0
        while i < n:
            ln = lines[i]
            w = self._first_word(ln)
            second = ln.toks[1].low if len(ln.toks) > 1 and ln.toks[1].kind == IDENT else ""
            if not (w in ROUTINE_WORDS or (w == "class" and second in ROUTINE_WORDS)):
                i += 1
                continue
            depth = 0
            j = i
            end = None
            while j < n and j - i < 60:
                lj = lines[j]
                if lj.kind != "code":
                    break
                for t in lj.toks:
                    if t.kind == SYMBOL:
                        if t.text in "([":
                            depth += 1
                        elif t.text in ")]":
                            depth = max(depth - 1, 0)
                if depth == 0 and lj.toks and lj.toks[-1].kind == SYMBOL and lj.toks[-1].text == ";":
                    end = j
                    break
                j += 1
            if end is None:
                i += 1
                continue
            groups.append((i, end))
            i = end + 1
        return groups

    def _blank_around_signatures(self, lines: list[Line], starts: list[int], rows: list[Row]) -> None:
        """Linha em branco antes e depois de cabeçalhos de rotina que ocupam mais de uma linha."""
        n = len(lines)
        for a, b in self._signature_groups(lines):
            stop = starts[b + 1] if b + 1 < n else len(rows)
            if stop - starts[a] < 2:
                continue                      # cabe em uma linha: nada a separar
            ind = lines[a].indent
            # antes: sobe pelos comentários de documentação colados na assinatura
            p = a - 1
            while p >= 0 and lines[p].kind == "comment" and lines[p].indent == ind:
                p -= 1
            if p >= 0 and lines[p].kind == "code" and lines[p].toks:
                last = lines[p].toks[-1]
                if last.kind == SYMBOL and last.text == ";":      # fim de uma instrução; 'private', 'class' etc. não têm ';'
                    r = rows[starts[p + 1]]
                    r.blank_before = max(r.blank_before, 1)
            # depois: só quando vem outro membro, nunca o corpo da rotina nem o 'end' da classe
            if any(lines[k].routine for k in range(a, b + 1)):
                continue
            q = b + 1
            while q < n and lines[q].kind == "directive":
                q += 1
            if q >= n or lines[q].kind not in ("code", "comment") or lines[q].indent < ind:
                continue
            if self._first_word(lines[q]) in self._BODY_STARTERS:
                continue
            r = rows[starts[b + 1]]
            r.blank_before = max(r.blank_before, 1)

    def _expand(self, text: str, pairs: list[dict], cands: list[int], ln_indent: int, limit: int):
        """Quebra depois do '(' e coloca um argumento (ou grupo de parâmetros) por linha, com o ')' em linha própria.

        Só age em parênteses de chamada/assinatura cuja linha passa de ``limit``; trabalha do mais externo para o
        mais interno e só desce quando o pedaço ainda não cabe. Devolve [(texto, nível)] ou None.
        """
        o = self.o
        unit = 1 if o.use_tabs else o.indent_size
        enabled = {"call": bool(getattr(o, "wrap_call_args_one_per_line", False)),
                   "sig": bool(getattr(o, "wrap_signature_params_by_type", False))}

        def usable(p: dict, s: int, e: int) -> bool:
            if p["hi"] is None or p["lo"] < s or p["hi"] >= e or not enabled.get(p["kind"], False):
                return False
            if p["kind"] == "call":
                return bool(p["seps"])
            return bool(text[p["open_end"]:p["hi"]].strip())

        pieces: list[tuple[int, int, int]] = []

        def rec(s: int, e: int, lvl: int) -> None:
            if (ln_indent + lvl) * unit + len(text[s:e].strip()) <= limit:
                pieces.append((s, e, lvl))
                return
            cand = [p for p in pairs if usable(p, s, e)]
            if not cand:
                pieces.append((s, e, lvl))
                return
            p = min(cand, key=lambda q: (q["depth"], q["lo"]))
            pieces.append((s, p["open_end"], lvl))
            bounds = [p["open_end"], *p["seps"], p["hi"]]
            for a, b in zip(bounds, bounds[1:]):
                if text[a:b].strip():
                    rec(a, b, lvl + 1)
            rec(p["hi"], e, lvl)

        rec(0, len(text), 0)
        if len(pieces) < 2:
            return None
        out: list[tuple[str, int]] = []
        for s, e, lvl in pieces:
            seg = text[s:e]
            st = s + len(seg) - len(seg.lstrip())
            en = s + len(seg.rstrip())
            piece = text[st:en]
            if not piece:
                continue
            ind = (ln_indent + lvl) * unit
            if ind + len(piece) > limit:
                rel = [c - st for c in cands if st < c < en]
                if rel:
                    sub = self._wrap(piece, rel, ind, limit, o.continuation_indent * unit)
                    out.append((sub[0], lvl))
                    out.extend((x, lvl + o.continuation_indent) for x in sub[1:])
                    continue
            out.append((piece, lvl))
        return out

    def _join_comment_line(self, ln: Line) -> list[str]:
        out = []
        for k, t in enumerate(ln.toks):
            s = t.text.rstrip()
            if k > 0:
                s = (" " if t.ws_before else "") + s
            out.append(s)
        return out

    @staticmethod
    def _wrap(text: str, cands: list[int], indent_chars: int, limit: int, cont_chars: int) -> list[str]:
        rows: list[str] = []
        start = 0
        cur_indent = indent_chars
        end_of_text = len(text.rstrip())
        while len(text) - start + cur_indent > limit:
            best = None
            for c in cands:
                if c <= start or c >= end_of_text:
                    continue
                if c - start + cur_indent <= limit:
                    best = c
            if best is None:
                later = [c for c in cands if start < c < end_of_text]
                if not later:
                    break
                best = later[0]
            rows.append(text[start:best].strip())
            start = best
            while start < len(text) and text[start] == " ":
                start += 1
            cur_indent = indent_chars + cont_chars
        rows.append(text[start:])
        return rows

    # -------------------------------------------------------------- alinhar
    def _align(self, rows: list[Row]) -> None:
        o = self.o

        def groups(marker: str, enabled: bool, align_kind: str | None):
            if not enabled:
                return
            i = 0
            n = len(rows)
            while i < n:
                r = rows[i]
                if getattr(r, marker) < 0 or (align_kind and r.align != align_kind) or r.kind != "code":
                    i += 1
                    continue
                j = i
                while (j + 1 < n and getattr(rows[j + 1], marker) >= 0 and rows[j + 1].blank_before == 0
                       and rows[j + 1].indent == r.indent and rows[j + 1].kind == "code"
                       and (not align_kind or rows[j + 1].align == align_kind)):
                    j += 1
                if j > i:
                    target = max(getattr(rows[k], marker) for k in range(i, j + 1))
                    for k in range(i, j + 1):
                        rk = rows[k]
                        p = getattr(rk, marker)
                        pad = " " * (target - p)
                        if marker == "colon_pos":
                            rk.text = rk.text[:p + 1] + pad + rk.text[p + 1:]
                        else:
                            rk.text = rk.text[:p] + pad + rk.text[p:]
                i = j + 1

        groups("colon_pos", o.align_declarations, "decl")
        # atribuições: alinhar antes de ':='
        if o.align_assignments:
            groups_assign = True
            i, n = 0, len(rows)
            while i < n:
                r = rows[i]
                if r.assign_pos < 0 or r.kind != "code":
                    i += 1
                    continue
                j = i
                while (j + 1 < n and rows[j + 1].assign_pos >= 0 and rows[j + 1].blank_before == 0
                       and rows[j + 1].indent == r.indent and rows[j + 1].kind == "code"):
                    j += 1
                if j > i:
                    target = max(rows[k].assign_pos for k in range(i, j + 1))
                    for k in range(i, j + 1):
                        rk = rows[k]
                        p = rk.assign_pos
                        # ':=' começa em p - (1 se havia espaço antes)
                        q = p - 1 if p > 0 and rk.text[p - 1] == " " else p
                        add = target - p
                        rk.text = rk.text[:q] + " " * add + rk.text[q:]
                        # comentário final: deslocar
                        if rk.comment_pos >= 0:
                            rk.comment_pos += add
                i = j + 1
        if o.align_trailing_comments:
            i, n = 0, len(rows)
            while i < n:
                r = rows[i]
                if r.comment_pos < 0 or r.kind != "code":
                    i += 1
                    continue
                j = i
                while (j + 1 < n and rows[j + 1].comment_pos >= 0 and rows[j + 1].blank_before == 0
                       and rows[j + 1].kind == "code"):
                    j += 1
                if j > i:
                    base = o.indent_size if not o.use_tabs else 1
                    target = max(rows[k].comment_pos + rows[k].indent * base for k in range(i, j + 1))
                    for k in range(i, j + 1):
                        rk = rows[k]
                        p = rk.comment_pos
                        cur_col = p + rk.indent * base
                        pad = target - cur_col
                        sp_start = p
                        while sp_start > 0 and rk.text[sp_start - 1] == " ":
                            sp_start -= 1
                        rk.text = rk.text[:sp_start] + " " * (pad + (p - sp_start)) + rk.text[p:]
                i = j + 1

    # ----------------------------------------------------------------- saída
    def _emit(self, rows: list[Row]) -> str:
        o = self.o
        unit = "\t" if o.use_tabs else " " * o.indent_size
        out: list[str] = []
        for r in rows:
            if r.kind == "asm":
                out.append(r.text)
                continue
            for _ in range(r.blank_before):
                out.append("")
            if r.kind == "directive":
                out.append(r.text.rstrip())
            else:
                out.append((unit * r.indent + r.text).rstrip() if r.text else "")
        text = "\n".join(out)
        text = text.rstrip("\n")
        if o.final_newline:
            text += "\n"
        return text


def prepare_delphi_text(text: str, options: SimpleNamespace) -> str:
    """Passo anterior à formatação (hoje: inserir begin/end quando pedido). Idempotente."""
    return add_begin_end(text, options)


def format_delphi_text(text: str, options: SimpleNamespace) -> str:
    return DelphiFormatter(options).format(prepare_delphi_text(text, options))
