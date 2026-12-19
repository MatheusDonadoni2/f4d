import json
import subprocess
import sys
from pathlib import Path

import pytest

SRC = str(Path(__file__).resolve().parents[1] / "src")


def run_cli(*args, input_bytes=None):
    env = {"PYTHONPATH": SRC, "PYTHONIOENCODING": "utf-8", "SYSTEMROOT": "C:\\Windows"}
    import os
    env = {**os.environ, **env}
    p = subprocess.run([sys.executable, "-m", "formatador", *args], input=input_bytes, capture_output=True, env=env)
    return p.returncode, p.stdout, p.stderr.decode("utf-8", "replace")


def test_delphi_stdout(tmp_path):
    f = tmp_path / "a.pas"
    f.write_bytes(b"begin\r\nx:=1;\r\nend.\r\n")
    code, out, err = run_cli("delphi", str(f))
    assert code == 0, err
    assert out == b"begin\r\n  x := 1;\r\nend.\r\n"  # preserva CRLF


def test_write_and_check(tmp_path):
    f = tmp_path / "a.sql"
    f.write_text("select a from t", encoding="utf-8")
    code, out, err = run_cli("--check", str(f))
    assert code == 1
    code, out, err = run_cli("--write", str(f))
    assert code == 0
    assert f.read_text(encoding="utf-8") == "SELECT a\nFROM t\n"
    code, out, err = run_cli("--check", str(f))
    assert code == 0


def test_diff(tmp_path):
    f = tmp_path / "a.pas"
    f.write_text("begin x:=1; end.", encoding="utf-8")
    code, out, err = run_cli("--diff", str(f))
    assert code == 0
    assert b"+  x := 1;" in out


def test_recursive_directory(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.pas").write_text("begin x:=1; end.", encoding="utf-8")
    (tmp_path / "sub" / "b.sql").write_text("select 1", encoding="utf-8")
    (tmp_path / "notes.txt").write_text("ignore me", encoding="utf-8")
    code, out, err = run_cli("--write", "-r", str(tmp_path))
    assert code == 0, err
    assert (tmp_path / "notes.txt").read_text() == "ignore me"
    assert "x := 1;" in (tmp_path / "a.pas").read_text(encoding="utf-8")
    assert (tmp_path / "sub" / "b.sql").read_text(encoding="utf-8") == "SELECT 1\n"


def test_multiple_files_require_mode(tmp_path):
    a, b = tmp_path / "a.sql", tmp_path / "b.sql"
    a.write_text("select 1")
    b.write_text("select 2")
    code, out, err = run_cli(str(a), str(b))
    assert code == 2 and "--write" in err


def test_config_file_and_override(tmp_path):
    cfg = tmp_path / "c.json"
    cfg.write_text(json.dumps({"sql": {"casing": {"keyword_case": "lower"}}}), encoding="utf-8")
    f = tmp_path / "a.sql"
    f.write_text("SELECT a FROM t", encoding="utf-8")
    code, out, err = run_cli("-c", str(cfg), str(f))
    assert code == 0 and out.decode().startswith("select a")
    code, out, err = run_cli("-c", str(cfg), "-C", "keyword_case=upper", str(f))
    assert out.decode().startswith("SELECT a")


def test_auto_discovered_config(tmp_path):
    (tmp_path / "formatador.json").write_text(json.dumps({"delphi": {"indentation": {"indent_size": 4}}}))
    f = tmp_path / "a.pas"
    f.write_text("begin x:=1; end.")
    code, out, err = run_cli(str(f))
    assert code == 0 and b"    x := 1;" in out


def test_stdin(tmp_path):
    code, out, err = run_cli("sql", "-", input_bytes=b"select 1 from t")
    # sem quebras de linha na entrada, usa o padrão do Windows (CRLF)
    assert code == 0 and out.replace(b"\r\n", b"\n") == b"SELECT 1\nFROM t\n"


def test_errors(tmp_path):
    code, _, err = run_cli(str(tmp_path / "missing.pas"))
    assert code == 2
    bad = tmp_path / "bad.json"
    bad.write_text("{oops")
    code, _, err = run_cli("-c", str(bad), "x.pas")
    assert code == 2 and "JSON" in err
    code, _, err = run_cli("validate")
    assert code == 2


def test_validate_dump_and_lists():
    code, out, err = run_cli("--list-profiles")
    assert code == 0 and b"Delphi" in out and "Padrão".encode("utf-8") in out
    code, out, err = run_cli("delphi", "--dump-config")
    cfg = json.loads(out)
    assert "delphi" in cfg and "sql" not in cfg
    code, out, err = run_cli("--list-options")
    assert code == 0 and b"wrap_column" in out and b"comma_position" in out


def test_backup(tmp_path):
    f = tmp_path / "a.sql"
    f.write_text("select 1", encoding="utf-8")
    code, _, _ = run_cli("--write", "--backup", str(f))
    assert code == 0 and (tmp_path / "a.sql.bak").read_text() == "select 1"


def test_profile_flag(tmp_path):
    from formatador.core.config import Config
    from formatador.core.profiles import ProfileStore
    cfg = Config.default()
    cfg.set("sql", "casing", "keyword_case", "lower")
    ProfileStore().save("sql", "Minusculas", cfg)
    f = tmp_path / "a.sql"
    f.write_text("SELECT a FROM t", encoding="utf-8")
    code, out, err = run_cli("--list-profiles")
    assert b"Minusculas" in out
    code, out, err = run_cli("--profile", "Minusculas", str(f))
    assert code == 0, err
    assert out.decode().startswith("select a")
    code, out, err = run_cli("-p", "Padrão", str(f))
    assert out.decode().startswith("SELECT a")
    code, out, err = run_cli("-p", "naoexiste", str(f))
    assert code == 2 and "perfil" in err


def test_main_by_name_picks_the_mode_from_the_executable_name(capsys):
    """O executável avulso é um arquivo só, copiado como f4d.exe e fmtsql.exe."""
    import pytest
    from formatador import cli

    for argv0, prog in (("C:/x/f4d.exe", "f4d"), ("fmtsql.EXE", "fmtsql"), ("/usr/bin/formatador", "formatador")):
        with pytest.raises(SystemExit) as e:
            cli.main_by_name(["--version"], argv0=argv0)
        assert e.value.code == 0
        assert capsys.readouterr().out.startswith(prog + " ")
    assert cli.program_name("D:\\a\\F4D.exe") == "f4d"
