"""Atualização do programa pela linha de comando: ``f4d update``.

Consulta as Releases do GitHub, baixa o instalador da versão mais nova, confere o hash com o ``SHA256SUMS.txt`` da
mesma Release e só então o executa. Só acessa a internet quando o comando é rodado.

Garantias:
* o endereço de download tem de ser ``https://github.com/<repositório>/releases/download/...``; redirecionamentos só
  são seguidos se também forem HTTPS;
* sem ``SHA256SUMS.txt``, ou com hash diferente, nada é executado;
* só instalações feitas pelo instalador se atualizam sozinhas; as outras recebem o aviso e o link.

O hash protege contra download corrompido. Contra uma Release adulterada no GitHub só ajudaria a assinatura de código.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable
from urllib.parse import urlparse

from . import __version__
from .termstyle import MODES, Style

REPO = "MatheusDonadoni2/f4d"
API_URL = f"https://api.github.com/repos/{REPO}/releases?per_page=30"
RELEASES_PAGE = f"https://github.com/{REPO}/releases"

EXIT_OK, EXIT_UPDATE, EXIT_ERROR = 0, 1, 2
TIMEOUT = 30
MAX_BYTES = 300 * 1024 * 1024
MAX_TEXT = 1024 * 1024
_SETUP_NAME = re.compile(r"^f4d-setup-[0-9A-Za-z.\-]+\.exe$")
_VERSION = re.compile(r"^v?(\d+)\.(\d+)\.(\d+)(?:-([0-9A-Za-z.\-]+))?$")


class UpdateError(Exception):
    """Falha esperada (rede, hash, endereço inesperado…); a mensagem já é para o usuário."""


# ---------------------------------------------------------------- versões

def parse_version(text: str) -> tuple | None:
    """Chave ordenável de ``0.3.0``, ``v1.2.3`` ou ``1.0.0-rc1``. ``None`` se não for uma versão."""
    m = _VERSION.match(text.strip())
    if not m:
        return None
    major, minor, patch, pre = int(m.group(1)), int(m.group(2)), int(m.group(3)), m.group(4)
    if pre is None:
        return (major, minor, patch, 1, ())
    parts = tuple((1, int(p)) if p.isdigit() else (0, p) for p in re.findall(r"\d+|[A-Za-z]+", pre))
    return (major, minor, patch, 0, parts)    # 1.0.0-rc1 < 1.0.0


@dataclass
class Release:
    tag: str
    version: str
    key: tuple
    test: bool                  # versão de teste (1.0.0-rc1) ou marcada como pré-lançamento a partir da 1.0
    url: str
    assets: dict[str, str] = field(default_factory=dict)   # nome -> endereço de download


def parse_releases(data) -> list[Release]:
    """Lista de Releases publicadas (sem rascunhos) a partir do JSON da API."""
    out: list[Release] = []
    if not isinstance(data, list):
        raise UpdateError("resposta inesperada do GitHub")
    for item in data:
        if not isinstance(item, dict) or item.get("draft"):
            continue
        tag = str(item.get("tag_name") or "")
        key = parse_version(tag)
        if key is None:
            continue
        # o fluxo de Release marca toda versão 0.x como "pré-lançamento"; isso é só "ainda em beta", não versão de teste
        test = bool(re.search(r"-", tag.lstrip("v"))) or (bool(item.get("prerelease")) and key[0] >= 1)
        assets = {}
        for a in item.get("assets") or []:
            if isinstance(a, dict) and a.get("name") and a.get("browser_download_url"):
                assets[str(a["name"])] = str(a["browser_download_url"])
        out.append(Release(tag, tag.lstrip("v"), key, test, str(item.get("html_url") or RELEASES_PAGE), assets))
    return out


def newest(releases: list[Release], include_test: bool = False) -> Release | None:
    pool = [r for r in releases if include_test or not r.test]
    return max(pool, key=lambda r: r.key, default=None)


# ---------------------------------------------------------------- rede

class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def __init__(self, allow_http: bool = False):
        self.allow_http = allow_http

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not self.allow_http and urlparse(newurl).scheme != "https":
            raise UpdateError("o GitHub redirecionou para um endereço sem HTTPS; recusei")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _opener(allow_http: bool) -> urllib.request.OpenerDirector:
    return urllib.request.build_opener(_SafeRedirect(allow_http))


def _request(url: str) -> urllib.request.Request:
    # nome genérico do cliente: nada sobre o usuário ou o projeto dele vai na requisição
    return urllib.request.Request(url, headers={"User-Agent": f"f4d-update/{__version__}",
                                                "Accept": "application/vnd.github+json, */*"})


def _check_asset_url(url: str, allow_http: bool = False) -> None:
    if allow_http:       # só os testes, com um servidor local
        return
    u = urlparse(url)
    if u.scheme != "https" or u.hostname != "github.com" or not u.path.startswith(f"/{REPO}/releases/download/"):
        raise UpdateError(f"endereço de download inesperado, não vou usar: {url}")


def _get_bytes(url: str, opener, limit: int) -> bytes:
    with opener.open(_request(url), timeout=TIMEOUT) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise UpdateError("resposta grande demais")
    return data


def fetch_releases(api_url: str = API_URL, allow_http: bool = False) -> list[Release]:
    opener = _opener(allow_http)
    try:
        return parse_releases(json.loads(_get_bytes(api_url, opener, MAX_TEXT).decode("utf-8")))
    except urllib.error.HTTPError as e:
        if e.code in (403, 429):
            raise UpdateError("o GitHub recusou a consulta (limite de acessos); tente de novo em alguns minutos") from e
        raise UpdateError(f"o GitHub respondeu {e.code}") from e
    except (urllib.error.URLError, OSError) as e:
        raise UpdateError(f"sem conexão com o GitHub ({getattr(e, 'reason', e)})") from e
    except ValueError as e:
        raise UpdateError("resposta inesperada do GitHub") from e


def parse_sums(text: str) -> dict[str, str]:
    """``SHA256SUMS.txt`` (``<hash>  <arquivo>``) -> {arquivo: hash em minúsculas}."""
    out = {}
    for line in text.splitlines():
        m = re.match(r"^([0-9a-fA-F]{64})\s+\*?(.+?)\s*$", line)
        if m:
            out[m.group(2)] = m.group(1).lower()
    return out


def download(url: str, dest: Path, allow_http: bool = False) -> str:
    """Baixa para ``dest`` e devolve o SHA-256 do que foi gravado."""
    opener = _opener(allow_http)
    digest = hashlib.sha256()
    done = 0
    try:
        with opener.open(_request(url), timeout=TIMEOUT) as r, dest.open("wb") as f:
            if int(r.headers.get("Content-Length") or 0) > MAX_BYTES:
                raise UpdateError("o arquivo é maior do que o esperado; cancelei")
            while True:
                chunk = r.read(1 << 16)
                if not chunk:
                    break
                done += len(chunk)
                if done > MAX_BYTES:
                    raise UpdateError("o arquivo é maior do que o esperado; cancelei")
                digest.update(chunk)
                f.write(chunk)
    except UpdateError:
        dest.unlink(missing_ok=True)
        raise
    except (urllib.error.URLError, OSError) as e:
        dest.unlink(missing_ok=True)
        raise UpdateError(f"falha ao baixar ({getattr(e, 'reason', e)})") from e
    return digest.hexdigest()


# ---------------------------------------------------------------- esta instalação

def install_kind(executable: str | None = None, frozen: bool | None = None) -> str:
    """``installer`` (feito pelo instalador), ``standalone`` (f4d.exe avulso) ou ``source`` (pip/código-fonte)."""
    if not (getattr(sys, "frozen", False) if frozen is None else frozen):
        return "source"
    folder = Path(executable or sys.executable).resolve().parent
    # O instalador põe o f4d.exe em {app}\cli e o Formatador.exe em {app}\app; o desinstalador fica em {app}.
    roots = [folder] + ([folder.parent] if folder.name.lower() in ("cli", "app") else [])
    return "installer" if any(any(r.glob("unins*.exe")) for r in roots) else "standalone"


def launch_installer(path: Path) -> None:
    """Inicia o instalador separado deste processo (ele precisa fechar o f4d em uso) e volta na hora."""
    flags = 0
    if os.name == "nt":
        flags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen([str(path), "/SILENT", "/SUPPRESSMSGBOXES", "/NORESTART"], creationflags=flags, close_fds=True,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _ask(question: str) -> bool:
    if not sys.stdin or not sys.stdin.isatty():
        raise UpdateError("não há terminal para perguntar; rode de novo com --yes para atualizar sem perguntar")
    return input(f"{question} [s/N] ").strip().lower() in ("s", "sim", "y", "yes")


# ---------------------------------------------------------------- comando

def _parser() -> argparse.ArgumentParser:
    from .cli import _Formatter, _Parser   # mesma ajuda e mesmas mensagens de erro em português do resto da CLI
    p = _Parser(
        prog="f4d update", add_help=False,
        usage="f4d update [--check] [--yes] [--pre]",
        description="Atualiza o programa para a versão mais nova publicada no GitHub.\n\n"
                    "  f4d update --check   só diz se há versão nova (saída 1 se houver), sem baixar nada\n"
                    "  f4d update           baixa, confere o hash e roda o instalador (pergunta antes)\n\n"
                    "Só quem instalou pelo instalador se atualiza sozinho. O f4d.exe avulso e o pacote portátil\n"
                    "recebem o aviso e o link para baixar. A internet só é usada quando você roda este comando.",
        formatter_class=_Formatter)
    g = p.add_argument_group("Opções")
    g.add_argument("--check", action="store_true", help="só verifica; não baixa nem instala")
    g.add_argument("-y", "--yes", action="store_true", help="não pergunta antes de atualizar")
    g.add_argument("--pre", action="store_true", help="considera também versões de teste (1.0.0-rc1)")
    g.add_argument("-q", "--quiet", action="store_true", help="só mostra erros")
    g.add_argument("--color", choices=MODES, default="auto", metavar="QUANDO", help="auto (padrão), always ou never")
    g.add_argument("--no-color", action="store_true", help="o mesmo que --color=never")
    g.add_argument("-h", "--help", action="help", help="mostra esta ajuda e sai")
    return p


def run(argv: list[str] | None = None, *, api_url: str = API_URL, allow_http: bool = False,
        launch: Callable[[Path], None] = launch_installer, kind: str | None = None,
        current: str = __version__, confirm: Callable[[str], bool] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    args = _parser().parse_args(argv)
    mode = "never" if args.no_color else args.color
    so, se = Style.for_stream(sys.stdout, mode), Style.for_stream(sys.stderr, mode)

    def say(msg: str = "") -> None:
        if not args.quiet:
            print(msg)

    def fail(msg: str) -> int:
        print(f"{se('erro:', 'bold', 'red')} {msg}", file=sys.stderr)
        return EXIT_ERROR

    mine = parse_version(current)
    try:
        releases = fetch_releases(api_url, allow_http)
        latest = newest(releases, args.pre)
        if latest is None or mine is None:
            say("Nenhuma versão publicada para comparar.")
            return EXIT_OK
        if latest.key <= mine:
            hint = ""
            if not args.pre and (t := newest(releases, True)) is not None and t.key > mine:
                hint = f" Existe a versão de teste {t.version}; use --pre para considerá-la."
            say(so(f"Você já está na versão mais recente ({current}).", "green") + hint
                if latest.key == mine else f"Sua versão ({current}) é mais nova que a última publicada ({latest.version}).")
            return EXIT_OK

        say(f"{so('Nova versão disponível:', 'bold')} {so(latest.version, 'green')} (você tem {current})")
        say(f"Notas e arquivos: {latest.url}")
        if args.check:
            say("Para atualizar: f4d update")
            return EXIT_UPDATE

        how = kind or install_kind()
        if how != "installer":
            if how == "standalone":
                say("Esta cópia é o f4d.exe avulso, que não se atualiza sozinho. Baixe a nova no endereço acima.")
            else:
                say("Esta cópia não veio do instalador (código-fonte ou pip). Atualize pelo mesmo meio que instalou, "
                    "ou baixe o instalador no endereço acima.")
            return EXIT_UPDATE

        setup = next((n for n in latest.assets if _SETUP_NAME.match(n) and latest.version in n), None) \
            or next((n for n in latest.assets if _SETUP_NAME.match(n)), None)
        if setup is None or "SHA256SUMS.txt" not in latest.assets:
            raise UpdateError("a Release não tem o instalador ou o SHA256SUMS.txt; não vou atualizar sem conferir o hash")
        _check_asset_url(latest.assets[setup], allow_http)
        _check_asset_url(latest.assets["SHA256SUMS.txt"], allow_http)

        if not args.yes and not (confirm or _ask)(f"Atualizar de {current} para {latest.version}?"):
            say("Nada foi feito.")
            return EXIT_OK

        try:
            sums_text = _get_bytes(latest.assets["SHA256SUMS.txt"], _opener(allow_http), MAX_TEXT)
        except (urllib.error.URLError, OSError) as e:
            raise UpdateError(f"não consegui baixar o SHA256SUMS.txt ({getattr(e, 'reason', e)}); "
                              "não vou instalar sem conferir o hash") from e
        sums = parse_sums(sums_text.decode("utf-8", "replace"))
        if setup not in sums:
            raise UpdateError(f"o SHA256SUMS.txt não lista {setup}; não vou instalar sem conferir o hash")
        folder = Path(tempfile.mkdtemp(prefix="f4d-update-"))
        dest = folder / setup
        say(f"Baixando {setup}...")
        got = download(latest.assets[setup], dest, allow_http)
        if got != sums[setup]:
            dest.unlink(missing_ok=True)
            raise UpdateError("o hash do arquivo baixado não bate com o SHA256SUMS.txt; apaguei o arquivo e não instalei nada")
        say(so("Hash conferido.", "green"))
        try:
            launch(dest)
        except OSError as e:
            raise UpdateError(f"não consegui iniciar o instalador ({e}). Ele está em {dest}") from e
        say(f"Instalador iniciado. Ele fecha o f4d, atualiza para {latest.version} e termina sozinho em instantes.")
        say("Abra um novo terminal e confira com: f4d -V")
        return EXIT_OK
    except UpdateError as e:
        return fail(str(e))
