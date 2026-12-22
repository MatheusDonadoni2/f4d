"""f4d update: versões, escolha da Release, download com hash e as recusas, com um servidor HTTP falso local."""
import hashlib
import json
import threading
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest

from formatador import update


# ------------------------------------------------------------------ versões

def test_parse_version_e_ordem():
    p = update.parse_version
    assert p("0.10.0") > p("0.9.0") > p("0.2.0")
    assert p("v1.0.0") == p("1.0.0")
    assert p("1.0.0-rc1") < p("1.0.0") < p("1.0.1")
    assert p("1.0.0-rc2") > p("1.0.0-rc1")
    assert p("1.0.0-rc10") > p("1.0.0-rc2")
    assert p("lixo") is None and p("1.2") is None and p("") is None


def _rel(tag, prerelease=False, draft=False, assets=()):
    return {"tag_name": tag, "prerelease": prerelease, "draft": draft, "html_url": f"https://github.com/x/{tag}",
            "assets": [{"name": n, "browser_download_url": f"https://github.com/{update.REPO}/releases/download/{tag}/{n}"}
                       for n in assets]}


def test_escolha_da_release():
    data = [_rel("v0.2.0", prerelease=True), _rel("v0.3.0", prerelease=True),
            _rel("v0.4.0", draft=True), _rel("v1.0.0-rc1", prerelease=True), _rel("nao-e-versao")]
    rels = update.parse_releases(data)
    assert [r.version for r in rels] == ["0.2.0", "0.3.0", "1.0.0-rc1"]       # sem rascunho nem tag inválida
    # toda 0.x vem marcada como pré-lançamento pelo fluxo de Release: isso NÃO a torna "versão de teste"
    assert update.newest(rels).version == "0.3.0"
    assert update.newest(rels, include_test=True).version == "1.0.0-rc1"


def test_prerelease_a_partir_da_1_0_e_versao_de_teste():
    rels = update.parse_releases([_rel("v1.0.0"), _rel("v1.1.0", prerelease=True)])
    assert update.newest(rels).version == "1.0.0"
    assert update.newest(rels, True).version == "1.1.0"
    assert update.newest([]) is None


def test_parse_sums():
    h = "a" * 64
    assert update.parse_sums(f"{h}  f4d.exe\n{h.upper()} *outro arquivo.zip\nlixo\n") == {
        "f4d.exe": h, "outro arquivo.zip": h}


# ------------------------------------------------------------------ endereços e redirecionamentos

def test_so_aceita_download_do_repositorio_por_https():
    ok = f"https://github.com/{update.REPO}/releases/download/v0.3.0/f4d-setup-0.3.0.exe"
    update._check_asset_url(ok)
    for bad in ["http://github.com/%s/releases/download/v1/a.exe" % update.REPO,
                "https://evil.example.com/%s/releases/download/v1/a.exe" % update.REPO,
                "https://github.com/outro/repo/releases/download/v1/a.exe",
                "https://github.com/%s/archive/main.zip" % update.REPO,
                "file:///C:/Windows/a.exe"]:
        with pytest.raises(update.UpdateError):
            update._check_asset_url(bad)


def test_redirecionamento_sem_https_e_recusado():
    handler = update._SafeRedirect(allow_http=False)
    req = urllib.request.Request("https://github.com/x")
    with pytest.raises(update.UpdateError):
        handler.redirect_request(req, None, 302, "Found", {}, "http://evil.example.com/a.exe")
    assert update._SafeRedirect(True).redirect_request(req, None, 302, "Found", {}, "http://127.0.0.1/a") is not None


# ------------------------------------------------------------------ como esta cópia foi instalada

def test_install_kind(tmp_path):
    exe = tmp_path / "f4d.exe"
    exe.write_bytes(b"x")
    assert update.install_kind(str(exe), frozen=False) == "source"
    assert update.install_kind(str(exe), frozen=True) == "standalone"
    (tmp_path / "unins000.exe").write_bytes(b"x")
    assert update.install_kind(str(exe), frozen=True) == "installer"


def test_install_kind_com_o_layout_real_do_instalador(tmp_path):
    """O desinstalador fica em {app}; o f4d.exe em {app}\\cli e o Formatador.exe em {app}\\app."""
    (tmp_path / "unins000.exe").write_bytes(b"x")
    for sub in ("cli", "app"):
        (tmp_path / sub).mkdir()
        exe = tmp_path / sub / "f4d.exe"
        exe.write_bytes(b"x")
        assert update.install_kind(str(exe), frozen=True) == "installer"


def test_install_kind_nao_confunde_avulso_ao_lado_de_outro_desinstalador(tmp_path):
    """Um f4d.exe avulso numa subpasta qualquer de um programa que tem desinstalador continua avulso."""
    (tmp_path / "unins000.exe").write_bytes(b"x")
    (tmp_path / "bin").mkdir()
    exe = tmp_path / "bin" / "f4d.exe"
    exe.write_bytes(b"x")
    assert update.install_kind(str(exe), frozen=True) == "standalone"


# ------------------------------------------------------------------ servidor falso

SETUP = b"MZ falso instalador " * 1000


class Fake:
    def __init__(self):
        self.tag = "v0.3.0"
        self.drafts = False
        self.sums = True
        self.sums_list_setup = True
        self.bad_hash = False
        self.assets = True
        self.setup_name = "f4d-setup-0.3.0.exe"
        self.releases_status = 200
        self.setup_content_length = None
        self.hits: list[str] = []


@pytest.fixture
def fake():
    state = Fake()

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _send(self, body: bytes, status=200, headers=None):
            self.send_response(status)
            for k, v in (headers or {}).items():
                self.send_header(k, v)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            state.hits.append(self.path)
            base = f"http://127.0.0.1:{self.server.server_address[1]}"
            if self.path.startswith("/releases"):
                if state.releases_status != 200:
                    return self._send(b"{}", state.releases_status)
                names = [state.setup_name, "SHA256SUMS.txt", "f4d.exe"] if state.assets else []
                data = [{"tag_name": "v0.2.0", "prerelease": True, "draft": False, "html_url": base + "/r/0.2.0",
                         "assets": []},
                        {"tag_name": state.tag, "prerelease": True, "draft": state.drafts, "html_url": base + "/r/new",
                         "assets": [{"name": n, "browser_download_url": f"{base}/dl/{n}"} for n in names]}]
                return self._send(json.dumps(data).encode())
            if self.path == "/dl/SHA256SUMS.txt":
                if not state.sums:
                    return self._send(b"", 404)
                digest = hashlib.sha256(SETUP).hexdigest()
                if state.bad_hash:
                    digest = "0" * 64
                lines = [f"{digest}  {state.setup_name}"] if state.sums_list_setup else [f"{'1' * 64}  outro.exe"]
                return self._send("\n".join(lines).encode())
            if self.path == f"/dl/{state.setup_name}":
                headers = {}
                if state.setup_content_length is not None:
                    headers["X-Test"] = "1"
                return self._send(SETUP, headers=headers)
            self._send(b"", 404)

    server = ThreadingHTTPServer(("127.0.0.1", 0), H)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    state.url = f"http://127.0.0.1:{server.server_address[1]}/releases"
    yield state
    server.shutdown()
    server.server_close()


def go(fake, *args, kind="installer", current="0.2.0", confirm=None, launched=None):
    calls = [] if launched is None else launched
    code = update.run(["--no-color", *args], api_url=fake.url, allow_http=True, kind=kind, current=current,
                      launch=calls.append, confirm=confirm)
    return code, calls


# ------------------------------------------------------------------ --check

def test_check_com_versao_nova_sai_1_e_nao_baixa_nada(fake, capsys):
    code, launched = go(fake, "--check")
    out = capsys.readouterr().out
    assert code == 1 and launched == []
    assert "0.3.0" in out and "0.2.0" in out and "f4d update" in out
    assert not any(h.startswith("/dl/") for h in fake.hits)


def test_check_na_versao_mais_recente_sai_0(fake, capsys):
    code, _ = go(fake, "--check", current="0.3.0")
    assert code == 0 and "mais recente" in capsys.readouterr().out


def test_versao_instalada_mais_nova_que_a_publicada(fake, capsys):
    code, _ = go(fake, "--check", current="0.9.0")
    assert code == 0 and "mais nova" in capsys.readouterr().out


def test_rascunho_nao_conta(fake, capsys):
    fake.drafts = True
    code, _ = go(fake, "--check")
    assert code == 0


def test_sem_internet_sai_2(capsys):
    code = update.run(["--check"], api_url="http://127.0.0.1:9/releases", allow_http=True)
    assert code == 2 and "erro:" in capsys.readouterr().err


def test_limite_de_acessos_do_github(fake, capsys):
    fake.releases_status = 403
    code, _ = go(fake, "--check")
    assert code == 2 and "limite" in capsys.readouterr().err


# ------------------------------------------------------------------ atualizar

def test_atualiza_confere_o_hash_e_inicia_o_instalador(fake, capsys):
    code, launched = go(fake, "--yes")
    out = capsys.readouterr().out
    assert code == 0 and len(launched) == 1
    path = Path(launched[0])
    assert path.name == "f4d-setup-0.3.0.exe" and path.read_bytes() == SETUP
    assert "Hash conferido" in out and "f4d -V" in out
    path.unlink()
    path.parent.rmdir()


def test_pergunta_e_aceita(fake):
    perguntas = []
    code, launched = go(fake, confirm=lambda q: perguntas.append(q) or True)
    assert code == 0 and len(launched) == 1
    assert "0.2.0" in perguntas[0] and "0.3.0" in perguntas[0]
    Path(launched[0]).unlink()
    Path(launched[0]).parent.rmdir()


def test_pergunta_e_recusa(fake, capsys):
    code, launched = go(fake, confirm=lambda q: False)
    assert code == 0 and launched == [] and "Nada foi feito" in capsys.readouterr().out
    assert not any(h.startswith("/dl/") for h in fake.hits)


def test_sem_terminal_e_sem_yes_nao_atualiza(fake, capsys, monkeypatch):
    monkeypatch.setattr("sys.stdin", None)
    code, launched = go(fake)
    assert code == 2 and launched == [] and "--yes" in capsys.readouterr().err


def test_hash_diferente_nao_instala_e_apaga_o_arquivo(fake, capsys):
    fake.bad_hash = True
    code, launched = go(fake, "--yes")
    assert code == 2 and launched == []
    assert "hash" in capsys.readouterr().err


def test_sem_sha256sums_nao_instala(fake, capsys):
    fake.sums = False
    code, launched = go(fake, "--yes")
    assert code == 2 and launched == []


def test_instalador_fora_do_sha256sums_nao_instala(fake, capsys):
    fake.sums_list_setup = False
    code, launched = go(fake, "--yes")
    assert code == 2 and launched == [] and "não lista" in capsys.readouterr().err


def test_release_sem_arquivos_nao_atualiza(fake, capsys):
    fake.assets = False
    code, launched = go(fake, "--yes")
    assert code == 2 and launched == []


def test_nome_de_arquivo_suspeito_e_ignorado(fake, capsys):
    fake.setup_name = "..\\..\\evil.exe"
    code, launched = go(fake, "--yes")
    assert code == 2 and launched == []


def test_arquivo_maior_que_o_limite(fake, capsys, monkeypatch):
    monkeypatch.setattr(update, "MAX_BYTES", 100)
    code, launched = go(fake, "--yes")
    assert code == 2 and launched == []


def test_falha_ao_iniciar_o_instalador(fake, capsys):
    def boom(path):
        raise OSError("bloqueado")
    code = update.run(["--yes", "--no-color"], api_url=fake.url, allow_http=True, kind="installer", launch=boom,
                      current="0.2.0")
    assert code == 2 and "bloqueado" in capsys.readouterr().err


@pytest.mark.parametrize("kind,trecho", [("standalone", "avulso"), ("source", "código-fonte")])
def test_copias_que_nao_se_atualizam_sozinhas_recebem_o_aviso(fake, capsys, kind, trecho):
    code, launched = go(fake, "--yes", kind=kind)
    out = capsys.readouterr().out
    assert code == 1 and launched == [] and trecho in out and "/r/new" in out
    assert not any(h.startswith("/dl/") for h in fake.hits)


# ------------------------------------------------------------------ ligação com a CLI

def test_cli_encaminha_a_palavra_update(monkeypatch):
    from formatador import cli
    seen = []
    monkeypatch.setattr(update, "run", lambda argv=None, **kw: seen.append(argv) or 7)
    assert cli.run("delphi", ["update", "--check"]) == 7
    assert cli.run("sql", ["update"]) == 7
    assert seen == [["--check"], []]


def test_arquivo_chamado_update_continua_sendo_formatado(tmp_path, monkeypatch, capsys):
    from formatador import cli
    monkeypatch.chdir(tmp_path)
    (tmp_path / "update").write_text("begin x:=1; end.", encoding="utf-8")
    monkeypatch.setattr(update, "run", lambda *a, **k: pytest.fail("não devia chamar o update"))
    assert cli.run("delphi", ["update"]) == 0
    assert "x := 1;" in capsys.readouterr().out


def test_ajuda_e_erro_em_portugues(capsys):
    with pytest.raises(SystemExit) as e:
        update.run(["--help"])
    assert e.value.code == 0
    assert "uso:" in capsys.readouterr().out
    with pytest.raises(SystemExit) as e:
        update.run(["--chek"])
    assert e.value.code == 2
    assert "quis dizer --check" in capsys.readouterr().err
