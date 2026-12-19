import importlib.util
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("notas_da_versao", ROOT / "scripts" / "notas_da_versao.py")
notas = importlib.util.module_from_spec(spec)
spec.loader.exec_module(notas)

LOG = """# Changelog

## [0.2.0] — 2027-01-10
- Novidade B.

## [0.1.0] — não publicada
Primeira versão (beta).
- Novidade A.
"""


def test_notes_are_the_section_of_that_version_only():
    assert notas.notes_for("0.2.0", LOG) == "- Novidade B."
    assert notas.notes_for("0.1.0", LOG) == "Primeira versão (beta).\n- Novidade A."


def test_unknown_version_gives_empty_text():
    assert notas.notes_for("9.9.9", LOG) == ""
    assert notas.notes_for("0.1", LOG) == ""  # não confunde prefixos


def test_crlf_changelog():
    assert notas.notes_for("0.2.0", LOG.replace("\n", "\r\n")) == "- Novidade B."


def test_current_changelog_has_the_current_version():
    from formatador import __version__
    assert notas.notes_for(__version__, (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")), (
        "acrescente a versão atual ao CHANGELOG.md antes de criar a tag")
