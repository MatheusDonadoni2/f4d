"""Cores no terminal para a linha de comando.

Regras (as mesmas de ruff, git, cargo e do guia clig.dev):

* o resultado formatado (código na saída padrão) **nunca** é colorido; só mensagens e diffs;
* cada fluxo é decidido sozinho: ``f4d --diff > mudancas.patch`` sai sem cor, mesmo com os erros coloridos na tela;
* ``--color=never|always|auto`` manda mais que o ambiente; em ``auto`` valem ``NO_COLOR``, ``FORCE_COLOR``,
  ``TERM=dumb`` e, por fim, se o fluxo é um terminal;
* no Windows 10+, o console precisa ser avisado de que aceita sequências ANSI; se não aceitar, fica sem cor.
"""

from __future__ import annotations

import difflib
import os
import sys
from typing import Iterable, Iterator, Mapping, TextIO

_CODES = {
    "bold": "1", "dim": "2", "underline": "4", "reverse": "7",
    "red": "31", "green": "32", "yellow": "33", "blue": "34", "magenta": "35", "cyan": "36",
}
_RESET = "\x1b[0m"
_ENABLE_VIRTUAL_TERMINAL_PROCESSING = 0x0004

MODES = ("auto", "always", "never")


def _enable_windows_ansi(stream: TextIO) -> bool:
    """Liga o suporte a ANSI no console do Windows. Devolve False se não deu."""
    if os.name != "nt":
        return True
    try:
        import ctypes
        import msvcrt
        from ctypes import wintypes

        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.GetConsoleMode.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        kernel32.GetConsoleMode.restype = wintypes.BOOL
        kernel32.SetConsoleMode.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel32.SetConsoleMode.restype = wintypes.BOOL
        handle = msvcrt.get_osfhandle(stream.fileno())
        mode = wintypes.DWORD()
        if not kernel32.GetConsoleMode(handle, ctypes.byref(mode)):
            return False
        if mode.value & _ENABLE_VIRTUAL_TERMINAL_PROCESSING:
            return True
        return bool(kernel32.SetConsoleMode(handle, mode.value | _ENABLE_VIRTUAL_TERMINAL_PROCESSING))
    except Exception:  # noqa: BLE001 - qualquer falha aqui só significa "sem cor"
        return False


def wants_color(stream: TextIO, mode: str = "auto", env: Mapping[str, str] | None = None) -> bool:
    """Decide se o fluxo deve receber cores."""
    if mode == "never":
        return False
    if mode == "always":
        return True
    env = os.environ if env is None else env
    if env.get("NO_COLOR"):  # qualquer valor não vazio, conforme no-color.org
        return False
    if env.get("TERM") == "dumb":
        return False
    force = env.get("FORCE_COLOR")
    if force not in (None, "", "0"):
        return True
    isatty = getattr(stream, "isatty", None)
    if not (callable(isatty) and isatty()):
        return False
    return _enable_windows_ansi(stream)


class Style:
    """Pinta textos; com ``enabled=False`` devolve o texto sem nenhuma alteração."""

    def __init__(self, enabled: bool = False):
        self.enabled = enabled

    @classmethod
    def for_stream(cls, stream: TextIO, mode: str = "auto", env: Mapping[str, str] | None = None) -> "Style":
        return cls(wants_color(stream, mode, env))

    def __call__(self, text: str, *names: str) -> str:
        if not self.enabled or not names or not text:
            return text
        return "\x1b[" + ";".join(_CODES[n] for n in names) + "m" + text + _RESET


# ---------------------------------------------------------------- diff

def _split_eol(line: str) -> tuple[str, str]:
    body = line.rstrip("\r\n")
    return body, line[len(body):]


def _emphasize(old: str, new: str, st: Style, min_ratio: float = 0.5) -> tuple[str, str] | None:
    """Realça, em vídeo reverso, só o que mudou dentro de um par de linhas parecidas.

    Muitas mudanças deste formatador são espaços e maiúsculas, que mal se veem; o realce mostra onde foram.
    Devolve None quando as linhas são parecidas demais ou diferentes demais para o realce ajudar.
    """
    if len(old) > 1000 or len(new) > 1000:
        return None
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    if sm.ratio() < min_ratio:
        return None
    a: list[str] = []
    b: list[str] = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            a.append(st(old[i1:i2], "red"))
            b.append(st(new[j1:j2], "green"))
            continue
        if i2 > i1:
            a.append(st(old[i1:i2], "red", "reverse"))
        if j2 > j1:
            b.append(st(new[j1:j2], "green", "reverse"))
    return "".join(a), "".join(b)


def _pair_lines(old: list[str], new: list[str], st: Style) -> tuple[dict[int, str], dict[int, str]]:
    """Casa linhas removidas com as incluídas que são versões delas e devolve as duas com o realce.

    Mesmo número de linhas: casa uma a uma. Número diferente (uma linha virou várias, ou o contrário): casa em
    ordem, só as bem parecidas, olhando poucas linhas à frente para não ficar lento em blocos grandes.
    """
    marked_old: dict[int, str] = {}
    marked_new: dict[int, str] = {}
    o = [_split_eol(x)[0][1:] for x in old]
    n = [_split_eol(x)[0][1:] for x in new]
    if len(o) == len(n):
        for i in range(len(o)):
            m = _emphasize(o[i], n[i], st, 0.5)
            if m:
                marked_old[i], marked_new[i] = m
    elif len(o) <= 100 and len(n) <= 100:
        j = 0
        for i in range(len(o)):
            for k in range(j, min(len(n), j + 8)):
                m = _emphasize(o[i], n[k], st, 0.75)
                if m:
                    marked_old[i], marked_new[k] = m
                    j = k + 1
                    break
    return marked_old, marked_new


def colorize_diff(lines: Iterable[str], st: Style) -> Iterator[str]:
    """Pinta um diff unificado: cabeçalho em negrito, ``@@`` em ciano, removido em vermelho, incluído em verde."""
    if not st.enabled:
        yield from lines
        return
    pending_old: list[str] = []
    pending_new: list[str] = []

    def flush() -> Iterator[str]:
        old, new = pending_old[:], pending_new[:]
        pending_old.clear()
        pending_new.clear()
        marked_old, marked_new = _pair_lines(old, new, st) if old and new else ({}, {})
        for i, ln in enumerate(old):
            body, eol = _split_eol(ln)
            yield (st("-", "red") + marked_old[i] if i in marked_old else st(body, "red")) + eol
        for i, ln in enumerate(new):
            body, eol = _split_eol(ln)
            yield (st("+", "green") + marked_new[i] if i in marked_new else st(body, "green")) + eol

    for ln in lines:
        if ln.startswith(("--- ", "+++ ")):
            yield from flush()
            body, eol = _split_eol(ln)
            yield st(body, "bold") + eol
        elif ln.startswith("@@"):
            yield from flush()
            body, eol = _split_eol(ln)
            yield st(body, "cyan") + eol
        elif ln.startswith("-"):
            if pending_new:
                yield from flush()
            pending_old.append(ln)
        elif ln.startswith("+"):
            pending_new.append(ln)
        else:
            yield from flush()
            yield ln
    yield from flush()


def stream_style(stream: TextIO | None = None, mode: str = "auto") -> Style:
    return Style.for_stream(stream if stream is not None else sys.stdout, mode)
