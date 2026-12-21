"""Ponto de entrada comum: formata texto com rede de segurança."""

from __future__ import annotations

from dataclasses import dataclass, field

from .config import Config


@dataclass
class FormatResult:
    text: str
    changed: bool
    ok: bool = True  # False => saída descartada pela checagem de segurança
    warnings: list[str] = field(default_factory=list)


def _normalize(text: str) -> str:
    return text.replace("\r\n", "\n").replace("\r", "\n")


def format_text(lang: str, text: str, config: Config | None = None, safety: bool = True) -> FormatResult:
    cfg = config or Config.default()
    opts = cfg.options(lang)
    src = _normalize(text)
    if lang == "delphi":
        from ..delphi.formatter import format_delphi_text as fmt
        from ..delphi.formatter import prepare_delphi_text as prepare
        from ..delphi.lexer import signature
    elif lang == "sql":
        from ..sql.formatter import format_sql_text as fmt
        from ..sql.lexer import signature

        def prepare(text, _opts):
            return text
    else:
        raise ValueError(f"linguagem desconhecida: {lang}")

    if not src.strip():
        return FormatResult(src, False)
    try:
        out = fmt(src, opts)
    except Exception as e:  # nunca devolver lixo: preserva o original
        return FormatResult(src, False, False, [f"erro interno ao formatar: {type(e).__name__}: {e}"])

    warnings: list[str] = []
    sql_strings = lang == "delphi" and getattr(opts, "format_sql_strings", False)

    def sql_pass(layout_text: str) -> tuple[str, list[str]]:
        """Formata o SQL das strings e arruma o layout de novo; confere que o segundo layout só mexeu em espaços."""
        from ..delphi.sqlstrings import rewrite
        rewritten, notes = rewrite(layout_text, opts, cfg.options("sql"))
        if rewritten == layout_text:
            return layout_text, notes
        final = fmt(rewritten, opts)
        if signature(final) != signature(rewritten):
            return layout_text, notes + ["SQL em strings não alterado: o layout final mudou mais que espaços"]
        return final, notes

    if safety:
        skip = lang == "sql" and getattr(opts, "remove_comments", False)
        # begin/end inseridos pelo passo opcional contam como parte do "original" da comparação
        expected = prepare(src, opts)
        if not skip and signature(expected) != signature(out):
            return FormatResult(
                src, False, False,
                ["a checagem de segurança detectou diferença nos tokens; o texto original foi mantido"],
            )
        if sql_strings:
            out, notes = sql_pass(out)
            warnings += notes
        if not skip:
            try:
                again = fmt(_normalize(out), opts)
                if sql_strings:
                    again = sql_pass(again)[0]
            except Exception:
                again = out
            if again != out:
                warnings.append("a formatação não é idempotente para este trecho (formatar duas vezes muda o resultado)")
    if sql_strings and not safety:
        out, notes = sql_pass(out)
        warnings += notes
    return FormatResult(out, out != src, True, warnings)


def format_delphi(text: str, config: Config | None = None) -> str:
    r = format_text("delphi", text, config)
    return r.text


def format_sql(text: str, config: Config | None = None) -> str:
    r = format_text("sql", text, config)
    return r.text
