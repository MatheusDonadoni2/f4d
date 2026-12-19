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
    if safety:
        skip = lang == "sql" and getattr(opts, "remove_comments", False)
        # begin/end inseridos pelo passo opcional contam como parte do "original" da comparação
        expected = prepare(src, opts)
        if not skip and signature(expected) != signature(out):
            return FormatResult(
                src, False, False,
                ["a checagem de segurança detectou diferença nos tokens; o texto original foi mantido"],
            )
        if not skip:
            try:
                again = fmt(_normalize(out), opts)
            except Exception:
                again = out
            if again != out:
                warnings.append("a formatação não é idempotente para este trecho (formatar duas vezes muda o resultado)")
    return FormatResult(out, out != src, True, warnings)


def format_delphi(text: str, config: Config | None = None) -> str:
    r = format_text("delphi", text, config)
    return r.text


def format_sql(text: str, config: Config | None = None) -> str:
    r = format_text("sql", text, config)
    return r.text
