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


# ---------------------------------------------------------------- facilidade de uso (ajuda, padrões, mensagens)

def _run(lang, argv, capsys):
    """Roda a CLI de um comando (f4d = delphi, fmtsql = sql) sem subprocesso. Devolve (código, saída, erro)."""
    from formatador import cli
    try:
        code = cli.run(lang, argv)
    except SystemExit as e:
        code = e.code
    out = capsys.readouterr()
    return code, out.out, out.err


def test_no_arguments_shows_short_help_with_examples(capsys):
    code, out, err = _run("delphi", [], capsys)
    assert code == 2 and out == ""
    assert "Exemplos" in err and "f4d src --check" in err and "f4d --help" in err
    assert "usage" not in err.lower().split("uso:")[0]  # nada em inglês antes do uso


def test_help_is_in_portuguese_grouped_and_leads_with_examples(capsys):
    code, out, err = _run("sql", ["--help"], capsys)
    assert code == 0
    assert out.index("Exemplos") < out.index("O que formatar") < out.index("Configuração") < out.index("Consultar")
    for english in ("usage:", "positional arguments", "options:", "show this help"):
        assert english not in out
    assert "fmtsql script.sql" in out and "Códigos de saída" in out


def test_typo_in_an_option_suggests_the_right_one(capsys):
    code, out, err = _run("delphi", ["x.pas", "--chek"], capsys)
    assert code == 2 and "--chek" in err and "quis dizer --check" in err
    code, out, err = _run("delphi", ["x.pas", "--whatever-zzz"], capsys)
    assert code == 2 and "opção desconhecida" in err and "quis dizer" not in err


def test_argparse_errors_are_translated(capsys):
    code, out, err = _run("delphi", ["x.pas", "-c"], capsys)
    assert code == 2 and "precisa de um valor" in err and "expected" not in err
    code, out, err = _run("delphi", ["x.pas", "--check", "--write"], capsys)
    assert code == 2 and "não podem ser usados juntos" in err


def test_folders_are_recursive_by_default(tmp_path, capsys):
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.pas").write_text("begin x:=1; end.")
    (tmp_path / "sub" / "b.pas").write_text("begin y:=2; end.")
    code, out, err = _run("delphi", [str(tmp_path), "--check"], capsys)
    assert code == 1 and out.count("seria alterado:") == 2
    code, out, err = _run("delphi", [str(tmp_path), "--check", "--no-recursive"], capsys)
    assert code == 1 and out.count("seria alterado:") == 1
    code, out, err = _run("delphi", [str(tmp_path), "-r", "--check"], capsys)  # -r continua aceito
    assert code == 1 and out.count("seria alterado:") == 2


def test_summaries_and_next_step_hint(tmp_path, capsys):
    f = tmp_path / "a.pas"
    f.write_text("begin x:=1; end.")
    code, out, err = _run("delphi", [str(f), "--check"], capsys)
    assert code == 1 and "1 arquivo seria alterado" in err and "--write" in err
    code, out, err = _run("delphi", [str(f), "--write"], capsys)
    assert code == 0 and "1 arquivo formatado, 0 sem alterações" in err
    code, out, err = _run("delphi", [str(f), "--check"], capsys)
    assert code == 0 and "tudo certo: 1 arquivo já está formatado" in err
    code, out, err = _run("delphi", [str(f), "--check", "-q"], capsys)
    assert code == 0 and err == ""


def test_language_word_works_on_every_command(tmp_path, capsys):
    q = tmp_path / "q.sql"
    q.write_text("select 1")
    code, out, err = _run("delphi", ["sql", str(q)], capsys)  # f4d sql arquivo.sql
    assert code == 0 and out.startswith("SELECT 1")
    p = tmp_path / "u.pas"
    p.write_text("begin x:=1; end.")
    code, out, err = _run("sql", ["delphi", str(p)], capsys)  # fmtsql delphi arquivo.pas
    assert code == 0 and "x := 1;" in out


def test_a_folder_named_like_a_language_is_still_a_path(tmp_path, capsys, monkeypatch):
    (tmp_path / "sql").mkdir()
    (tmp_path / "sql" / "a.pas").write_text("begin x:=1; end.")
    monkeypatch.chdir(tmp_path)
    code, out, err = _run("delphi", ["sql", "--check"], capsys)
    assert code == 1 and "a.pas" in out


def test_file_of_the_other_language_is_refused_with_a_hint(tmp_path, capsys):
    q = tmp_path / "q.sql"
    q.write_text("select 1")
    code, out, err = _run("delphi", [str(q)], capsys)
    assert code == 2 and "parece SQL" in err and "fmtsql" in err
    p = tmp_path / "u.pas"
    p.write_text("begin end.")
    code, out, err = _run("sql", [str(p)], capsys)
    assert code == 2 and "parece Delphi" in err and "f4d" in err
    code, out, err = _run("delphi", [str(q), "--ext", ".sql"], capsys)  # o usuário pediu: vale
    assert code == 0


def test_short_version_flag(capsys):
    code, out, err = _run("delphi", ["-V"], capsys)
    assert code == 0 and out.startswith("f4d ")



def test_init_creates_a_config_and_never_overwrites(tmp_path, monkeypatch, capsys):
    import json
    monkeypatch.chdir(tmp_path)
    code, out, err = _run("delphi", ["--init"], capsys)
    assert code == 0 and "criado:" in out
    cfg = json.loads((tmp_path / "formatador.json").read_text(encoding="utf-8"))
    assert "delphi" in cfg and "sql" in cfg  # um arquivo só serve para f4d e fmtsql
    code, out, err = _run("delphi", ["--validate-config", "formatador.json"], capsys)
    assert code == 0
    (tmp_path / "formatador.json").write_text('{"delphi": {}}', encoding="utf-8")
    code, out, err = _run("delphi", ["--init"], capsys)
    assert code == 2 and "já existe" in err
    assert (tmp_path / "formatador.json").read_text(encoding="utf-8") == '{"delphi": {}}'


def test_empty_config_file_from_shell_redirect_is_ignored(tmp_path, monkeypatch, capsys):
    """`f4d --dump-config > formatador.json`: o shell cria o arquivo vazio antes do comando rodar."""
    import json
    monkeypatch.chdir(tmp_path)
    (tmp_path / "formatador.json").write_bytes(b"")
    code, out, err = _run("delphi", ["--dump-config"], capsys)
    assert code == 0, err
    assert "delphi" in json.loads(out)
    (tmp_path / "a.pas").write_text("begin x:=1; end.")
    code, out, err = _run("delphi", ["a.pas"], capsys)
    assert code == 0 and "x := 1;" in out
    code, out, err = _run("delphi", ["a.pas", "-c", "formatador.json"], capsys)  # explícito: continua sendo erro
    assert code == 2 and "JSON" in err


# ---------------------------------------------------------------- --changed e --staged (git)

GIT = pytest.mark.skipif(__import__("shutil").which("git") is None, reason="git não está instalado")


def _git(cwd, *args):
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t.t", "-c", "core.autocrlf=false", *args],
                   cwd=cwd, check=True, capture_output=True)


@pytest.fixture
def repo(tmp_path, monkeypatch):
    """Repositório com um commit; depois: um arquivo modificado, um preparado, um novo e um apagado."""
    _git(tmp_path, "init", "-q", ".")
    (tmp_path / "sub").mkdir()
    for name in ("limpo.pas", "velho.pas", "apagado.pas", "q.sql", "notas.md"):
        (tmp_path / name).write_text("begin\n  x := 1;\nend.\n" if name.endswith(".pas") else "select 1\n")
    _git(tmp_path, "add", "-A")
    _git(tmp_path, "commit", "-q", "-m", "base")
    (tmp_path / "velho.pas").write_text("begin y:=2; end.")             # modificado, não preparado
    (tmp_path / "prep.pas").write_text("begin w:=4; end.")              # preparado
    _git(tmp_path, "add", "prep.pas")
    (tmp_path / "sub" / "ação.pas").write_text("begin z:=3; end.")      # novo, com acento no nome
    (tmp_path / "apagado.pas").unlink()
    (tmp_path / "notas.md").write_text("mudou, mas não é Delphi nem SQL")
    (tmp_path / "q.sql").write_text("select a from t")                 # SQL alterado
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _names(out):
    return sorted(line.split(": ", 1)[1].replace("\\", "/") for line in out.splitlines() if line.startswith("seria alterado:"))


@GIT
def test_changed_picks_modified_staged_and_new_files_only(repo, capsys):
    code, out, err = _run("delphi", ["--changed", "--check"], capsys)
    assert code == 1
    assert _names(out) == ["prep.pas", "sub/ação.pas", "velho.pas"]  # sem limpo, apagado, notas.md nem o .sql


@GIT
def test_changed_with_fmtsql_picks_sql_files(repo, capsys):
    code, out, err = _run("sql", ["--changed", "--check"], capsys)
    assert code == 1 and _names(out) == ["q.sql"]
    code, out, err = _run(None, ["--changed", "--check"], capsys)  # formatador: as duas linguagens
    assert _names(out) == ["prep.pas", "q.sql", "sub/ação.pas", "velho.pas"]


@GIT
def test_staged_picks_only_what_was_added_and_hints_git_add(repo, capsys):
    code, out, err = _run("delphi", ["--staged", "--check"], capsys)
    assert code == 1 and _names(out) == ["prep.pas"]
    code, out, err = _run("delphi", ["--staged", "--write"], capsys)
    assert code == 0 and "git add" in err
    assert "w := 4;" in (repo / "prep.pas").read_text()
    assert "y:=2" in (repo / "velho.pas").read_text()  # o que não estava preparado não foi tocado


@GIT
def test_changed_write_formats_only_those_files(repo, capsys):
    code, out, err = _run("delphi", ["--changed", "--write"], capsys)
    assert code == 0, err
    assert "y := 2;" in (repo / "velho.pas").read_text() and "z := 3;" in (repo / "sub" / "ação.pas").read_text()
    assert (repo / "limpo.pas").read_text() == "begin\n  x := 1;\nend.\n"
    code, out, err = _run("delphi", ["--changed", "--check"], capsys)
    assert code == 0 and "tudo certo" in err


@GIT
def test_changed_with_a_folder_keeps_only_the_intersection(repo, capsys):
    code, out, err = _run("delphi", ["--changed", "sub", "--check"], capsys)
    assert code == 1 and _names(out) == ["sub/ação.pas"]


@GIT
def test_nothing_changed_is_success_not_error(repo, capsys):
    _git(repo, "add", "-A")
    _git(repo, "commit", "-q", "-m", "tudo")
    code, out, err = _run("delphi", ["--changed", "--check"], capsys)
    assert code == 0 and "nenhum arquivo Delphi alterado no git" in err
    code, out, err = _run("delphi", ["--staged", "--check", "-q"], capsys)
    assert code == 0 and err == ""


@GIT
def test_repository_without_commits(tmp_path, monkeypatch, capsys):
    _git(tmp_path, "init", "-q", ".")
    (tmp_path / "a.pas").write_text("begin x:=1; end.")
    (tmp_path / "b.pas").write_text("begin y:=1; end.")
    _git(tmp_path, "add", "a.pas")
    monkeypatch.chdir(tmp_path)
    code, out, err = _run("delphi", ["--changed", "--check"], capsys)
    assert code == 1 and _names(out) == ["a.pas", "b.pas"]


@GIT
def test_changed_outside_a_repository_and_with_stdin(tmp_path, monkeypatch, capsys):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("GIT_CEILING_DIRECTORIES", str(tmp_path.parent))  # não sobe para um repositório acima
    code, out, err = _run("delphi", ["--changed"], capsys)
    assert code == 2 and "não está em um repositório git" in err
    code, out, err = _run("delphi", ["--changed", "-"], capsys)
    assert code == 2 and "entrada padrão" in err
    code, out, err = _run("delphi", ["--changed", "--staged"], capsys)  # as duas juntas não fazem sentido
    assert code == 2 and "não podem ser usados juntos" in err

