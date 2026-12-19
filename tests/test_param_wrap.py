from pathlib import Path

from formatador.core.config import Config
from formatador.core.engine import format_text


def make(calls=True, sigs=True, **extra):
    c = Config.default()
    lb = c.data["delphi"]["line_breaks"]
    lb["wrap_call_args_one_per_line"] = calls
    lb["wrap_signature_params_by_type"] = sigs
    for k, v in extra.items():
        if k in c.data["delphi"]["indentation"]:
            c.data["delphi"]["indentation"][k] = v
        else:
            lb[k] = v
    return c


def fmt(src, cfg=None, **kw):
    cfg = cfg or make(**kw)
    r = format_text("delphi", src, cfg)
    assert r.ok and r.warnings == [], r.warnings
    assert format_text("delphi", r.text, cfg).text == r.text  # idempotente
    return r.text


SIG = ("function Calcular(AParametroString1, AParametroString2, AParametroString3, AParametroString4, "
       "AParametroString5: string; AParametroInteger1: Integer; AParametroBoolean1, AParametroBoolean2, "
       "AParametroBoolean3: Boolean): Boolean;\nbegin\nend;\n")


def test_user_signature_example_with_tabs():
    out = fmt(SIG, make(use_tabs=True))
    assert out == (
        "function Calcular(\n"
        "\tAParametroString1, AParametroString2, AParametroString3, AParametroString4, AParametroString5: string;\n"
        "\tAParametroInteger1: Integer;\n"
        "\tAParametroBoolean1, AParametroBoolean2, AParametroBoolean3: Boolean\n"
        "): Boolean;\n"
        "begin\nend;\n")


def test_signature_that_fits_is_untouched():
    out = fmt("procedure P(A, B: string; C: Integer);\nbegin\nend;\n")
    assert out == "procedure P(A, B: string; C: Integer);\nbegin\nend;\n"


def test_options_off_keep_old_behaviour():
    cfg = make(calls=False, sigs=False)
    r = format_text("delphi", SIG, cfg).text
    assert "function Calcular(A" in r  # primeira linha ainda tem parâmetros


def test_call_arguments_one_per_line_only_when_too_long():
    long_call = ("Resultado := Servico.CriarPedido(ClienteAtual, ProdutoSelecionado, QuantidadeSolicitada, "
                 "DescontoAplicado, ObservacaoFinal);")
    out = fmt("begin\n" + long_call + "\nCurto(1, 2);\nend.")
    assert out == (
        "begin\n  Resultado := Servico.CriarPedido(\n    ClienteAtual,\n    ProdutoSelecionado,\n"
        "    QuantidadeSolicitada,\n    DescontoAplicado,\n    ObservacaoFinal\n  );\n  Curto(1, 2);\nend.\n")


def test_nested_call_expands_only_when_still_too_long():
    src = ("begin\nOuter(Inner1(ArgumentoMuitoLongoUm, ArgumentoMuitoLongoDois, ArgumentoMuitoLongoTres), "
           "Inner2(OutroArgumento, MaisUm), X);\nend.")
    out = fmt(src, make(wrap_column=100))
    assert "    Inner1(ArgumentoMuitoLongoUm, ArgumentoMuitoLongoDois, ArgumentoMuitoLongoTres),\n" in out
    out = fmt(src, make(wrap_column=60))
    assert "    Inner1(\n      ArgumentoMuitoLongoUm,\n      ArgumentoMuitoLongoDois,\n" in out
    assert "\n    ),\n    Inner2(OutroArgumento, MaisUm),\n    X\n  );" in out


def test_single_argument_call_goes_inside():
    src = "begin\nLog(Format('Pedido %d do cliente %s', [Pedido.Numero, Cliente.Nome]), TipoLog, Nivel);\nend."
    out = fmt(src, make(wrap_column=50))
    assert out.startswith("begin\n  Log(\n    Format(")


def test_generic_commas_are_not_argument_separators():
    out = fmt("begin\nDic := TDictionary<string, Integer>.Create(ArgumentoNumeroUm, ArgumentoNumeroDois, ArgumentoNumeroTres);\nend.",
              make(wrap_column=80))
    assert "TDictionary<string, Integer>.Create(\n    ArgumentoNumeroUm," in out
    out = fmt("begin\nFoo(TDictionary<string, Integer>.Create, ArgumentoNumeroDois, ArgumentoNumeroTres, ArgumentoNumeroQuatro);\nend.",
              make(wrap_column=80))
    assert "    TDictionary<string, Integer>.Create,\n    ArgumentoNumeroDois," in out


def test_only_the_enabled_kind_is_expanded():
    src = "procedure P(const A: Integer; const B: Integer);\nbegin\nCall(Argumento1, Argumento2, Argumento3);\nend;\n"
    out = fmt(src, make(calls=False, sigs=True, wrap_column=30))
    assert "procedure P(\n  const A: Integer;\n  const B: Integer\n);" in out
    assert "Call(Argumento1, Argumento2," in out
    out = fmt(src, make(calls=True, sigs=False, wrap_column=30))
    assert "procedure P(const A: Integer;" in out
    assert "  Call(\n    Argumento1,\n    Argumento2,\n    Argumento3\n  );" in out


def test_class_member_signature_and_directives():
    src = ("type\nTX = class\nfunction Calcular(AParametroUm, AParametroDois: string; AOutro: Integer): Boolean; virtual; overload;\nend;")
    out = fmt(src, make(wrap_column=60))
    assert ("    function Calcular(\n      AParametroUm, AParametroDois: string;\n      AOutro: Integer\n"
            "    ): Boolean; virtual; overload;") in out


def test_anonymous_method_and_call_args_together():
    src = ("begin\nExecutar(AlgumaCoisaMuitoGrande, AlgumaOutraCoisaMuitoGrande, procedure begin A(1, 2); end, MaisUma, Fim);\nend.")
    out = fmt(src, make(wrap_column=60))
    assert out == (
        "begin\n  Executar(\n    AlgumaCoisaMuitoGrande,\n    AlgumaOutraCoisaMuitoGrande,\n    procedure\n"
        "    begin\n      A(1, 2);\n    end,\n    MaisUma,\n    Fim\n  );\nend.\n")
    # primeira linha da chamada cabe na coluna: segue o layout de método anônimo, sem expandir
    short = fmt("begin\nRun(Curto, procedure begin B end);\nend.", make(wrap_column=60))
    assert short == "begin\n  Run(Curto,\n    procedure\n    begin\n      B\n    end\n  );\nend.\n"
    # já escrito com quebra depois do '(', o formato expandido é mantido
    again = fmt("begin\nExecutar(\nA,\nprocedure begin B end,\nC);\nend.")
    assert again == "begin\n  Executar(\n    A,\n    procedure\n    begin\n      B\n    end,\n    C\n  );\nend.\n"


def test_nested_anonymous_calls_expand_independently():
    src = ("begin\nTThread.Queue(nil, procedure begin Run(ArgumentoMuitoLongoNumeroUm, ArgumentoMuitoLongoNumeroDois, "
           "procedure begin Z end, W); end);\nend.")
    out = fmt(src, make(wrap_column=60))
    assert "  TThread.Queue(nil,\n    procedure\n" in out
    assert "      Run(\n        ArgumentoMuitoLongoNumeroUm,\n" in out and "        W\n      );\n" in out


def test_anonymous_call_without_keep_user_breaks_is_stable():
    src = "begin\nExecutar(AlgumaCoisaMuitoGrande, AlgumaOutraCoisaMuitoGrande, procedure begin A end, MaisUma);\nend."
    out = fmt(src, make(wrap_column=60, keep_user_breaks=False))
    assert "Executar(\n    AlgumaCoisaMuitoGrande,\n" in out


def test_trailing_line_comment_and_directives_do_not_break():
    out = fmt("begin\nFoo(ArgumentoUm, ArgumentoDois, ArgumentoTres, ArgumentoQuatro); // observação\nend.",
              make(wrap_column=40))
    assert out.count("// observação") == 1
    src = "procedure P(A: Integer{$IFDEF X}; B: Integer{$ENDIF}; CCCCCCCCCCCCCCCCCCCC: string);"
    fmt(src, make(wrap_column=30))


def test_user_break_after_paren_is_kept_one_per_line_even_if_short():
    out = fmt("begin\nFoo(\nA, B,\nC);\nend.")
    assert out == "begin\n  Foo(\n    A,\n    B,\n    C\n  );\nend.\n"


def test_keep_user_breaks_off_is_stable():
    cfg = make(keep_user_breaks=False, wrap_column=40)
    out = fmt("begin\nCriar(Cliente, Produto, Quantidade, Desconto, Outro);\nend.", cfg)
    assert "Criar(\n    Cliente,\n" in out


def test_wrap_column_zero_never_wraps_new_lines():
    out = fmt("begin\nCriar(Cliente, Produto, Quantidade, Desconto, Outro, Mais, Ainda, Muito, Longo);\nend.",
              make(wrap_column=0))
    assert out.count("\n") == 3


def test_routine_after_wrapped_signature_gets_no_extra_blank_line():
    src = ("procedure A(const Parametro1: Integer; const Parametro2: Integer);\nbegin\nend;\n"
           "procedure B(const Parametro1: Integer; const Parametro2: Integer);\nbegin\nend;\n")
    out = fmt(src, make(wrap_column=40))
    assert out.count("\n\n") == 1


def test_dense_example_with_various_columns():
    src = (Path(__file__).resolve().parents[1] / "exemplos" / "teste_denso.pas").read_text(encoding="utf-8")
    for col in (50, 80, 120):
        fmt(src, make(wrap_column=col))


def test_text_ending_in_open_paren_does_not_crash():
    for src in ("begin\nFoo(", "procedure P(", "begin\nFoo(A,\n"):
        r = format_text("delphi", src, make(wrap_column=20))
        assert r.ok, (src, r.warnings)


def test_wrapped_continuation_line_keeps_its_indent_and_is_stable():
    src = ("begin\nFoo(ArgumentoNumeroUm, // primeiro\n  ArgumentoNumeroDois, ArgumentoNumeroTres, ArgumentoNumeroQuatro, "
           "ArgumentoNumeroCinco, ArgumentoSeis, ArgSete);\nend.")
    for on in (False, True):
        out = fmt(src, make(calls=on, sigs=on, wrap_column=80))
        assert out == (
            "begin\n  Foo(ArgumentoNumeroUm, // primeiro\n    ArgumentoNumeroDois, ArgumentoNumeroTres, ArgumentoNumeroQuatro,\n"
            "    ArgumentoNumeroCinco, ArgumentoSeis, ArgSete);\nend.\n")
