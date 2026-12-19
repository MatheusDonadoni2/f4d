import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text


def fmt(src, ctrl=True, case=False):
    cfg = Config.default()
    cfg.data["delphi"]["blocks"]["always_begin_end"] = ctrl
    cfg.data["delphi"]["blocks"]["begin_end_case_branches"] = case
    r = format_text("delphi", src, cfg)
    assert r.ok and r.warnings == [], r.warnings
    assert format_text("delphi", r.text, cfg).text == r.text  # idempotente
    return r.text


def test_off_by_default_changes_nothing():
    src = "begin\nif A then Foo;\nend.\n"
    assert format_text("delphi", src, Config.default()).text == "begin\n  if A then Foo;\nend.\n"


def test_if_else_for_while_with():
    out = fmt("begin if A then Foo else Bar; for I := 0 to 9 do X(I); while B do Y; with Q do Z; end.")
    assert out.count("begin") == 6
    for body in ("Foo;", "Bar;", "X(I);", "Y;", "Z;"):
        i = out.index(body)
        assert out[:i].rstrip().endswith("begin"), body


def test_else_if_chain_is_kept_and_existing_blocks_untouched():
    out = fmt("begin if A then Foo else if B then Bar else Baz; if C then begin Q end; end.")
    assert "else if B then" in out
    assert out.count("begin") == 1 + 3 + 1  # raiz + Foo/Bar/Baz + o begin que já existia
    assert "begin\n    Q\n  end" in out  # o bloco existente não ganhou ';' nem begin extra


def test_dangling_else_stays_with_inner_if():
    out = fmt("begin if A then if B then X else Y; end.")
    flat = " ".join(out.split())
    assert flat == "begin if A then begin if B then begin X; end else begin Y; end; end; end."


def test_on_do_in_except_and_case_branches_option():
    src = "begin try Foo; except on E: Exception do Log(E); end; case X of 1: A; 2: B; else C; end; end."
    no_case = fmt(src, case=False)
    flat_no_case = " ".join(no_case.split())
    assert "on E: Exception do begin Log(E); end;" in flat_no_case
    assert "1: A;" in no_case
    with_case = fmt(src, case=True)
    flat_case = " ".join(with_case.split())
    assert "1: A;" not in flat_case and "1: begin A; end;" in flat_case
    only_case = fmt(src, ctrl=False, case=True)
    assert "Log(E);" in only_case and "do Log(E)" in only_case  # on..do não muda


def test_nested_anonymous_method_and_empty_body():
    out = fmt("begin Run(procedure begin if A then B; end); if A then ; end.")
    assert "if A then;" in out
    flat = " ".join(out.split())
    assert "if A then begin B; end;" in flat


def test_compiler_directives_inside_body_are_left_alone():
    src = "begin\nif A then\n{$IFDEF X}\nFoo\n{$ELSE}\nBar\n{$ENDIF};\nend."
    out = fmt(src)
    assert "begin\n    Foo" not in out and out.count("begin") == 1


def test_never_loses_or_reorders_original_tokens():
    # remover o que foi inserido deve devolver exatamente os tokens originais
    from formatador.delphi.blocks import add_begin_end
    from formatador.delphi.lexer import signature
    cfg = Config.default()
    cfg.data["delphi"]["blocks"]["always_begin_end"] = True
    cfg.data["delphi"]["blocks"]["begin_end_case_branches"] = True
    src = ("begin if A then Foo(1, 2) else if B then Bar else Baz; for I := 1 to 3 do if I = 2 then Continue; "
           "case X of 1: A; 2: if B then C; end; end.")
    new = add_begin_end(src, cfg.options("delphi"))
    sig_new = signature(new)
    sig_old = signature(src)
    it = iter(sig_new)
    assert all(any(tok == cand for cand in it) for tok in sig_old)  # os originais seguem na mesma ordem
    assert len(sig_new) > len(sig_old)


@pytest.mark.parametrize("src", ["begin if", "begin if A then", "if A then begin", "case x of", "begin try if A then",
                                 "begin for i := 0 do", "on E: Exception do", "begin else else end", "begin until end"])
def test_incomplete_code_does_not_crash(src):
    cfg = Config.default()
    cfg.data["delphi"]["blocks"]["always_begin_end"] = True
    cfg.data["delphi"]["blocks"]["begin_end_case_branches"] = True
    assert format_text("delphi", src, cfg).ok


def test_fuzz_truncations_never_fail():
    import random
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "exemplos" / "teste_denso.pas").read_text(encoding="utf-8")
    cfg = Config.default()
    cfg.data["delphi"]["blocks"]["always_begin_end"] = True
    cfg.data["delphi"]["blocks"]["begin_end_case_branches"] = True
    rnd = random.Random(5)
    for _ in range(60):
        cut = rnd.randrange(1, len(src))
        piece = src[:cut] if rnd.random() < 0.5 else src[cut:]
        r = format_text("delphi", piece, cfg)
        assert r.ok, (piece[-60:], r.warnings)


def test_dense_example_with_option_is_safe_and_idempotent():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "exemplos" / "teste_denso.pas").read_text(encoding="utf-8")
    out = fmt(src, case=True)
    assert out.count("begin") > src.lower().count("begin")
