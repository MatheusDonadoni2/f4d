"""A árvore exemplos/calculadora (vários níveis de pastas, .pas/.dfm/.dpr/.inc) deve formatar sem avisos."""
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from formatador.core.config import Config
from formatador.core.engine import format_text
from formatador.delphi.lexer import tokenize  # noqa: F401  (garante import do pacote)

ROOT = Path(__file__).resolve().parents[1]
TREE = ROOT / "exemplos" / "calculadora"
SRC = str(ROOT / "src")
FILES = sorted(p for p in TREE.rglob("*") if p.suffix.lower() in (".pas", ".dpr", ".inc"))


def decode(b: bytes) -> str:
    if b.startswith(b"\xef\xbb\xbf"):
        return b[3:].decode("utf-8")
    try:
        return b.decode("utf-8")
    except UnicodeDecodeError:
        return b.decode("cp1252")


def test_tree_has_the_expected_scenarios():
    names = {p.name for p in FILES}
    assert len(FILES) >= 20
    assert {"uCalculadora.pas", "Calculadora.dpr", "Calculadora.inc", "uIncompleto.pas", "uCompacto.pas"} <= names
    assert len(list(TREE.rglob("*.dfm"))) == 3


@pytest.mark.parametrize("path", FILES, ids=lambda p: str(p.relative_to(TREE)))
@pytest.mark.parametrize("variant", ["default", "tudo_ligado"])
def test_each_file_formats_safely_and_stably(path, variant):
    cfg = Config.default()
    if variant == "tudo_ligado":
        lb, bl, ind = (cfg.data["delphi"][g] for g in ("line_breaks", "blocks", "indentation"))
        lb.update(wrap_column=90, wrap_call_args_one_per_line=True, wrap_signature_params_by_type=True)
        bl.update(always_begin_end=True, blank_line_before_blocks=True, blank_line_after_blocks=True)
        ind["use_tabs"] = True
    text = decode(path.read_bytes())
    r = format_text("delphi", text, cfg)
    assert r.ok and r.warnings == [], (path.name, r.warnings)
    assert format_text("delphi", r.text, cfg).text == r.text


def test_already_formatted_case_is_untouched():
    p = TREE / "casos" / "01_ja_formatado" / "uExemploLimpo.pas"
    text = p.read_text(encoding="utf-8")
    assert format_text("delphi", text, Config.default()).text == text


def test_cli_on_whole_tree_keeps_dfm_encoding_and_line_endings(tmp_path):
    work = tmp_path / "calc"
    shutil.copytree(TREE, work)
    before = {p.relative_to(work): p.read_bytes() for p in work.rglob("*") if p.is_file()}

    def cli(*a):
        return subprocess.run([sys.executable, "-m", "formatador", "delphi", *a], capture_output=True,
                              env={**__import__("os").environ, "PYTHONPATH": SRC, "PYTHONIOENCODING": "utf-8"})

    assert cli(str(work), "-r", "--check").returncode == 1
    done = cli(str(work), "-r", "--write")
    assert done.returncode == 0, done.stderr
    assert "aviso" not in done.stderr.decode("utf-8", "replace")
    assert cli(str(work), "-r", "--check").returncode == 0  # estável
    after = {p.relative_to(work): p.read_bytes() for p in work.rglob("*") if p.is_file()}
    for rel, data in before.items():
        if rel.suffix == ".dfm":
            assert after[rel] == data, f"{rel} foi alterado"
    cp = Path("casos/05_codificacao")
    a = after[cp / "uAcentuacao_cp1252_crlf.pas"]
    assert b"\r\n" in a and a.replace(b"\r\n", b"").count(b"\n") == 0
    assert "Operação concluída" in a.decode("cp1252")
    b = after[cp / "uAcentuacao_utf8_bom_crlf.pas"]
    assert b.startswith(b"\xef\xbb\xbf") and b"\r\n" in b
    assert b"\r" not in after[cp / "uSemQuebraNoFim_lf.pas"]
