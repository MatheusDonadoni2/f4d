"""Qual formatador.json vale para cada arquivo (busca a partir da pasta do arquivo, subindo)."""
import json
import os
import subprocess
import sys
from pathlib import Path

SRC = str(Path(__file__).resolve().parents[1] / "src")
CODE = "begin\nif a then b;\nend.\n"


def cli(*args, cwd=None, input_bytes=None):
    env = {**os.environ, "PYTHONPATH": SRC, "PYTHONIOENCODING": "utf-8"}
    p = subprocess.run([sys.executable, "-m", "formatador", "delphi", *args], input=input_bytes, capture_output=True,
                       env=env, cwd=cwd)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def cfg(folder: Path, name="formatador.json", **indentation):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / name).write_text(json.dumps({"format": "formatador-delphi-sql", "version": 1,
                                           "delphi": {"indentation": indentation}}), encoding="utf-8")


def src(path: Path) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(CODE, encoding="utf-8")
    return path


def indent_of(path: Path) -> str:
    line = path.read_text(encoding="utf-8").splitlines()[1]
    return line[: len(line) - len(line.lstrip())]


def test_nearest_config_wins_and_parents_are_searched(tmp_path):
    cfg(tmp_path / "proj", indent_size=4)
    cfg(tmp_path / "proj" / "sub2", indent_size=3)
    a, b, c = (src(tmp_path / "proj" / n) for n in ("a.pas", "sub/b.pas", "sub2/c.pas"))
    assert cli(str(tmp_path / "proj"), "-r", "--write", "-q")[0] == 0
    assert (indent_of(a), indent_of(b), indent_of(c)) == (" " * 4, " " * 4, " " * 3)


def test_configs_are_not_merged_with_parent(tmp_path):
    cfg(tmp_path / "proj", use_tabs=True, indent_size=4)
    cfg(tmp_path / "proj" / "sub", indent_size=3)  # não herda use_tabs do pai
    f = src(tmp_path / "proj" / "sub" / "a.pas")
    cli(str(f), "--write", "-q")
    assert indent_of(f) == " " * 3


def test_file_without_config_uses_defaults_not_another_paths_config(tmp_path):
    cfg(tmp_path / "proj", indent_size=4)
    a, d = src(tmp_path / "proj" / "a.pas"), src(tmp_path / "outro" / "d.pas")
    cli(str(a), str(d), "--write", "-q")
    assert indent_of(a) == " " * 4
    assert indent_of(d) == " " * 2  # padrão embutido


def test_overrides_apply_on_top_of_each_files_config(tmp_path):
    cfg(tmp_path / "proj", indent_size=4)
    cfg(tmp_path / "proj" / "sub2", indent_size=3)
    a, c = src(tmp_path / "proj" / "a.pas"), src(tmp_path / "proj" / "sub2" / "c.pas")
    cli(str(tmp_path / "proj"), "-r", "--write", "-q", "-C", "wrap_column=100")
    assert (indent_of(a), indent_of(c)) == (" " * 4, " " * 3)
    cli(str(tmp_path / "proj"), "-r", "--write", "-q", "-C", "indent_size=5")
    assert indent_of(a) == indent_of(c) == " " * 5


def test_explicit_config_and_no_config(tmp_path):
    cfg(tmp_path / "proj", indent_size=4)
    cfg(tmp_path / "outras", name="meu.json", indent_size=3)
    a = src(tmp_path / "proj" / "a.pas")
    cli(str(a), "--write", "-q", "-c", str(tmp_path / "outras" / "meu.json"))
    assert indent_of(a) == " " * 3
    a = src(tmp_path / "proj" / "a.pas")
    cli(str(a), "--write", "-q", "--no-config")
    assert indent_of(a) == " " * 2
    a = src(tmp_path / "proj" / "a.pas")  # -c continua valendo com --no-config
    cli(str(a), "--write", "-q", "--no-config", "-c", str(tmp_path / "outras" / "meu.json"))
    assert indent_of(a) == " " * 3


def test_hidden_name_and_preference_between_names(tmp_path):
    cfg(tmp_path / "p", name=".formatador.json", indent_size=3)
    f = src(tmp_path / "p" / "a.pas")
    cli(str(f), "--write", "-q")
    assert indent_of(f) == " " * 3
    cfg(tmp_path / "p", name="formatador.json", indent_size=5)  # os dois: vale formatador.json
    f = src(tmp_path / "p" / "a.pas")
    cli(str(f), "--write", "-q")
    assert indent_of(f) == " " * 5


def test_which_config_lists_the_file_used(tmp_path):
    cfg(tmp_path / "proj", indent_size=4)
    cfg(tmp_path / "proj" / "sub2", indent_size=3)
    src(tmp_path / "proj" / "a.pas"), src(tmp_path / "proj" / "sub2" / "c.pas"), src(tmp_path / "outro" / "d.pas")
    code, out, err = cli(str(tmp_path / "proj"), str(tmp_path / "outro"), "-r", "--which-config")
    assert code == 0, err
    rows = {Path(l.split("  <-  ")[0]).name: l.split("  <-  ")[1] for l in out.splitlines()}
    assert rows["a.pas"] == str((tmp_path / "proj" / "formatador.json").resolve())
    assert rows["c.pas"] == str((tmp_path / "proj" / "sub2" / "formatador.json").resolve())
    assert "padrões embutidos" in rows["d.pas"]
    assert "(nenhum" in rows["d.pas"]
    # nada foi formatado
    assert indent_of(tmp_path / "proj" / "a.pas") == ""
    code, out, _ = cli(str(tmp_path / "proj" / "a.pas"), "--which-config", "-C", "wrap_column=100", "--no-config")
    assert "padrões embutidos" in out and "-C wrap_column=100" in out


def test_stdin_searches_from_current_folder(tmp_path):
    cfg(tmp_path / "proj", indent_size=4)
    (tmp_path / "outro").mkdir()
    _, out, _ = cli("-", cwd=tmp_path / "proj", input_bytes=CODE.encode())
    assert out.splitlines()[1].startswith(" " * 4 + "if")
    _, out, _ = cli("-", cwd=tmp_path / "outro", input_bytes=CODE.encode())
    assert out.splitlines()[1].startswith("  if")
    code, out, _ = cli("-", "--which-config", cwd=tmp_path / "proj")
    assert "entrada padrão" in out and "formatador.json" in out


def test_invalid_config_names_the_file_and_exits_2(tmp_path):
    (tmp_path / "formatador.json").write_text("{ nao e json", encoding="utf-8")
    f = src(tmp_path / "a.pas")
    code, out, err = cli(str(f), "--check")
    assert code == 2 and "formatador.json" in err


def test_unknown_override_fails_before_touching_files(tmp_path):
    f = src(tmp_path / "a.pas")
    code, _, err = cli(str(f), "--write", "-C", "nao_existe=1")
    assert code == 2 and "nao_existe" in err
    assert f.read_text(encoding="utf-8") == CODE
