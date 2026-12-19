from formatador.core.config import Config
from formatador.core.engine import format_text

SRC = """procedure P;
begin
case ATipo of
0: begin ADesc := 0; end;
1, 2: begin ADesc := AValor * TAXAS[ATipo]; end;
3..5: begin ADesc := AValor * TAXAS[3]; if ADesc > 1000 then begin ADesc := 1000; end; end;
else begin Result := FALSE; goto Fim; end;
end;
end;
"""


def run(src=SRC, **opts):
    c = Config.default()
    d = c.data["delphi"]
    d["indentation"]["use_tabs"] = True
    d["blocks"]["blank_line_before_blocks"] = True
    for k, v in opts.items():
        for g in d.values():
            if k in g:
                g[k] = v
    r = format_text("delphi", src, c)
    assert r.ok and r.warnings == [], r.warnings
    assert format_text("delphi", r.text, c).text == r.text  # idempotente
    return r.text


MODEL = (
    "procedure P;\nbegin\n"
    "\tcase ATipo of\n"
    "\t\t0:\n\t\tbegin\n\t\t\tADesc := 0;\n\t\tend;\n"
    "\t\t1, 2:\n\t\tbegin\n\t\t\tADesc := AValor * TAXAS[ATipo];\n\t\tend;\n"
    "\t\t3..5:\n\t\tbegin\n\t\t\tADesc := AValor * TAXAS[3];\n\n"
    "\t\t\tif ADesc > 1000 then\n\t\t\tbegin\n\t\t\t\tADesc := 1000;\n\t\t\tend;\n\t\tend;\n"
    "\t\telse\n\t\tbegin\n\t\t\tResult := False;\n\t\t\tgoto Fim;\n\t\tend;\n"
    "\tend;\nend;\n")


def test_case_matches_requested_model():
    assert run() == MODEL


def test_option_off_indents_begin_inside_label():
    out = run(case_begin_aligned=False)
    assert "\t\t0:\n\t\t\tbegin\n\t\t\t\tADesc := 0;\n\t\t\tend;" in out
    assert "\t\telse\n\t\t\tbegin\n" in out


def test_begin_style_never_keeps_begin_on_the_label_line():
    out = run(begin_style="never")
    assert "\t\t0: begin\n\t\t\tADesc := 0;\n\t\tend;" in out
    assert "\t\telse begin\n\t\t\tResult" in out


def test_labels_not_indented_still_align_begin():
    out = run(indent_case_labels=False)
    assert "\tcase ATipo of\n\t0:\n\tbegin\n\t\tADesc := 0;\n\tend;" in out
    assert "\telse\n\tbegin\n" in out


def test_else_with_plain_statements_and_except_else():
    out = run("begin\ncase X of 1: A; else B; C; end;\nend.")
    assert "\t\telse\n\t\t\tB;\n\t\t\tC;\n" in out
    out = run("begin\ntry A; except on E: Exception do B; else begin C; end; end;\nend.")
    assert "\t\telse\n\t\tbegin\n\t\t\tC;\n\t\tend;" in out


def test_nested_case_inside_aligned_branch():
    out = run("begin\ncase X of 1: begin case Y of 2: begin Z; end; end; end; end;\nend.")
    assert ("\tcase X of\n\t\t1:\n\t\tbegin\n\t\t\tcase Y of\n\t\t\t\t2:\n\t\t\t\tbegin\n\t\t\t\t\tZ;\n"
            "\t\t\t\tend;\n\t\t\tend;\n\t\tend;\n\tend;") in out
