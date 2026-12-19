import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text


def fmt(src, before=False, after=False, **line_breaks):
    cfg = Config.default()
    cfg.data["delphi"]["blocks"]["blank_line_before_blocks"] = before
    cfg.data["delphi"]["blocks"]["blank_line_after_blocks"] = after
    for k, v in line_breaks.items():
        cfg.data["delphi"]["line_breaks"][k] = v
    r = format_text("delphi", src, cfg)
    assert r.ok and r.warnings == [], r.warnings
    assert format_text("delphi", r.text, cfg).text == r.text  # idempotente
    return r.text


SRC = "begin\nFoo;\nfor I := 0 to 9 do\nbegin\nBar(I);\nend;\nBaz;\nend."


def test_off_by_default():
    assert "\n\n" not in fmt(SRC)


def test_before_only():
    assert fmt(SRC, before=True) == (
        "begin\n  Foo;\n\n  for I := 0 to 9 do\n  begin\n    Bar(I);\n  end;\n  Baz;\nend.\n")


def test_after_only():
    assert fmt(SRC, after=True) == (
        "begin\n  Foo;\n  for I := 0 to 9 do\n  begin\n    Bar(I);\n  end;\n\n  Baz;\nend.\n")


def test_both_without_double_blank_lines():
    out = fmt(SRC + "", before=True, after=True)
    assert "\n\n\n" not in out
    assert out.count("\n\n") == 2


def test_first_and_last_statement_of_a_block_get_no_blank_line():
    out = fmt("begin\nfor I := 0 to 9 do\nbegin\nif A then\nbegin\nX;\nend;\nend;\nend.", before=True, after=True)
    assert "\n\n" not in out


def test_single_line_statements_are_not_blocks():
    out = fmt("begin\nFoo;\nif A then Bar;\nBaz;\nend.", before=True, after=True)
    assert "\n\n" not in out
    out = fmt("begin\nFoo;\nif A then\nBar;\nBaz;\nend.", before=True, after=True)
    assert "\n\n" not in out  # corpo na linha de baixo, sem begin/end, não é bloco


def test_if_else_chain_is_one_block():
    out = fmt("begin\nFoo;\nif A then begin X end else if B then begin Y end else begin Z end;\nBar;\nend.",
              before=True, after=True)
    assert out.count("\n\n") == 2
    assert "  else if B then" in out and "\n\n  else" not in out


def test_try_case_repeat_are_blocks():
    out = fmt("begin\nA;\ntry B; finally C; end;\nD;\ncase X of 1: E; 2: F; end;\nG;\nrepeat H until I;\nJ;\nend.",
              before=True, after=True)
    assert out.count("\n\n") == 6


def test_case_with_labels_not_indented():
    cfg = Config.default()
    cfg.data["delphi"]["indentation"]["indent_case_labels"] = False
    cfg.data["delphi"]["blocks"]["blank_line_before_blocks"] = True
    cfg.data["delphi"]["blocks"]["blank_line_after_blocks"] = True
    r = format_text("delphi", "begin\nA;\ncase X of 1: E; 2: F; end;\nB;\nend.", cfg)
    assert r.ok and r.text == "begin\n  A;\n\n  case X of\n  1: E;\n  2: F;\n  end;\n\n  B;\nend.\n"


def test_comment_stays_attached_to_its_block():
    out = fmt("begin\nFoo;\n// laco principal\nfor I := 0 to 9 do begin Bar end;\nBaz;\nend.", before=True)
    assert "  Foo;\n\n  // laco principal\n  for" in out


def test_blank_line_is_added_even_if_max_blank_lines_is_zero_and_stays_stable():
    out = fmt(SRC, before=True, max_blank_lines=0)
    assert "Foo;\n\n  for" in out


def test_anonymous_method_body_gets_blank_lines_but_header_does_not():
    out = fmt("begin\nRun(procedure begin A; for I := 0 to 1 do begin B end; C end);\nend.", before=True, after=True)
    assert "      A;\n\n      for I := 0 to 1 do" in out
    assert "procedure\n    begin\n      A;" in out  # sem linha em branco entre o cabeçalho e o begin


def test_dense_example_is_stable():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "exemplos" / "teste_denso.pas").read_text(encoding="utf-8")
    out = fmt(src, before=True, after=True)
    assert "\n\n\n" not in out  # nunca duas linhas em branco seguidas
