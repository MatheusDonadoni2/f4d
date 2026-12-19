import random
from pathlib import Path

import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text
from formatador.delphi.lexer import signature, tokenize

DATA = Path(__file__).parent / "data"


def fmt(src, **overrides):
    cfg = Config.default()
    if overrides:
        cfg.apply_overrides("delphi", {k: str(v) for k, v in overrides.items()})
    r = format_text("delphi", src, cfg)
    assert r.ok, r.warnings
    return r.text


def test_basic_unit_golden():
    src = (DATA / "unit1.pas").read_text(encoding="utf-8")
    expected = (DATA / "unit1.expected.pas").read_text(encoding="utf-8")
    assert fmt(src) == expected


def test_idempotent_on_sample():
    src = (DATA / "unit1.pas").read_text(encoding="utf-8")
    once = fmt(src)
    assert fmt(once) == once


def test_if_else_and_begin_style():
    src = "procedure P;\nbegin\nif a then begin b; end else begin c; end;\nend;\n"
    assert fmt(src) == (
        "procedure P;\nbegin\n  if a then\n  begin\n    b;\n  end\n  else\n  begin\n    c;\n  end;\nend;\n")
    assert fmt(src, begin_style="never") == (
        "procedure P;\nbegin\n  if a then begin\n    b;\n  end else begin\n    c;\n  end;\nend;\n")


def test_keyword_case_option():
    assert fmt("BEGIN\nEND.", keyword_case="lower") == "begin\nend.\n"
    assert fmt("begin\nend.", keyword_case="upper") == "BEGIN\nEND.\n"
    assert fmt("begin\nend.", keyword_case="capitalize") == "Begin\nEnd.\n"


def test_tabs():
    out = fmt("begin\nFoo;\nend.", use_tabs="true")
    assert out == "begin\n\tFoo;\nend.\n"


def test_spacing_rules():
    out = fmt("begin\nx:=-1+(a*b)-Foo(-2);\nY:=a<b;\nend.")
    assert "x := -1 + (a * b) - Foo(-2);" in out
    assert "Y := a < b;" in out
    out = fmt("begin\nx:=a+b;\nend.", space_around_operators="false", space_around_assign="false")
    assert "x:=a+b;" in out


def test_generics_not_split():
    out = fmt("var\nL: TList<Integer>;\nD: TDictionary<string, TList<Integer>>;\nbegin\nif a<b then c;\nend.")
    assert "L: TList<Integer>;" in out
    assert "D: TDictionary<string, TList<Integer>>;" in out
    assert "if a < b then" in out


def test_strings_comments_untouched():
    src = "begin\nS:='it''s'#13#10+'x'; // coment  with   spaces\n{ block  comment }\n(* other *)\nend.\n"
    out = fmt(src)
    assert "'it''s'#13#10 + 'x'; // coment  with   spaces" in out
    assert "{ block  comment }" in out and "(* other *)" in out


def test_multiline_string_literal():
    src = "begin\nS := '''\n  hello\n    world\n  ''';\nend.\n"
    out = fmt(src)
    assert "'''\n  hello\n    world\n  '''" in out


def test_asm_block_verbatim():
    src = "procedure P;\nasm\n   mov eax,  1\n     ret\nend;\n"
    out = fmt(src)
    assert "   mov eax,  1\n     ret\nend;" in out


def test_nested_routines_and_class_methods():
    src = (
        "procedure Outer;\n"
        "  procedure Inner;\n  begin\n  X;\n  end;\n"
        "begin\nInner;\nend;\n")
    out = fmt(src)
    assert out == (
        "procedure Outer;\n  procedure Inner;\n  begin\n    X;\n  end;\nbegin\n  Inner;\nend;\n")


def test_case_else_and_try():
    src = "begin\ncase x of\n1: A;\nelse B;\nend;\ntry\nA;\nfinally\nB;\nend;\nend.\n"
    out = fmt(src)
    assert "  case x of\n    1: A;\n    else\n      B;\n  end;" in out
    assert "  try\n    A;\n  finally\n    B;\n  end;" in out


def test_directives_stay_at_column_zero():
    src = "begin\n  {$IFDEF X}\n  A;\n  {$ENDIF}\nend.\n"
    out = fmt(src)
    assert "\n{$IFDEF X}\n  A;\n{$ENDIF}\n" in out


def test_ifdef_alternative_headers_do_not_break_structure():
    src = (
        "implementation\n\n"
        "{$IFDEF A}\nprocedure Foo(a: Integer);\n{$ELSE}\nprocedure Foo(a: string);\n{$ENDIF}\n"
        "begin\n  Bar;\nend;\n\n"
        "procedure Next;\nbegin\n  X;\nend;\n\nend.\n")
    out = fmt(src)
    assert "procedure Next;\nbegin\n  X;\nend;\n\nend." in out


def test_wrap_column():
    src = "begin\nFoo(aaaaaaaaaa, bbbbbbbbbb, cccccccccc, dddddddddd, eeeeeeeeee);\nend.\n"
    out = fmt(src, wrap_column=40)
    assert max(len(l) for l in out.splitlines()) <= 40
    assert out.count("\n") >= 4


def test_align_declarations():
    src = "var\nA: Integer;\nLongName: string;\nB: Boolean;\n"
    out = fmt(src, align_declarations="true")
    assert "  A:        Integer;" in out and "  LongName: string;" in out and "  B:        Boolean;" in out


def test_blank_lines_limited():
    out = fmt("begin\nA;\n\n\n\n\nB;\nend.\n", max_blank_lines=1)
    assert "A;\n\n  B;" in out


def test_line_comment_never_swallows_code():
    src = "begin\nif a then // c\nbegin\nB;\nend;\nend.\n"
    out = fmt(src, begin_style="never")
    for line in out.splitlines():
        if "//" in line:
            assert line.strip().endswith("// c")


def test_unbalanced_input_does_not_crash():
    for src in ["begin begin end", "end end end", "procedure", "case x of", "try", "class", "TFoo = class",
                "var x: record a: Integer;", ") ) (", "'unterminated", "{ unterminated", "(* unterminated",
                "asm mov eax, 1", "uses", "x := ;;; ;"]:
        r = format_text("delphi", src, Config.default())
        assert r.ok, (src, r.warnings)


def test_crlf_and_encoding_roundtrip(tmp_path):
    from formatador.core.textio import decode_bytes, encode_text
    raw = "begin\r\n  x := 'ação';\r\nend.\r\n".encode("cp1252")
    src = decode_bytes(raw)
    assert src.encoding == "cp1252" and src.eol == "\r\n"
    assert "ação" in src.text
    assert encode_text(src.text, src) == raw


def test_safety_check_blocks_bad_output(monkeypatch):
    import formatador.delphi.formatter as m

    monkeypatch.setattr(m, "format_delphi_text", lambda text, opts: text.replace("a", "b"))
    r = format_text("delphi", "begin a; end.", Config.default())
    assert not r.ok and r.text == "begin a; end."


def test_truncation_fuzz_never_raises():
    src = (DATA / "unit1.pas").read_text(encoding="utf-8")
    rnd = random.Random(1234)
    toks = tokenize(src)
    for _ in range(150):
        cut = rnd.randrange(1, len(src))
        piece = src[cut:] if rnd.random() < 0.5 else src[:cut]
        r = format_text("delphi", piece, Config.default())
        assert r.ok, (piece[:80], r.warnings)
    # remove tokens aleatórios
    words = src.split(" ")
    for _ in range(60):
        w = list(words)
        for _k in range(5):
            del w[rnd.randrange(len(w))]
        r = format_text("delphi", " ".join(w), Config.default())
        assert r.ok, r.warnings
    assert toks


def test_signature_ignores_case_and_space_only():
    assert signature("Begin  X := 1 ;") == signature("begin\nx:=1;")
    assert signature("x := 'A'") != signature("x := 'a'")


def test_class_function_and_static_directive():
    src = ("type\nTFoo = class\nclass function Count: Integer; static;\nend;\n"
           "implementation\nclass function TFoo.Count: Integer;\nvar X: Integer;\nbegin\nResult:=1;\nend;\n")
    out = fmt(src)
    assert "  class function Count: Integer; static;\n" in out
    assert "class function TFoo.Count: Integer;\nvar\n  X: Integer;\nbegin\n  Result := 1;\nend;" in out


def test_formatting_never_merges_tokens():
    # espaços removidos não podem colar tokens ('< >' -> '<>', '0 . 2' -> '0.2')
    out = fmt("begin\nx := a < > b;\ny := [0 . 2];\nz := a / / b;\nend.")
    assert "<>" not in out.replace("< >", "")  # fmt() já exige tokens idênticos (checagem de segurança)


def test_dense_example_file_is_safe_and_idempotent():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "exemplos" / "teste_denso.pas").read_text(encoding="utf-8")
    r = format_text("delphi", src, Config.default())
    assert r.ok and r.warnings == [], r.warnings
    assert format_text("delphi", r.text, Config.default()).text == r.text


def test_adjacent_directives_and_uses_wrap_are_idempotent():
    src = ("unit U;\ninterface\n{$IFDEF A}{$DEFINE B}{$ENDIF}\nuses A, {$IFDEF X}Winapi.ShellAPI,{$ENDIF} " +
           ", ".join(f"Unit.Number{i}" for i in range(20)) + ";\nimplementation\nend.\n")
    r = format_text("delphi", src, Config.default())
    assert r.ok and r.warnings == [], r.warnings
    assert "{$IFDEF A}{$DEFINE B}{$ENDIF}" in r.text
