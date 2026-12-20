"""Cores na linha de comando: quando aparecem, quando não, e que nunca mudam o conteúdo."""
import difflib
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from formatador import termstyle
from formatador.termstyle import Style, colorize_diff, wants_color

SRC = str(Path(__file__).resolve().parents[1] / "src")
ANSI = re.compile(r"\x1b\[[0-9;]*m")


class FakeStream:
    def __init__(self, tty):
        self._tty = tty

    def isatty(self):
        return self._tty


@pytest.fixture(autouse=True)
def console_accepts_ansi(monkeypatch):
    monkeypatch.setattr(termstyle, "_enable_windows_ansi", lambda stream: True)


# ---------------------------------------------------------------- decisão

@pytest.mark.parametrize("tty, env, mode, expected", [
    (True, {}, "auto", True),                                   # terminal comum
    (False, {}, "auto", False),                                 # redirecionado ou em pipe
    (True, {"NO_COLOR": "1"}, "auto", False),                   # no-color.org
    (True, {"NO_COLOR": ""}, "auto", True),                     # NO_COLOR vazio não conta
    (True, {"TERM": "dumb"}, "auto", False),
    (False, {"FORCE_COLOR": "1"}, "auto", True),                # CI que mostra cores
    (False, {"FORCE_COLOR": "0"}, "auto", False),
    (True, {"NO_COLOR": "1", "FORCE_COLOR": "1"}, "auto", False),  # NO_COLOR vence
    (True, {"NO_COLOR": "1"}, "always", True),                  # a opção explícita vence o ambiente
    (False, {}, "always", True),
    (True, {"FORCE_COLOR": "1"}, "never", False),
])
def test_wants_color(tty, env, mode, expected):
    assert wants_color(FakeStream(tty), mode, env) is expected


def test_console_without_ansi_support_gets_no_color(monkeypatch):
    monkeypatch.setattr(termstyle, "_enable_windows_ansi", lambda stream: False)
    assert wants_color(FakeStream(True), "auto", {}) is False


def test_stream_without_isatty_is_plain():
    assert wants_color(object(), "auto", {}) is False


def test_style_off_returns_text_untouched_and_on_wraps_it():
    assert Style(False)("texto", "red") == "texto"
    assert Style(True)("texto") == "texto"  # sem estilo pedido
    assert Style(True)("texto", "bold", "red") == "\x1b[1;31mtexto\x1b[0m"
    assert Style(True)("", "red") == ""


# ---------------------------------------------------------------- diff

OLD = "unit A;\r\nuses System.SysUtils,uTipos;\r\nfunction F(A:Integer):string;\r\nbegin\r\nx:=1;\r\nend;\r\n".splitlines(True)
NEW = ("unit A;\r\nuses\r\n  System.SysUtils, uTipos;\r\nfunction F(A: Integer): string;\r\nbegin\r\n  x := 1;\r\n"
       "end;\r\n").splitlines(True)


def _diff(old=OLD, new=NEW):
    return list(difflib.unified_diff(old, new, fromfile="a.pas", tofile="a.pas (formatado)"))


def test_diff_without_color_is_returned_as_is():
    plain = _diff()
    assert list(colorize_diff(iter(plain), Style(False))) == plain


@pytest.mark.parametrize("old, new", [
    (OLD, NEW),                                              # uma linha virou duas
    (["a:=1;\n"], ["a := 1;\n"]),                            # um para um
    (["a\n", "b\n", "c\n"], ["x\n"]),                        # só remoções e inserções sem parecença
    (["só\n"], ["só\n", "mais\n", "linhas\n"]),
    (["sem fim de linha"], ["sem fim de linha."]),           # última linha sem quebra
    ([f"v{i}:=1;\n" for i in range(150)], [f"v{i} := 1;\n" for i in range(150)]),  # bloco grande
    ([f"a{i}\n" for i in range(150)], [f"b{i}\n" for i in range(140)]),            # grande e desigual
])
def test_removing_the_colors_gives_back_the_exact_diff(old, new):
    plain = _diff(old, new)
    colored = list(colorize_diff(iter(plain), Style(True)))
    assert "".join(ANSI.sub("", c) for c in colored) == "".join(plain)
    assert len(colored) == len(plain)  # uma linha pintada para cada linha do diff


def test_colored_diff_marks_header_hunk_removed_and_added():
    out = "".join(colorize_diff(iter(_diff()), Style(True)))
    assert "\x1b[1m--- a.pas" in out and "\x1b[1m+++ a.pas" in out      # cabeçalho em negrito
    assert "\x1b[36m@@" in out                                           # trecho em ciano
    assert "\x1b[31m" in out and "\x1b[32m" in out                       # vermelho e verde presentes


def test_changed_characters_are_highlighted_inside_similar_lines():
    plain = _diff(["a:=1;\n"], ["a := 1;\n"])
    out = list(colorize_diff(iter(plain), Style(True)))
    removed = next(l for l in out if ANSI.sub("", l).startswith("-a"))
    added = next(l for l in out if ANSI.sub("", l).startswith("+a"))
    assert "\x1b[31;7m" not in removed          # nada foi removido de dentro da linha
    assert "\x1b[32;7m \x1b[0m" in added        # o espaço incluído aparece em vídeo reverso
    assert "\x1b[31;7m" not in added


def test_lines_that_are_too_different_get_only_the_base_color():
    out = list(colorize_diff(iter(_diff(["abcdefgh\n"], ["12345678\n"])), Style(True)))
    assert not any("\x1b[31;7m" in l or "\x1b[32;7m" in l for l in out)


def test_each_line_closes_its_color_before_the_line_break():
    for line in colorize_diff(iter(_diff()), Style(True)):
        body = line.rstrip("\r\n")
        assert "\x1b[" not in body or body.endswith("\x1b[0m")
        assert line[len(body):] in ("\r\n", "\n", "")


# ---------------------------------------------------------------- linha de comando

def run_cli(*args, env=None, input_bytes=None):
    base = {k: v for k, v in os.environ.items() if k not in ("NO_COLOR", "FORCE_COLOR", "TERM")}
    base.update({"PYTHONPATH": SRC, "PYTHONIOENCODING": "utf-8"})
    base.update(env or {})
    p = subprocess.run([sys.executable, "-m", "formatador", *args], input=input_bytes, capture_output=True, env=base)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


@pytest.fixture
def messy(tmp_path):
    f = tmp_path / "a.pas"
    f.write_bytes(b"begin\r\nx:=1;\r\nend.\r\n")
    return f


def test_cli_diff_in_pipe_is_plain_and_equal_to_never(messy):
    _, auto, _ = run_cli("--diff", str(messy))
    _, never, _ = run_cli("--diff", "--color=never", str(messy))
    assert "\x1b" not in auto and auto == never


def test_cli_diff_always_is_colored_and_same_text(messy):
    _, plain, _ = run_cli("--diff", "--color=never", str(messy))
    code, colored, _ = run_cli("--diff", "--color=always", str(messy))
    assert code == 0 and "\x1b[" in colored
    assert ANSI.sub("", colored) == plain


def test_cli_no_color_flag_and_environment(messy):
    assert "\x1b" not in run_cli("--diff", "--no-color", str(messy))[1]
    assert "\x1b" not in run_cli("--diff", str(messy), env={"NO_COLOR": "1", "FORCE_COLOR": "1"})[1]
    assert "\x1b[" in run_cli("--diff", str(messy), env={"FORCE_COLOR": "1"})[1]


def test_formatted_code_is_never_colored(messy):
    code, out, _ = run_cli("--color=always", "--no-config", str(messy))
    assert code == 0 and "\x1b" not in out and "x := 1;" in out
    _, out, _ = run_cli("--color=always", "delphi", "-", input_bytes=b"begin x:=1; end.")
    assert "\x1b" not in out


def test_dump_config_is_never_colored():
    _, out, _ = run_cli("--dump-config", "--color=always")
    assert "\x1b" not in out and out.lstrip().startswith("{")


def test_never_removes_color_from_both_streams(messy, tmp_path):
    code, out, err = run_cli("--check", "--color=never", str(tmp_path / "nao-existe.pas"), str(messy),
                             env={"FORCE_COLOR": "1"})
    assert out and err and "\x1b" not in out + err


def test_error_and_warning_labels_are_colored_only_when_asked(tmp_path):
    missing = str(tmp_path / "nao-existe.pas")
    _, _, plain = run_cli(missing)
    _, _, colored = run_cli(missing, "--color=always")
    assert plain.startswith("erro: ") and "\x1b" not in plain
    assert colored.startswith("\x1b[1;31merro:\x1b[0m ") and ANSI.sub("", colored) == plain


def test_check_and_write_messages(messy):
    _, plain_out, plain_err = run_cli("--check", "--no-config", str(messy))
    _, col_out, col_err = run_cli("--check", "--no-config", "--color=always", str(messy))
    assert "\x1b[33mseria alterado:\x1b[0m" in col_out
    assert ANSI.sub("", col_out) == plain_out and ANSI.sub("", col_err) == plain_err
    _, out, _ = run_cli("--write", "--no-config", "--color=always", str(messy))
    assert "\x1b[32mformatado:\x1b[0m" in out
    _, out, _ = run_cli("--write", "--no-config", "--color=always", str(messy))
    assert "\x1b[2msem alterações" in out


def test_listings_are_colored_only_on_request():
    _, plain, _ = run_cli("--list-options")
    _, colored, _ = run_cli("--list-options", "--color=always")
    assert "\x1b" not in plain and "\x1b[" in colored and ANSI.sub("", colored) == plain
