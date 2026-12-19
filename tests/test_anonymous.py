from formatador.core.config import Config
from formatador.core.engine import format_text


def fmt(src, layout="expanded", **blocks):
    cfg = Config.default()
    cfg.data["delphi"]["blocks"]["anonymous_method_layout"] = layout
    for k, v in blocks.items():
        cfg.data["delphi"]["blocks"][k] = v
    r = format_text("delphi", src, cfg)
    assert r.ok and r.warnings == [], r.warnings
    assert format_text("delphi", r.text, cfg).text == r.text  # idempotente
    return r.text


def test_argument_anonymous_method_is_expanded():
    out = fmt("begin\nMaiores := Pedidos[0].Filtrar(function(I: TItem): Boolean begin Result := I.Total > 100 end);\nend.")
    assert out == (
        "begin\n"
        "  Maiores := Pedidos[0].Filtrar(\n"
        "    function(I: TItem): Boolean\n"
        "    begin\n"
        "      Result := I.Total > 100\n"
        "    end\n"
        "  );\n"
        "end.\n")


def test_assignment_anonymous_method_begin_aligned_with_header():
    out = fmt("begin\nSomar := procedure(A: TPedido) begin Total := Total + A.Total; end;\nend.")
    assert out == ("begin\n  Somar := procedure(A: TPedido)\n  begin\n    Total := Total + A.Total;\n  end;\nend.\n")


def test_second_argument_and_multiple_anonymous_arguments():
    out = fmt("begin\nRun(['a','b'], procedure(const S: string) begin Writeln(S) end);\nend.")
    assert out == ("begin\n  Run(['a', 'b'],\n    procedure(const S: string)\n    begin\n      Writeln(S)\n    end\n  );\nend.\n")
    out = fmt("begin\nExecutar(procedure begin A end, procedure begin B end);\nend.")
    assert "    end,\n    procedure\n    begin\n      B\n    end\n  );" in out


def test_nested_anonymous_methods():
    out = fmt("begin\nTThread.Queue(nil, procedure begin Run(procedure begin Inner end); end);\nend.")
    assert out == (
        "begin\n  TThread.Queue(nil,\n    procedure\n    begin\n      Run(\n        procedure\n        begin\n"
        "          Inner\n        end\n      );\n    end\n  );\nend.\n")


def test_compact_keeps_old_layout():
    out = fmt("begin\nRun(procedure(const S: string) begin Writeln(S) end);\nend.", layout="compact")
    assert "Run(procedure(const S: string) begin\n" in out and "  end);" in out


def test_type_declarations_and_headers_are_not_treated_as_anonymous():
    src = ("type\nTCb = reference to procedure(const S: string);\nTNotify = procedure(Sender: TObject) of object;\n"
           "procedure Run(Cb: TCb);\nvar F: procedure(X: Integer);\nbegin\nCb('x');\nend;")
    out = fmt(src)
    assert "reference to procedure(const S: string);" in out
    assert "procedure(Sender: TObject) of object;" in out
    assert "var\n  F: procedure(X: Integer);" in out


def test_comment_after_end_keeps_closing_paren_on_own_line():
    out = fmt("begin\nRun(procedure begin A end // fim\n);\nend.")
    assert "end // fim\n  );" in out


def test_always_begin_end_inside_anonymous_body():
    out = fmt("begin\nRun(procedure begin if A then B; end);\nend.", always_begin_end=True)
    flat = " ".join(out.split())
    assert "if A then begin B; end;" in flat


def test_case_label_begin_on_own_line():
    src = "begin\ncase X of\n1: begin A end;\n2: B;\nelse begin C end;\nend;\nend."
    out = fmt(src)
    assert "    1:\n    begin\n      A\n    end;\n    2: B;" in out
    assert "    else\n    begin\n      C\n    end;\n  end;" in out
    # begin_style 'never' mantém na mesma linha
    cfg = Config.default()
    cfg.data["delphi"]["line_breaks"]["begin_style"] = "never"
    out2 = format_text("delphi", src, cfg).text
    assert "1: begin\n" in out2


def test_for_do_begin_always_on_new_line():
    out = fmt("begin\nfor P in Pedidos do begin Somar(P); end;\nend.")
    assert out == "begin\n  for P in Pedidos do\n  begin\n    Somar(P);\n  end;\nend.\n"


def test_dense_example_is_stable_with_both_layouts():
    from pathlib import Path
    src = (Path(__file__).resolve().parents[1] / "exemplos" / "teste_denso.pas").read_text(encoding="utf-8")
    for layout in ("expanded", "compact"):
        fmt(src, layout=layout)


def test_anonymous_method_with_local_sections():
    src = ("begin\nRegistrar(toSoma, function(const O: TOperandos): Double var V: Double; begin Result := 0; "
           "for V in O do Result := Result + V; end);\nend.")
    out = fmt(src)
    assert out == (
        "begin\n  Registrar(toSoma,\n    function(const O: TOperandos): Double\n    var\n      V: Double;\n"
        "    begin\n      Result := 0;\n      for V in O do Result := Result + V;\n    end\n  );\nend.\n")
    # atribuição: begin e var alinhados com o comando
    out = fmt("begin\nSomar := procedure(A: Integer) var T: Integer; begin T := A; end;\nend.")
    assert out == "begin\n  Somar := procedure(A: Integer)\n  var\n    T: Integer;\n  begin\n    T := A;\n  end;\nend.\n"


def test_anonymous_method_with_const_then_var_and_nesting():
    out = fmt("begin\nRun(procedure const K = 3; var X: Integer; begin X := K; Inner(procedure var Y: Integer; begin Y := 1 end) end, Fim);\nend.")
    assert "    procedure\n    const\n      K = 3;\n    var\n      X: Integer;\n    begin\n" in out
    assert "        procedure\n        var\n          Y: Integer;\n        begin\n" in out
    assert out.rstrip().endswith("    end,\n    Fim);\nend.")


def test_anonymous_local_sections_in_compact_layout():
    out = fmt("begin\nRun(procedure var X: Integer; begin X := 1 end);\nend.", layout="compact")
    assert "Run(procedure\n  var\n    X: Integer;\n  begin\n    X := 1\n  end);" in out
