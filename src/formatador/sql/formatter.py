"""Formatador de SQL baseado em tokens, grupos de parênteses e cláusulas."""

from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

from .keywords import (
    AMBIGUOUS_TYPES, DATATYPES, FUNCTIONS, JOIN_MODIFIERS, KEYWORDS, LITERALS, NON_FUNCTION, NON_OPERAND,
    STATEMENT_STARTERS,
)
from .lexer import (
    BLOCK_COMMENT, COMMENTS, LINE_COMMENT, NUMBER, OP, PUNCT, QIDENT, STRING, VAR, WORD, Tok, tokenize,
)

NILADIC = frozenset(["CURRENT_DATE", "CURRENT_TIME", "CURRENT_TIMESTAMP", "SYSDATE", "SYSTIMESTAMP", "LOCALTIME",
                     "LOCALTIMESTAMP"])
CLAUSE_STMTS = ("SELECT", "WITH", "INSERT", "UPDATE", "DELETE", "MERGE", "VALUES", "REPLACE", "TABLE")
CONSTRAINT_WORDS = frozenset(["CONSTRAINT", "PRIMARY", "FOREIGN", "UNIQUE", "CHECK", "INDEX", "KEY", "FULLTEXT",
                              "EXCLUDE", "LIKE", "PERIOD"])
LIST_CLAUSES = ("GROUP BY", "ORDER BY", "SET", "RETURNING", "OUTPUT", "PARTITION BY")
COND_CLAUSES = ("WHERE", "HAVING", "QUALIFY")


class FlatAbort(Exception):
    pass


class Group:
    __slots__ = ("kind", "items", "open", "close")

    def __init__(self, kind: str, open_: Tok):
        self.kind = kind
        self.items: list = []
        self.open = open_
        self.close: Tok | None = None


@dataclass
class Stmt:
    items: list
    term: Tok | None = None
    trail: list = field(default_factory=list)
    batch: bool = False


@dataclass
class Seg:
    name: str
    head: list
    body: list = field(default_factory=list)


@dataclass
class Part:
    items: list
    trail: list = field(default_factory=list)


class Out:
    def __init__(self) -> None:
        self.rows: list[list] = []  # [indent, text, termina_em_comentario_de_linha]
        self.parts: list[str] | None = None
        self.indent = 0
        self.pending: int | None = None
        self.has_lc = False

    def nl(self, indent: int) -> None:
        self._flush()
        self.parts = []
        self.indent = indent
        self.pending = None
        self.has_lc = False

    def _flush(self) -> None:
        if self.parts is not None:
            txt = "".join(self.parts).rstrip()
            if txt:
                self.rows.append([self.indent, txt, self.has_lc])
        self.parts = None
        self.has_lc = False

    def blank(self, n: int = 1) -> None:
        self._flush()
        for _ in range(n):
            self.rows.append([0, "", False])

    def put(self, s: str, space: bool = False) -> None:
        if self.pending is not None:
            self.nl(self.pending)
        if self.parts is None:
            self.nl(self.indent)
        if space and self.parts:
            self.parts.append(" ")
        self.parts.append(s)

    def put_line_comment(self, s: str, space: bool, after_indent: int) -> None:
        self.put(s, space)
        self.has_lc = True
        self.pending = after_indent

    def empty_line(self) -> bool:
        return not self.parts

    def width(self) -> int:
        return len("".join(self.parts)) if self.parts else 0

    def finish(self) -> list[list]:
        self._flush()
        return self.rows


def _is_comment(it) -> bool:
    return isinstance(it, Tok) and it.kind in COMMENTS


def _is_word(it, *ups: str) -> bool:
    return isinstance(it, Tok) and it.kind == WORD and (not ups or it.up in ups)


def _is_punct(it, ch: str) -> bool:
    return isinstance(it, Tok) and it.kind == PUNCT and it.text == ch


def _sig(items: list) -> list:
    return [x for x in items if not _is_comment(x)]


def _first_word(items: list) -> str:
    for x in items:
        if _is_comment(x):
            continue
        return x.up if isinstance(x, Tok) and x.kind == WORD else ""
    return ""


def parse_groups(toks: list[Tok]) -> list:
    root: list = []
    stack: list[Group] = []
    prev_sig: Tok | None = None

    def cur() -> list:
        return stack[-1].items if stack else root

    for t in toks:
        if t.kind == PUNCT and t.text == "(":
            g = Group("paren", t)
            cur().append(g)
            stack.append(g)
        elif t.kind == PUNCT and t.text == ")":
            idx = next((k for k in range(len(stack) - 1, -1, -1) if stack[k].kind == "paren"), None)
            if idx is None:
                cur().append(t)
            else:
                del stack[idx + 1:]
                g = stack.pop()
                g.close = t
        elif t.kind == WORD and t.up == "CASE" and not (prev_sig is not None and prev_sig.kind == WORD
                                                           and prev_sig.up == "END"):
            g = Group("case", t)
            cur().append(g)
            stack.append(g)
        elif t.kind == WORD and t.up == "END" and stack and stack[-1].kind == "case":
            g = stack.pop()
            g.close = t
        else:
            cur().append(t)
        if t.kind not in COMMENTS:
            prev_sig = t
    return root


def is_subquery(g) -> bool:
    if not isinstance(g, Group) or g.kind != "paren":
        return False
    for x in g.items:
        if _is_comment(x):
            continue
        if isinstance(x, Tok):
            return x.kind == WORD and x.up in ("SELECT", "WITH", "VALUES")
        return is_subquery(x)
    return False


def split_commas(items: list) -> list[Part]:
    parts: list[Part] = [Part([])]
    for it in items:
        if _is_punct(it, ","):
            parts.append(Part([]))
        else:
            parts[-1].items.append(it)
    # comentário na mesma linha logo depois da vírgula pertence ao item anterior
    for k in range(1, len(parts)):
        p = parts[k]
        while p.items and _is_comment(p.items[0]) and p.items[0].nl_before == 0:
            parts[k - 1].trail.append(p.items.pop(0))
    return parts


class SqlFormatter:
    def __init__(self, options: SimpleNamespace):
        self.o = options
        self.out = Out()
        self.prev: Tok | None = None
        self.prev_unary = False
        self.flat_mode = False
        self._rparen = Tok(PUNCT, ")")
        self._rend = Tok(WORD, "END", up="END", role="kw")
        self._comma = Tok(PUNCT, ",")

    # ------------------------------------------------------------ API
    def format(self, text: str) -> str:
        o = self.o
        toks = tokenize(text)
        if o.remove_comments:
            toks = [t for t in toks if t.kind not in COMMENTS]
        self.classify(toks)
        items = parse_groups(toks)
        stmts = self.split_statements(items)
        unit = "\t" if o.use_tabs else " " * o.indent_size
        lines: list[str] = []
        level = 0
        dep_next = False
        prev_rows: list[list] | None = None
        prev_batch = False
        for st in stmts:
            lead, body = [], list(st.items)
            while body and _is_comment(body[0]):
                lead.append(body.pop(0))
            kind = _first_word(body)
            words = [x.up for x in _sig(body) if isinstance(x, Tok) and x.kind == WORD][:2]
            closer = kind == "END" and level > 0 and not (len(words) > 1 and words[1] in ("IF", "LOOP", "CASE", "WHILE"))
            if closer:
                level -= 1
            lv = level + (1 if dep_next and kind not in ("BEGIN",) and not closer else 0)
            if st.batch:
                lv = 0
            rows = self.render_statement(lead, body, st, lv)
            if kind == "BEGIN" and (len(words) == 1 or words[1] in ("TRY", "CATCH")) and len(_sig(body)) <= 2:
                level += 1
                dep_next = False
            elif kind in ("IF", "WHILE", "ELSE"):
                last = _sig(body)[-1] if _sig(body) else None
                dep_next = not (isinstance(last, Tok) and last.kind == WORD and last.up == "BEGIN")
            else:
                dep_next = False
            if prev_rows is not None:
                multi = len(rows) > 1 or len(prev_rows) > 1 or st.batch or prev_batch
                first_nl = st.items[0].nl_before if st.items else 0
                n = o.blank_lines_between_statements if multi else min(max(first_nl - 1, 0), o.blank_lines_between_statements)
                lines.extend([""] * n)
            for r in rows:
                if r[1] == "":
                    lines.append("")
                else:
                    lines.append(unit * r[0] + r[1])
            prev_rows = rows
            prev_batch = st.batch
        while lines and lines[0] == "":
            lines.pop(0)
        text_out = "\n".join(lines).rstrip("\n")
        if text_out and o.final_newline:
            text_out += "\n"
        return text_out

    # ------------------------------------------------------ classificação
    def classify(self, toks: list[Tok]) -> None:
        sig = [t for t in toks if t.kind not in COMMENTS]
        stack: list[str] = []
        for i, t in enumerate(sig):
            prev = sig[i - 1] if i else None
            nxt = sig[i + 1] if i + 1 < len(sig) else None
            if t.kind == PUNCT and t.text == "(":
                stack.append(prev.up if prev is not None and prev.kind == WORD else "")
                continue
            if t.kind == PUNCT and t.text == ")":
                if stack:
                    stack.pop()
                continue
            if t.kind != WORD:
                continue
            up = t.up
            if prev is not None and prev.kind == PUNCT and prev.text == ".":
                t.role = "ident"
                continue
            if prev is not None and prev.kind == OP and prev.text == "::":
                t.role = "type" if up in DATATYPES else "ident"
                continue
            ctx_cast = False
            if stack:
                top = stack[-1]
                if prev is not None and prev.kind == WORD and prev.up == "AS" and top in ("CAST", "TRY_CAST", "TRY_CONVERT"):
                    ctx_cast = True
                if prev is not None and prev.kind == PUNCT and prev.text == "(" and top in ("CONVERT", "TRY_CONVERT"):
                    ctx_cast = True
            if up in DATATYPES and (up not in AMBIGUOUS_TYPES or ctx_cast):
                t.role = "type"
                continue
            nxt_paren = nxt is not None and nxt.kind == PUNCT and nxt.text == "("
            if nxt_paren and up not in NON_FUNCTION:
                t.role = "func" if up in FUNCTIONS else ("kw" if up in KEYWORDS else "ident")
                continue
            if up in LITERALS:
                t.role = "literal"
            elif up in KEYWORDS:
                t.role = "kw"
            elif up == "KEY" and prev is not None and prev.kind == WORD and prev.up in ("PRIMARY", "FOREIGN"):
                t.role = "kw"
            elif up in NILADIC:
                t.role = "func"
            else:
                t.role = "ident"

    # --------------------------------------------------- divisão em comandos
    def split_statements(self, items: list) -> list[Stmt]:
        stmts: list[Stmt] = []
        cur: list = []

        def nonempty() -> bool:
            return any(not _is_comment(x) for x in cur)

        def flush() -> None:
            nonlocal cur
            if cur:
                stmts.append(Stmt(cur))
            cur = []

        n = len(items)
        for idx, it in enumerate(items):
            if _is_punct(it, ";"):
                stmts.append(Stmt(cur, it))
                cur = []
                continue
            if stmts and stmts[-1].term is not None and not stmts[-1].trail and not cur and _is_comment(it) \
                    and it.nl_before == 0:
                stmts[-1].trail.append(it)
                continue
            if isinstance(it, Tok) and it.kind == WORD and it.up == "GO" and self._is_go(items, idx, cur):
                flush()
                stmts.append(Stmt([it], None, batch=True))
                continue
            if isinstance(it, Tok) and it.kind == WORD and it.up in STATEMENT_STARTERS and nonempty() \
                    and it.nl_before > 0 and self._is_boundary(it, cur, items, idx):
                flush()
            cur.append(it)
        flush()
        return [s for s in stmts if s.items or s.term]

    def _is_go(self, items: list, idx: int, cur: list) -> bool:
        it = items[idx]
        nxt = items[idx + 1] if idx + 1 < len(items) else None
        alone_before = idx == 0 or it.nl_before > 0
        alone_after = nxt is None or (isinstance(nxt, (Tok, Group)) and getattr(nxt, "nl_before", 1) > 0) \
            or (isinstance(nxt, Group) and nxt.open.nl_before > 0)
        return alone_before and alone_after

    def _is_boundary(self, it: Tok, cur: list, items: list, idx: int) -> bool:
        sig = _sig(cur)
        kind = _first_word(cur)
        prev = sig[-1] if sig else None
        prev_up = prev.up if isinstance(prev, Tok) and prev.kind == WORD else ""
        up = it.up
        if up == "SELECT":
            if kind in ("INSERT", "CREATE", "ALTER", "REPLACE", "MERGE") or prev_up in (
                    "UNION", "ALL", "INTERSECT", "EXCEPT", "MINUS", "AS", "DISTINCT"):
                return False
            if kind == "WITH" and not any(_is_word(x, "SELECT", "INSERT", "UPDATE", "DELETE", "MERGE") for x in sig):
                return False
            return True
        if up in ("INSERT", "UPDATE", "DELETE", "MERGE"):
            if prev_up in ("THEN", "FOR", "DO", "KEY", "ON", "AFTER", "BEFORE", "OF", "AND", "OR", "ELSE") and not (
                    prev_up == "ELSE" and kind == "ELSE" and len(sig) == 1):
                return False
            if kind == "WITH" and not any(_is_word(x, "SELECT", "INSERT", "UPDATE", "DELETE", "MERGE") for x in sig):
                return False
            return True
        if up == "SET":
            return kind not in ("UPDATE", "ALTER", "CREATE", "MERGE", "INSERT") and prev_up not in ("DO", "UPDATE")
        if up == "WITH":
            nxt = items[idx + 1] if idx + 1 < len(items) else None
            return (isinstance(nxt, Tok) and nxt.kind == WORD
                    and nxt.up not in ("CHECK", "TIES", "ROLLUP", "CUBE", "NO", "GRANT", "ADMIN", "NOCHECK",
                                       "ENCRYPTION", "SCHEMABINDING", "RECOMPILE", "NOLOCK", "READUNCOMMITTED")
                    and kind not in ("CREATE", "ALTER"))
        if up == "FETCH":
            return kind not in ("SELECT", "WITH", "INSERT", "UPDATE", "DELETE", "MERGE", "VALUES")
        if up == "END":
            return True
        if up == "ELSE":
            return True
        return True

    # ------------------------------------------------------------ comandos
    def render_statement(self, lead: list, body: list, st: Stmt, level: int) -> list[list]:
        self.out = Out()
        self.prev = None
        self.prev_unary = False
        self.flat_mode = False
        out = self.out
        for c in lead:
            self.comment_line(c, level)
        if st.batch:
            out.nl(0)
            out.put(self.word_text(body[0]))
        elif body:
            self.stmt(body, level)
        rows = out.finish()
        if st.term is not None:
            if not rows:
                rows.append([level, ";", False])
            elif self.o.semicolon_on_new_line or rows[-1][2]:
                rows.append([level, ";", False])
            else:
                rows[-1][1] += ";"
        for c in st.trail:
            if rows and not rows[-1][2]:
                rows[-1][1] += " " + c.text.rstrip()
                rows[-1][2] = c.kind == LINE_COMMENT
            else:
                rows.append([level, c.text.rstrip(), c.kind == LINE_COMMENT])
        return rows

    def comment_line(self, c: Tok, level: int) -> None:
        self.out.nl(level)
        self.out.put(c.text.rstrip())
        if c.kind == LINE_COMMENT:
            self.out.has_lc = True

    def stmt(self, items: list, level: int) -> None:
        out = self.out
        items = list(items)
        while items and _is_comment(items[0]):
            self.comment_line(items.pop(0), level)
        if not items:
            return
        first = items[0]
        w = _first_word(items)
        if w in CLAUSE_STMTS or is_subquery(first) or (isinstance(first, Group) and first.kind == "paren"
                                                         and is_subquery(first)):
            self.clauses(items, level, w)
        elif w == "CREATE" and self._find_create_table(items) is not None:
            self.create_table(items, level)
        else:
            self.generic(items, level, w)

    # --------------------------------------------------------- cláusulas
    def split_clauses(self, items: list, stmt: str) -> list[Seg]:
        segs: list[Seg] = []
        cur: Seg | None = None
        i, n = 0, len(items)
        while i < n:
            it = items[i]
            if isinstance(it, Tok) and it.kind == WORD:
                res = self._match_clause(items, i, stmt, cur)
                if res is not None:
                    kind, consumed = res
                    if kind == "MERGE_HEADER":
                        cur.head.extend(items[i:i + consumed])
                        cur.name = cur.name + " " + " ".join(h.up for h in items[i:i + consumed] if isinstance(h, Tok))
                        i += consumed
                        continue
                    head = [x for x in items[i:i + consumed]]
                    cur = Seg(" ".join(h.up for h in head if isinstance(h, Tok)), head)
                    segs.append(cur)
                    i += consumed
                    continue
            if cur is None:
                cur = Seg("", [])
                segs.append(cur)
            cur.body.append(it)
            i += 1
        return segs

    def _next_word(self, items: list, i: int) -> str:
        for x in items[i + 1:]:
            if _is_comment(x):
                continue
            return x.up if isinstance(x, Tok) and x.kind == WORD else ""
        return ""

    def _prev_word(self, items: list, i: int) -> str:
        for x in reversed(items[:i]):
            if _is_comment(x):
                continue
            return x.up if isinstance(x, Tok) and x.kind == WORD else ""
        return ""

    def _match_clause(self, items: list, i: int, stmt: str, cur: Seg | None):
        t = items[i]
        up = t.up
        nxt = self._next_word(items, i)
        prevw = self._prev_word(items, i)
        empty = cur is not None and not _sig(cur.body)
        if up == "SELECT":
            return "CLAUSE", 1
        if up == "FROM":
            if prevw == "DISTINCT":
                return None
            if cur is not None and cur.name in ("DELETE", "DELETE TOP", "REPLACE") and empty:
                return "MERGE_HEADER", 1
            return "CLAUSE", 1
        if up in ("WHERE", "HAVING", "QUALIFY", "LIMIT", "OFFSET", "RETURNING", "WINDOW"):
            if up == "WINDOW" and stmt not in ("SELECT", "WITH"):
                return None
            return "CLAUSE", 1
        if up == "OUTPUT" and stmt in ("INSERT", "UPDATE", "DELETE", "MERGE", "WITH"):
            return "CLAUSE", 1
        if up in ("GROUP", "ORDER") and nxt == "BY":
            return "CLAUSE", 2
        if up in ("UNION", "INTERSECT", "EXCEPT", "MINUS"):
            return "CLAUSE", 2 if nxt in ("ALL", "DISTINCT") else 1
        if up == "VALUES" and prevw != "INTO" and stmt != "SELECT":
            return "CLAUSE", 1
        if up == "SET" and stmt == "UPDATE":
            return "CLAUSE", 1
        if up == "INTO":
            if cur is not None and cur.name in ("INSERT", "REPLACE", "MERGE") and empty:
                return "MERGE_HEADER", 1
            if stmt in ("SELECT", "WITH"):
                return "CLAUSE", 1
            return None
        if stmt == "MERGE" and up in ("USING", "ON", "WHEN"):
            return "CLAUSE", 1
        if up == "FOR" and nxt in ("UPDATE", "XML", "JSON", "SHARE") and stmt in ("SELECT", "WITH"):
            return "CLAUSE", 1
        if up == "OPTION" and isinstance(items[i + 1] if i + 1 < len(items) else None, Group):
            return "CLAUSE", 1
        if up == "FETCH" and stmt in ("SELECT", "WITH"):
            return "CLAUSE", 1
        if up in ("INSERT", "UPDATE", "DELETE", "MERGE", "REPLACE", "WITH") and (i == 0 or (
                stmt == "WITH" and up != "WITH" and prevw not in ("FOR", "DO", "KEY"))):
            return "CLAUSE", 1
        return None

    def clauses(self, items: list, level: int, stmt: str) -> None:
        segs = self.split_clauses(items, stmt)
        for seg in segs:
            self.out.nl(level)
            self.prev = None
            self.render_clause(seg, level, stmt)

    def head_text(self, seg: Seg) -> str:
        return " ".join(self.word_text(h) for h in seg.head if isinstance(h, Tok))

    def render_clause(self, seg: Seg, level: int, stmt: str) -> None:
        o, out = self.o, self.out
        name = seg.name.split(" ")[0] if seg.name else ""
        full = seg.name
        if not seg.head:
            self.emit_items(seg.body)
            return
        out.put(self.head_text(seg))
        self.prev = seg.head[-1] if isinstance(seg.head[-1], Tok) else None
        if full == "SELECT":
            self.render_select(seg, level)
        elif full == "FROM":
            self.render_from(seg, level)
        elif full in COND_CLAUSES or (full == "ON" and stmt == "MERGE"):
            self.emit_condition(seg.body, level, first_inline=not o.first_condition_on_new_line)
        elif full in LIST_CLAUSES:
            self.render_list_clause(seg, level)
        elif full == "VALUES":
            self.render_values(seg, level)
        elif full == "WITH":
            self.render_ctes(seg, level)
        elif full in ("INSERT INTO", "INSERT", "REPLACE INTO", "REPLACE"):
            self.render_insert_target(seg, level)
        elif full.startswith(("UNION", "INTERSECT", "EXCEPT", "MINUS")):
            self.emit_items(seg.body)
        else:
            self.emit_items(seg.body)

    # -- SELECT
    def select_modifiers(self, body: list) -> tuple[list, list]:
        mods: list = []
        i = 0
        n = len(body)
        while i < n:
            x = body[i]
            if isinstance(x, Tok) and x.kind == WORD and x.up in ("DISTINCT", "ALL", "DISTINCTROW"):
                mods.append(x)
                i += 1
                if x.up == "DISTINCT" and i < n and _is_word(body[i], "ON") and i + 1 < n and isinstance(body[i + 1], Group):
                    mods.extend([body[i], body[i + 1]])
                    i += 2
            elif isinstance(x, Tok) and x.kind == WORD and x.up == "TOP" and i + 1 < n:
                mods.extend([x, body[i + 1]])
                i += 2
                if i < n and _is_word(body[i], "PERCENT"):
                    mods.append(body[i])
                    i += 1
                if i + 1 < n and _is_word(body[i], "WITH") and _is_word(body[i + 1], "TIES"):
                    mods.extend(body[i:i + 2])
                    i += 2
            else:
                break
        return mods, body[i:]

    def render_select(self, seg: Seg, level: int) -> None:
        o, out = self.o, self.out
        mods, rest = self.select_modifiers(seg.body)
        if mods:
            self.emit_items(mods)
        parts = split_commas(rest)
        if len(parts) == 1:
            self.emit_items(parts[0].items)
            for c in parts[0].trail:
                self.emit_comment(c)
            return
        if o.select_list_layout == "compact":
            flat = self.flat_parts(parts)
            if flat is not None and out.width() + 1 + len(flat) <= o.expression_width * 2:
                out.put(flat, True)
                return
        self.emit_list(parts, level + 1, first_inline=not o.select_first_item_on_new_line)

    def flat_parts(self, parts: list[Part]) -> str | None:
        txt = []
        for k, p in enumerate(parts):
            f = self.flat(p.items)
            if f is None or p.trail:
                return None
            txt.append(f)
        return ", ".join(txt)

    def emit_list(self, parts: list[Part], level: int, first_inline: bool = False) -> None:
        o, out = self.o, self.out
        lead = o.comma_position == "leading"
        for k, p in enumerate(parts):
            if k > 0 or not first_inline:
                out.nl(level)
                self.prev = None
            if k > 0 and lead:
                out.put(",")
                self.prev = self._comma
            self.emit_items(p.items)
            if k < len(parts) - 1 and not lead:
                out.put(",")
                self.prev = self._comma
            for c in p.trail:
                self.emit_comment(c)

    # -- FROM / JOIN
    def _join_end(self, items: list, i: int) -> int | None:
        j = i
        n = len(items)
        saw = False
        while j < n and isinstance(items[j], Tok) and items[j].kind == WORD and items[j].up in JOIN_MODIFIERS:
            j += 1
            saw = True
        if j < n and isinstance(items[j], Tok) and items[j].kind == WORD and items[j].up in ("JOIN", "APPLY", "STRAIGHT_JOIN"):
            return j + 1
        return None

    def render_from(self, seg: Seg, level: int) -> None:
        o, out = self.o, self.out
        items = seg.body
        entries: list[dict] = [{"kind": "table", "items": [], "head": 0}]
        i, n = 0, len(items)
        while i < n:
            it = items[i]
            if _is_punct(it, ","):
                entries.append({"kind": "table", "items": [], "head": 0, "comma": True})
                i += 1
                continue
            if isinstance(it, Tok) and it.kind == WORD:
                j = self._join_end(items, i)
                if j is not None:
                    entries.append({"kind": "join", "items": list(items[i:j]), "head": j - i})
                    i = j
                    continue
            entries[-1]["items"].append(it)
            i += 1
        lead = o.comma_position == "leading"
        jl = level + (1 if o.indent_joins else 0)
        for k, e in enumerate(entries):
            if e["kind"] == "table":
                if k == 0:
                    self.emit_items(e["items"])
                    continue
                if lead:
                    out.nl(level + 1)
                    out.put(",")
                    self.prev = self._comma
                else:
                    out.put(",")
                    out.nl(level + 1)
                    self.prev = None
                self.emit_items(e["items"])
            else:
                out.nl(jl)
                self.prev = None
                rest = e["items"][e["head"]:]
                head = e["items"][:e["head"]]
                on_idx = next((x for x, it in enumerate(rest) if _is_word(it, "ON")), None)
                self.emit_items(head)
                if on_idx is None:
                    self.emit_items(rest)
                else:
                    self.emit_items(rest[:on_idx])
                    cond = rest[on_idx + 1:]
                    if o.on_new_line:
                        out.nl(jl + 1)
                        self.prev = None
                    out.put(self.word_text(rest[on_idx]), not o.on_new_line)
                    self.prev = rest[on_idx]
                    self.emit_condition(cond, jl + 1, first_inline=True)

    # -- condições
    def split_logical(self, items: list) -> list[tuple[Tok | None, list]]:
        terms: list[tuple[Tok | None, list]] = [(None, [])]
        between = False
        for it in items:
            if isinstance(it, Tok) and it.kind == WORD:
                if it.up == "BETWEEN":
                    between = True
                elif it.up == "AND" and between:
                    between = False
                elif it.up in ("AND", "OR") and terms[-1][1]:
                    terms.append((it, []))
                    continue
            terms[-1][1].append(it)
        return terms

    def emit_condition(self, items: list, level: int, first_inline: bool = True, indent: bool | None = None) -> None:
        o, out = self.o, self.out
        terms = self.split_logical(items)
        use_indent = o.indent_conditions if indent is None else indent
        lc = level + (1 if use_indent else 0)
        before = o.logical_operator_position == "before"
        if len(terms) == 1:
            if not first_inline:
                out.nl(lc)
                self.prev = None
            self.emit_items(terms[0][1])
            return
        for k, (conn, its) in enumerate(terms):
            if k == 0:
                if not first_inline:
                    out.nl(lc)
                    self.prev = None
                self.emit_items(its)
            elif before:
                out.nl(lc)
                self.prev = None
                self.emit_items([conn] + its)
            else:
                self.emit_items([conn])
                out.nl(lc)
                self.prev = None
                self.emit_items(its)
            if not before and k + 1 < len(terms):
                pass

    def render_list_clause(self, seg: Seg, level: int) -> None:
        o, out = self.o, self.out
        parts = split_commas(seg.body)
        if len(parts) == 1:
            self.emit_items(parts[0].items)
            return
        if o.list_clauses_one_per_line:
            self.emit_list(parts, level + 1, first_inline=False)
        else:
            for k, p in enumerate(parts):
                self.emit_items(p.items)
                if k < len(parts) - 1:
                    out.put(",")
                    self.prev = self._comma

    def render_values(self, seg: Seg, level: int) -> None:
        o, out = self.o, self.out
        parts = split_commas(seg.body)
        if len(parts) == 1:
            for it in parts[0].items:
                if isinstance(it, Group) and it.kind == "paren":
                    self.emit_paren(it, force_space=True, force_expand=o.insert_columns_one_per_line)
                else:
                    self.emit_items([it])
            return
        lead = o.comma_position == "leading"
        for k, p in enumerate(parts):
            out.nl(level + 1)
            self.prev = None
            if k > 0 and lead:
                out.put(",")
                self.prev = self._comma
            for it in p.items:
                if isinstance(it, Group) and it.kind == "paren":
                    self.emit_paren(it, force_space=(k > 0 and lead), force_expand=o.insert_columns_one_per_line)
                else:
                    self.emit_items([it])
            if k < len(parts) - 1 and not lead:
                out.put(",")

    def render_ctes(self, seg: Seg, level: int) -> None:
        o, out = self.o, self.out
        parts = split_commas(seg.body)
        lead = o.comma_position == "leading"
        for k, p in enumerate(parts):
            if k > 0:
                if lead:
                    out.nl(level)
                    out.put(",")
                    self.prev = self._comma
                else:
                    out.put(",")
                    out.nl(level)
                    self.prev = None
            self.emit_items(p.items)
            for c in p.trail:
                self.emit_comment(c)

    def render_insert_target(self, seg: Seg, level: int) -> None:
        o = self.o
        for it in seg.body:
            if isinstance(it, Group) and it.kind == "paren" and not is_subquery(it):
                self.emit_paren(it, force_space=True, force_expand=o.insert_columns_one_per_line)
            else:
                self.emit_items([it])

    # ----------------------------------------------------------- CREATE TABLE
    def _find_create_table(self, items: list) -> int | None:
        seen_table = False
        for k, it in enumerate(items):
            if _is_word(it, "TABLE"):
                seen_table = True
            elif seen_table and isinstance(it, Group) and it.kind == "paren":
                return None if is_subquery(it) else k
            elif _is_word(it, "AS") and seen_table:
                return None
        return None

    def create_table(self, items: list, level: int) -> None:
        o, out = self.o, self.out
        gi = self._find_create_table(items)
        grp: Group = items[gi]
        out.nl(level)
        self.prev = None
        self.emit_items(items[:gi])
        parts = split_commas(grp.items)
        if not o.create_table_one_column_per_line:
            flat = self.flat_parts(parts)
            if flat is not None and grp.close is not None and out.width() + len(flat) + 3 <= o.expression_width * 2:
                out.put("(" + flat + ")", True)
                self.prev = self._rparen
                self.emit_items(items[gi + 1:])
                return
        out.put("(", True)
        defs = []
        for p in parts:
            sig = _sig(p.items)
            name = sig[0] if sig else None
            is_col = (isinstance(name, Tok) and name.kind in (WORD, QIDENT, VAR)
                      and not (name.kind == WORD and name.up in CONSTRAINT_WORDS))
            defs.append((p, is_col))
        width = 0
        if o.align_column_definitions:
            for p, is_col in defs:
                if is_col:
                    width = max(width, len(self.word_text(_sig(p.items)[0])))
        lead = o.comma_position == "leading"
        for k, (p, is_col) in enumerate(defs):
            out.nl(level + 1)
            self.prev = None
            if k > 0 and lead:
                out.put(",")
                self.prev = self._comma
            if is_col:
                sig = _sig(p.items)
                name = sig[0]
                idx = p.items.index(name)
                self.emit_items(p.items[:idx + 1])
                rest = p.items[idx + 1:]
                if rest and isinstance(rest[0], Tok) and rest[0].kind == WORD and rest[0].up in DATATYPES:
                    rest[0].role = "type"
                if o.align_column_definitions and rest:
                    pad = width - len(self.word_text(name)) + 1
                    out.put(" " * pad)
                    self.prev = None
                self.emit_items(rest)
            else:
                self.emit_items(p.items)
            if k < len(defs) - 1 and not lead:
                out.put(",")
                self.prev = self._comma
            for c in p.trail:
                self.emit_comment(c)
        if grp.close is not None:
            out.nl(level)
            out.put(")")
        self.prev = self._rparen
        self.emit_items(items[gi + 1:])

    # ----------------------------------------------------------------- genérico
    def generic(self, items: list, level: int, w: str) -> None:
        out = self.out
        out.nl(level)
        self.prev = None
        if w == "DECLARE":
            for k, it in enumerate(items):
                if isinstance(it, Tok) and it.kind == VAR and k + 1 < len(items):
                    nx = items[k + 1]
                    if isinstance(nx, Tok) and nx.kind == WORD and nx.up in DATATYPES:
                        nx.role = "type"
        idx = None
        for k, it in enumerate(items):
            if _is_word(it, "AS") and k + 1 < len(items) and _is_word(items[k + 1], "SELECT", "WITH") \
                    and _first_word(items) in ("CREATE", "ALTER"):
                idx = k
                break
        if idx is not None:
            self.emit_items(items[:idx + 1])
            self.stmt(items[idx + 1:], level)
        else:
            self.emit_items(items)

    # ------------------------------------------------------------- emissão
    def word_text(self, t: Tok) -> str:
        o = self.o
        if t.kind != WORD:
            return t.text
        r = t.role
        mode = {"kw": o.keyword_case, "func": o.function_case, "type": o.datatype_case,
                "literal": o.literal_case, "ident": o.identifier_case}.get(r, "preserve")
        if mode == "upper":
            return t.text.upper()
        if mode == "lower":
            return t.text.lower()
        if mode == "capitalize":
            return t.text[:1].upper() + t.text[1:].lower()
        return t.text

    def _operand_end(self, p: Tok | None) -> bool:
        if p is None:
            return False
        if p.kind in (NUMBER, STRING, QIDENT, VAR):
            return True
        if p.kind == WORD:
            return p.up not in NON_OPERAND
        if p.kind == PUNCT:
            return p.text == ")"
        return False

    def _need_space(self, a: Tok | None, b: Tok) -> bool:
        o = self.o
        if a is None:
            return False
        at, bt = a.text, b.text
        if b.kind == PUNCT and bt in (",", ";", ")", "."):
            return False
        if a.kind == PUNCT and at in ("(", "."):
            return False
        if a.kind == OP and at == "::" or b.kind == OP and bt == "::":
            return False
        if b.kind == OP and bt in ("[", "]") or a.kind == OP and at in ("["):
            return False
        if b.kind == PUNCT and bt == "(":
            return self._paren_space(a)
        if a.kind == OP and at in ("+", "-", "~") and self.prev_unary:
            return False
        if b.kind == OP and bt not in ("*",):
            if o.dense_operators and bt not in ("+", "-") or (o.dense_operators and self._operand_end(a)):
                return False
            return True
        if a.kind == OP and at not in ("*",) and o.dense_operators:
            return False
        return True

    def _paren_space(self, a: Tok | None) -> bool:
        o = self.o
        if a is None:
            return False
        if a is self._rparen:
            return True
        if a.kind == PUNCT:
            return a.text == ","
        if a.kind == WORD:
            if a.role in ("func", "ident", "type"):
                return o.space_before_function_paren
            return True
        if a.kind in (QIDENT, VAR):
            return o.space_before_function_paren
        return True

    _merge_cache: dict = {}

    def _merges(self, a: Tok | None, b: Tok) -> bool:
        if a is None or a is self._rparen or a is self._rend or a.kind in COMMENTS:
            return False
        key = (a.text, b.text)
        hit = self._merge_cache.get(key)
        if hit is None:
            hit = len(tokenize(a.text + b.text)) != 2
            if len(self._merge_cache) < 5000:
                self._merge_cache[key] = hit
        return hit

    def emit_tok(self, t: Tok) -> None:
        out = self.out
        sp = self._need_space(self.prev, t) or self._merges(self.prev, t)
        out.put(self.word_text(t), sp)
        unary = t.kind == OP and t.text in ("+", "-", "~") and not self._operand_end(self.prev)
        self.prev_unary = unary
        self.prev = t

    def emit_comment(self, c: Tok) -> None:
        out = self.out
        if self.flat_mode:
            if c.kind == LINE_COMMENT or "\n" in c.text:
                raise FlatAbort()
            out.put(c.text, bool(out.parts) and c.ws_before)
            return
        base = out.indent
        if c.nl_before > 0 and not out.empty_line():
            out.nl(base)
            sp = False
        else:
            sp = not out.empty_line()
        if c.kind == LINE_COMMENT:
            out.put_line_comment(c.text.rstrip(), sp, base + (0 if c.nl_before > 0 else 1))
        else:
            out.put(c.text, sp)
            if c.nl_before > 0 and "\n" not in c.text:
                pass

    def emit_items(self, items: list) -> None:
        for it in items:
            if isinstance(it, Tok):
                if it.kind in COMMENTS:
                    self.emit_comment(it)
                else:
                    self.emit_tok(it)
            elif it.kind == "paren":
                self.emit_paren(it)
            else:
                self.emit_case(it)

    # -- plano (uma linha)
    def flat(self, items: list) -> str | None:
        saved = (self.out, self.prev, self.flat_mode, self.prev_unary)
        self.out = Out()
        self.flat_mode = True
        self.prev = None
        try:
            self.emit_items(items)
            rows = self.out.finish()
            if len(rows) != 1:
                return None
            return rows[0][1]
        except FlatAbort:
            return None
        finally:
            self.out, self.prev, self.flat_mode, self.prev_unary = saved

    def emit_paren(self, g: Group, force_space: bool | None = None, force_expand: bool = False) -> None:
        o, out = self.o, self.out
        sp = self._paren_space(self.prev) if force_space is None else (force_space or self._paren_space(self.prev))
        pad = " " if o.space_inside_parentheses else ""
        if self.flat_mode:
            if is_subquery(g):
                raise FlatAbort()
            out.put("(" + pad, sp)
            self.prev = None
            self.emit_items(g.items)
            if g.close is not None:
                out.put(pad + ")")
            self.prev = self._rparen
            return
        if is_subquery(g):
            base = out.indent
            out.put("(", sp)
            out.nl(base + 1)
            self.prev = None
            self.stmt(g.items, base + 1)
            if g.close is not None:
                if o.closing_paren_new_line:
                    out.nl(base)
                out.put(")")
            self.prev = self._rparen
            return
        flat = None if (force_expand or g.close is None) else self.flat(g.items)
        if flat is not None and len(flat) + 2 <= o.expression_width:
            out.put("(" + pad + flat + pad + ")", sp)
            self.prev = self._rparen
            return
        if flat is not None and not _sig(g.items):
            out.put("()", sp)
            self.prev = self._rparen
            return
        parts = split_commas(g.items)
        base = out.indent
        out.put("(", sp)
        out.nl(base + 1)
        self.prev = None
        if len(parts) > 1:
            self.emit_list(parts, base + 1, first_inline=True)
        elif len(self.split_logical(g.items)) > 1:
            self.emit_condition(g.items, base + 1, first_inline=True, indent=False)
        else:
            self.emit_items(g.items)
        if g.close is not None:
            out.nl(base)
            out.put(")")
        self.prev = self._rparen

    def emit_case(self, g: Group) -> None:
        o, out = self.o, self.out
        sp = self._need_space(self.prev, g.open)
        inline = self.flat_mode or o.case_layout == "inline"
        if not inline and o.case_layout == "auto":
            f = self.flat([g])
            inline = f is not None and len(f) <= o.expression_width
        if inline:
            out.put(self.word_text(g.open), sp)
            self.prev = g.open
            self.emit_items(g.items)
            if g.close is not None:
                out.put(self.word_text(g.close), self._need_space(self.prev, g.close))
            self.prev = self._rend
            return
        base = out.indent
        out.put(self.word_text(g.open), sp)
        self.prev = g.open
        branches: list[list] = [[]]
        for it in g.items:
            if isinstance(it, Tok) and it.kind == WORD and it.up in ("WHEN", "ELSE") and branches[-1] is not None \
                    and (len(branches) > 1 or branches[0] != [] or True):
                branches.append([it])
            else:
                branches[-1].append(it)
        operand = branches[0]
        if operand:
            self.emit_items(operand)
        for br in branches[1:]:
            out.nl(base + 1)
            self.prev = None
            self.emit_items(br)
        out.nl(base)
        if g.close is not None:
            out.put(self.word_text(g.close))
        self.prev = self._rend


def format_sql_text(text: str, options: SimpleNamespace) -> str:
    return SqlFormatter(options).format(text)
