"""Interface de linha de comando: ``f4d`` (Delphi), ``fmtsql`` (SQL) e ``formatador`` (pela extensão)."""

from __future__ import annotations

import argparse
import difflib
import subprocess
import sys
from pathlib import Path, PureWindowsPath

from . import __version__
from .core import schema
from .core.config import Config, ConfigError, find_config_file
from .core.profiles import DEFAULT_NAME, ProfileStore
from .core.engine import format_text
from .core.textio import SourceText, decode_bytes, encode_text, read_source, write_source
from .termstyle import MODES, Style, colorize_diff

EXTENSIONS = {
    "delphi": {".pas", ".dpr", ".dpk", ".inc", ".dpkw", ".lpr"},
    "sql": {".sql", ".ddl", ".dml", ".prc", ".fnc", ".pks", ".pkb", ".vw", ".trg"},
}
LANG_NAMES = {"delphi": "Delphi", "sql": "SQL"}
SKIP_DIRS = {".git", ".svn", ".hg", "__history", "__recovery", "node_modules", ".venv", "Win32", "Win64"}

EXIT_OK, EXIT_CHANGES, EXIT_ERROR = 0, 1, 2


REPO_URL = "https://github.com/MatheusDonadoni2/f4d"


def _plural(n: int, one: str, many: str) -> str:
    return f"{n} {one if n == 1 else many}"


def _examples(prog: str, lang: str | None) -> str:
    """Exemplos que abrem a ajuda: os usos mais comuns primeiro."""
    sample = "script.sql" if lang == "sql" else "Unit1.pas"
    folder = "scripts" if lang == "sql" else "src"
    pipe_lang = "" if lang else "sql "
    rows = [
        (f"{prog} {sample}", "mostra o resultado na tela (um arquivo)"),
        (f"{prog} {folder} --check", "lista o que mudaria (saída 1 se algo mudar)"),
        (f"{prog} {sample} --diff", "mostra o que mudaria, linha a linha"),
        (f"{prog} {folder} --write", "formata a pasta inteira, gravando nos arquivos"),
        (f"... | {prog} {pipe_lang}-", "formata o que vem pela entrada padrão"),
    ]
    rows.append((f"{prog} --changed --write", "formata só o que mudou no git"))
    rows.append((f"{prog} update", "atualiza o programa (veja `update --help`)"))
    if lang == "delphi":
        rows.append(("f4d sql script.sql", "o mesmo comando formata SQL"))
    width = max(len(cmd) for cmd, _ in rows) + 3
    return "\n".join(f"  {cmd.ljust(width)}{what}" for cmd, what in rows)


class _Formatter(argparse.RawDescriptionHelpFormatter):
    def add_usage(self, usage, actions, groups, prefix=None):
        return super().add_usage(usage, actions, groups, "uso: " if prefix is None else prefix)


def _translate_error(parser: argparse.ArgumentParser, message: str) -> str:
    """Mensagens do argparse em português; para opções com erro de digitação, sugere a mais parecida."""
    import re

    m = re.match(r"unrecognized arguments: (.*)$", message)
    if m:
        known = [o for o in parser._option_string_actions if o.startswith("--")]
        lines = []
        for tok in m.group(1).split():
            if not tok.startswith("-"):
                lines.append(f"argumento inesperado: {tok}")
                continue
            name = tok.split("=", 1)[0]
            close = difflib.get_close_matches(name, known, n=1, cutoff=0.6)
            lines.append(f"opção desconhecida: {tok}" + (f" (quis dizer {close[0]}?)" if close else ""))
        return "\n".join(lines)
    m = re.match(r"argument (.+?): expected one argument$", message)
    if m:
        return f"{m.group(1)} precisa de um valor"
    m = re.match(r"argument (.+?): not allowed with argument (.+)$", message)
    if m:
        return f"{m.group(1)} e {m.group(2)} não podem ser usados juntos"
    return message


class _Parser(argparse.ArgumentParser):
    def error(self, message):  # noqa: D401 - sobrescreve o do argparse
        text = _translate_error(self, message)
        label = Style.for_stream(sys.stderr)("erro:", "bold", "red")
        print("\n".join(f"{label} {line}" for line in text.splitlines()), file=sys.stderr)
        print(f"Para ver as opções: {self.prog} --help", file=sys.stderr)
        raise SystemExit(EXIT_ERROR)


def _build_parser(lang: str | None) -> argparse.ArgumentParser:
    prog = {"delphi": "f4d", "sql": "fmtsql"}.get(lang or "", "formatador")
    what = LANG_NAMES.get(lang or "", "Delphi e SQL")
    p = _Parser(
        prog=prog,
        usage=f"{prog} [opções] ARQUIVO_OU_PASTA...",
        add_help=False,
        description=f"Formata código {what}, pela linha de comando.\n\nExemplos:\n{_examples(prog, lang)}",
        epilog="Qual configuração vale para cada arquivo, nesta ordem:\n"
               "  1. a que você passar com -c;\n"
               "  2. o formatador.json (ou .formatador.json) mais próximo, na pasta do arquivo ou nas pastas acima\n"
               "     (só o mais próximo vale, sem mistura com os de cima);\n"
               "  3. os padrões embutidos.\n"
               "Por cima disso entram -p (perfil) e -C (opções avulsas). --which-config mostra qual vale.\n"
               "\n"
               "Códigos de saída: 0 = tudo certo, 1 = --check achou arquivos que mudariam, 2 = erro.\n"
               f"Documentação e problemas: {REPO_URL}",
        formatter_class=_Formatter,
    )

    files = p.add_argument_group("O que formatar")
    files.add_argument("paths", nargs="*", metavar="ARQUIVO_OU_PASTA",
                       help="arquivos ou pastas (pastas entram em todas as subpastas); '-' lê da entrada padrão")
    files.add_argument("-r", "--recursive", action="store_true", help=argparse.SUPPRESS)  # já é o padrão
    files.add_argument("--no-recursive", action="store_true",
                       help="em pastas, só os arquivos da própria pasta, sem as subpastas")
    scope = files.add_mutually_exclusive_group()
    scope.add_argument("--changed", action="store_true",
                       help="só os arquivos que o git mostra como alterados, preparados ou novos (a partir da pasta atual)")
    scope.add_argument("--staged", action="store_true",
                       help="só os arquivos já preparados no git (git add); bom para o hook de pré-commit")
    files.add_argument("--ext", action="append", default=[], metavar=".EXT",
                       help="extensões extras ao varrer pastas (pode repetir)")
    files.add_argument("--encoding", help="força a codificação de leitura (padrão: detecta UTF-8/BOM/cp1252)")

    what_do = p.add_argument_group("O que fazer (sem nenhuma, mostra o resultado na tela)")
    mode = what_do.add_mutually_exclusive_group()
    mode.add_argument("-w", "--write", action="store_true", help="grava o resultado no próprio arquivo")
    mode.add_argument("--check", action="store_true",
                      help="não altera nada: lista o que mudaria e sai com 1 se houver algo (bom para CI)")
    mode.add_argument("--diff", action="store_true", help="mostra o que mudaria, em formato unified diff")
    what_do.add_argument("--backup", action="store_true", help="com --write, guarda uma cópia .bak do original")

    cfg = p.add_argument_group("Configuração")
    cfg.add_argument("--init", action="store_true",
                     help="cria um formatador.json com todas as opções nesta pasta (não sobrescreve um existente)")
    cfg.add_argument("-c", "--config", metavar="ARQ",
                     help="usa este arquivo JSON em todos os arquivos (padrão: o formatador.json mais próximo)")
    cfg.add_argument("--no-config", action="store_true",
                     help="ignora todo formatador.json e usa os padrões embutidos (-c, -p e -C continuam valendo)")
    cfg.add_argument("-p", "--profile", metavar="NOME",
                     help="aplica um perfil salvo na janela, antes das opções avulsas (veja --list-profiles)")
    cfg.add_argument("-C", dest="overrides", action="append", default=[], metavar="CHAVE=VALOR",
                     help="muda uma opção só desta vez, ex.: -C wrap_column=100 (pode repetir)")

    info = p.add_argument_group("Consultar (não formatam nada)")
    info.add_argument("--which-config", action="store_true",
                      help="mostra qual configuração vale para cada arquivo")
    info.add_argument("--list-options", action="store_true", help="lista todas as opções e seus valores padrão")
    info.add_argument("--list-profiles", action="store_true", help="lista os perfis criados na janela")
    info.add_argument("--dump-config", action="store_true",
                      help="imprime em JSON a configuração que valeria (ótimo para criar o formatador.json)")
    info.add_argument("--validate-config", metavar="ARQ", help="confere se um arquivo de configuração está correto")

    other = p.add_argument_group("Outros")
    other.add_argument("-q", "--quiet", action="store_true", help="só mostra erros")
    other.add_argument("--color", choices=MODES, default="auto", metavar="QUANDO",
                       help="cores nas mensagens e no --diff: auto (padrão: só em terminal; respeita NO_COLOR), "
                            "always ou never. O código formatado nunca é colorido")
    other.add_argument("--no-color", action="store_true", help="o mesmo que --color=never")
    other.add_argument("--no-safety", action="store_true",
                       help="desliga a checagem que devolve o original se algo além de espaços e maiúsculas mudar")
    other.add_argument("-V", "--version", action="version", version=f"%(prog)s {__version__}",
                       help="mostra a versão e sai")
    other.add_argument("-h", "--help", action="help", help="mostra esta ajuda e sai")
    return p


def _concise_help(parser: argparse.ArgumentParser) -> None:
    """Ajuda curta, para quando o comando é chamado sem nada: o que é, exemplos e onde ver o resto."""
    print(parser.format_usage().rstrip(), file=sys.stderr)
    print(file=sys.stderr)
    print(parser.description, file=sys.stderr)
    print(file=sys.stderr)
    print(f"Todas as opções: {parser.prog} --help", file=sys.stderr)


def _lang_for(path: Path, forced: str | None, extra_exts: set[str]) -> str | None:
    if forced:
        return forced
    ext = path.suffix.lower()
    for lang, exts in EXTENSIONS.items():
        if ext in exts:
            return lang
    return None


def _collect(paths: list[str], recursive: bool, forced: str | None, extra: set[str]) -> tuple[list[tuple[Path, str]], list[str]]:
    files: list[tuple[Path, str]] = []
    errors: list[str] = []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            it = p.rglob("*") if recursive else p.glob("*")
            for f in sorted(it):
                if not f.is_file() or any(part in SKIP_DIRS for part in f.relative_to(p).parts[:-1]):
                    continue
                lang = _lang_for(f, forced, extra)
                if lang is None and f.suffix.lower() in extra and forced:
                    lang = forced
                if lang and (forced is None or f.suffix.lower() in EXTENSIONS[lang] | extra):
                    files.append((f, lang))
        elif p.is_file():
            lang = _lang_for(p, forced, extra)
            other = next((l for l in EXTENSIONS if l != forced and p.suffix.lower() in EXTENSIONS[l]), None) if forced else None
            if lang is None:
                errors.append(f"{p}: extensão desconhecida; diga a linguagem antes do arquivo "
                              f"('delphi ARQUIVO' ou 'sql ARQUIVO')")
            elif other and p.suffix.lower() not in extra:
                errors.append(f"{p}: parece {LANG_NAMES[other]}, mas o comando é de {LANG_NAMES[forced]}; "
                              + ("use 'fmtsql ARQUIVO' ou 'f4d sql ARQUIVO'" if other == "sql"
                                 else "use 'f4d ARQUIVO' ou 'fmtsql delphi ARQUIVO'"))
            else:
                files.append((p, lang))
        else:
            errors.append(f"{p}: arquivo ou pasta não encontrado")
    return files, errors


class GitError(Exception):
    """Falha ao perguntar ao git quais arquivos mudaram."""


def _git(*args: str) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(["git", *args], capture_output=True)
    except FileNotFoundError:
        raise GitError("o git não foi encontrado; instale-o ou deixe de usar --changed/--staged") from None


def _git_names(*args: str) -> list[str]:
    r = _git(*args)
    if r.returncode != 0:
        lines = r.stderr.decode("utf-8", "replace").strip().splitlines()
        raise GitError(lines[-1] if lines else f"git {args[0]} falhou")
    return [n.decode("utf-8", "replace") for n in r.stdout.split(b"\0") if n]


def _git_changed(staged: bool) -> list[str]:
    """Arquivos alterados (ou só os preparados), relativos à pasta atual e só dela para baixo.

    Sem ``staged``: o que mudou desde o último commit (preparado ou não) mais os arquivos novos que o git ainda não
    conhece. Arquivos apagados ficam de fora.
    """
    if _git("rev-parse", "--is-inside-work-tree").returncode != 0:
        raise GitError("esta pasta não está em um repositório git")
    if staged:
        return _git_names("diff", "--cached", "--name-only", "-z", "--diff-filter=ACMR", "--relative")
    if _git("rev-parse", "--verify", "-q", "HEAD").returncode == 0:
        names = _git_names("diff", "--name-only", "-z", "--diff-filter=ACMR", "--relative", "HEAD")
    else:  # repositório sem nenhum commit ainda: vale tudo que já está no índice
        names = _git_names("ls-files", "-z", "--cached")
    names += _git_names("ls-files", "-z", "--others", "--exclude-standard")
    return list(dict.fromkeys(names))


def _wanted(path: Path, lang: str | None, extra: set[str]) -> bool:
    ext = path.suffix.lower()
    return any(ext in EXTENSIONS[l] or ext in extra for l in ([lang] if lang else list(EXTENSIONS)))


def _resolve_config_path(args, anchor: Path | None) -> Path | None:
    """Arquivo de configuração de um arquivo/pasta: -c, ou o mais próximo subindo as pastas, ou nenhum."""
    if args.config:
        return Path(args.config)
    if args.no_config or anchor is None:
        return None
    found = find_config_file(anchor)
    # um formatador.json vazio (ex.: acabou de ser criado por "--dump-config > formatador.json") não vale como configuração
    if found is not None and found.stat().st_size == 0:
        return None
    return found


def _build_config(args, cfg_path: Path | None, lang_hint: str | None, cache: dict) -> tuple[Config, list[str]]:
    """Carrega o arquivo (ou os padrões), aplica --profile e -C. Os avisos só vêm na primeira vez de cada arquivo."""
    key = (str(cfg_path) if cfg_path else None, lang_hint)
    if key in cache:
        return cache[key], []
    warnings: list[str] = []
    if cfg_path is not None:
        cfg, warnings = Config.load(cfg_path)
    else:
        cfg = Config.default()
    langs = [lang_hint] if lang_hint else list(schema.LANGUAGES)
    if args.profile:
        store = ProfileStore()
        applied = False
        for lang in langs:
            if args.profile.casefold() == DEFAULT_NAME.casefold() or store.exists(lang, args.profile):
                cfg.apply_section(lang, store.load(lang, args.profile))
                applied = True
        if not applied:
            raise ConfigError(f"perfil desconhecido: {args.profile!r} (veja --list-profiles)")
    for ov in args.overrides:
        if "=" not in ov:
            raise ConfigError(f"use -C CHAVE=VALOR (recebido {ov!r})")
        k, value = ov.split("=", 1)
        k = k.strip()
        done = False
        for lang in langs:
            if any(o.key == k for o in schema.SCHEMAS[lang]):
                cfg.apply_overrides(lang, {k: value.strip()})
                done = True
        if not done:
            raise ConfigError(f"opção desconhecida: {k!r} (veja --list-options)")
    cache[key] = cfg
    return cfg, warnings


def _config_source(args, cfg_path: Path | None) -> str:
    base = str(cfg_path.resolve()) if cfg_path else "padrões embutidos (nenhum formatador.json encontrado)"
    if cfg_path is not None and args.config:
        base += "  (-c)"
    extra = []
    if args.profile:
        extra.append(f"perfil {args.profile!r}")
    if args.overrides:
        extra.append("-C " + " ".join(args.overrides))
    return base + (" + " + " + ".join(extra) if extra else "")


def exit_code_for_listing(errors: list[str]) -> int:
    return EXIT_ERROR if errors else EXIT_OK


def _print_options(lang: str | None, st: Style | None = None) -> None:
    st = st or Style(False)
    for l in ([lang] if lang else schema.LANGUAGES):
        print(st(f"[{LANG_NAMES[l]}]", "bold"))
        for g, opts in schema.groups(l):
            print(f"  {st(schema.GROUP_LABELS.get(g, g), 'bold', 'cyan')}  {st(f'({g})', 'dim')}")
            for o in opts:
                if o.type == "enum":
                    vals = "|".join(o.choice_values())
                elif o.type == "int":
                    vals = f"{o.min}..{o.max}"
                else:
                    vals = "true|false"
                print(f"    {st(o.key, 'bold')} = {json_val(o.default)}   {st(f'# {o.label} [{vals}]', 'dim')}")
        print()


def json_val(v) -> str:
    import json
    return json.dumps(v, ensure_ascii=False)


def run(lang: str | None, argv: list[str] | None = None) -> int:
    # antes do parse: a ajuda e os erros também saem em UTF-8, mesmo redirecionados
    sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None
    sys.stderr.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stderr, "reconfigure") else None
    # 'f4d update ...': atualiza o programa (a menos que exista um arquivo ou pasta chamado "update")
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw[:1] == ["update"] and not Path("update").exists():
        from . import update
        return update.run(raw[1:])
    parser = _build_parser(lang)
    args = parser.parse_args(argv)
    paths = list(args.paths)
    color_mode = "never" if args.no_color else args.color
    so = Style.for_stream(sys.stdout, color_mode)   # cada fluxo decide sozinho
    se = Style.for_stream(sys.stderr, color_mode)

    def err(msg: str) -> None:
        print(f"{se('erro:', 'bold', 'red')} {msg}", file=sys.stderr)

    def warn(msg: str, label: str = "aviso:") -> None:
        print(f"{se(label, 'yellow')} {msg}", file=sys.stderr)

    # 'f4d sql script.sql', 'fmtsql delphi Unit1.pas', 'formatador sql -': a palavra manda, a menos que exista
    # um arquivo ou pasta com esse nome
    if paths and paths[0] in LANG_NAMES and not Path(paths[0]).exists():
        lang = paths.pop(0)

    if args.list_profiles:
        store = ProfileStore()
        for l in ([lang] if lang else schema.LANGUAGES):
            print(so(f"[{LANG_NAMES[l]}]", "bold") + " " + ", ".join([DEFAULT_NAME, *store.names(l)]))
        return EXIT_OK
    if args.list_options:
        _print_options(lang, so)
        return EXIT_OK
    if args.validate_config:
        try:
            cfg, warns = Config.load(args.validate_config)
        except ConfigError as e:
            err(f"{e}")
            return EXIT_ERROR
        for w in warns:
            warn(f"{w}", "aviso:")
        print(so("configuração válida", "green") + (f" ({len(warns)} aviso(s))" if warns else ""))
        return EXIT_OK

    if args.init:
        target = Path("formatador.json")
        if target.exists():
            print(f"erro: {target.resolve()} já existe; nada foi alterado. Edite-o ou apague-o antes.", file=sys.stderr)
            return EXIT_ERROR
        target.write_text(Config.default().to_json(schema.LANGUAGES), encoding="utf-8")
        print(f"criado: {target.resolve()}\nEdite as opções que quiser: ele vale para esta pasta e as subpastas.")
        return EXIT_OK

    extra = {e.lower() if e.startswith(".") else "." + e.lower() for e in args.ext}

    if args.changed or args.staged:
        flag = "--staged" if args.staged else "--changed"
        if paths == ["-"]:
            err(f"{flag} não combina com a entrada padrão ('-')")
            return EXIT_ERROR
        try:
            changed = _git_changed(args.staged)
        except GitError as e:
            err(f"{e}")
            return EXIT_ERROR
        scopes = [Path(x).resolve() for x in paths]  # se você também passou pastas/arquivos, vale só a interseção
        picked = []
        for name in changed:
            fp = Path(name)
            if not fp.is_file() or not _wanted(fp, lang, extra):
                continue
            real = fp.resolve()
            if scopes and not any(real == sc or sc in real.parents for sc in scopes):
                continue
            picked.append(name)
        if not picked:
            if not args.quiet:
                what = " ou ".join(LANG_NAMES[l] for l in ([lang] if lang else EXTENSIONS))
                print(f"nenhum arquivo {what} {'preparado' if args.staged else 'alterado'} no git", file=sys.stderr)
            return EXIT_OK
        paths = picked

    cfg_cache: dict = {}
    anchor = Path(paths[0]) if paths and paths[0] != "-" and Path(paths[0]).exists() else Path.cwd()
    try:
        cfg, cfg_warnings = _build_config(args, _resolve_config_path(args, anchor), lang, cfg_cache)
    except ConfigError as e:
        err(f"{e}")
        return EXIT_ERROR
    # avisos do arquivo de configuração do primeiro caminho: aqui só quando ele é o que vale (dump/entrada padrão);
    # com arquivos, cada configuração avisa uma vez ao ser usada
    if not args.quiet and (args.dump_config or paths == ["-"]):
        for w in cfg_warnings:
            warn(f"{w}", "aviso (config):")

    if args.dump_config:
        print(cfg.to_json(tuple([lang]) if lang else schema.LANGUAGES), end="")
        return EXIT_OK

    if not paths:
        _concise_help(parser)
        return EXIT_ERROR

    # ---- entrada padrão
    if paths == ["-"]:
        if args.which_config:
            origin = _config_source(args, _resolve_config_path(args, Path.cwd()))
            print(f"(entrada padrão)  {so('<-', 'dim')}  {so(origin, 'cyan')}")
            return EXIT_OK
        if lang is None:
            err("com '-' informe a linguagem: 'delphi -' ou 'sql -'")
            return EXIT_ERROR
        data = sys.stdin.buffer.read()
        src = decode_bytes(data, args.encoding)
        res = format_text(lang, src.text, cfg, safety=not args.no_safety)
        for w in res.warnings:
            warn(f"{w}", "aviso:")
        if not res.ok:
            err("; ".join(res.warnings))
            sys.stdout.buffer.write(data)
            return EXIT_ERROR
        if args.check:
            return EXIT_CHANGES if res.changed else EXIT_OK
        sys.stdout.buffer.write(encode_text(res.text, src, cfg.get(lang, "file", "line_ending")))
        return EXIT_OK

    files, errors = _collect(paths, not args.no_recursive, lang, extra)
    for e in errors:
        err(f"{e}")
    if not files:
        if not errors:
            print("nenhum arquivo para formatar", file=sys.stderr)
        return EXIT_ERROR

    if args.which_config:
        for path, flang in files:
            try:
                origin = _config_source(args, _resolve_config_path(args, path))
                print(f"{path}  {so('<-', 'dim')}  {so(origin, 'cyan')}")
            except OSError as e:
                err(f"{path}: {e}")
        return exit_code_for_listing(errors)

    explicit_mode = args.write or args.check or args.diff
    if not explicit_mode and len(files) > 1:
        err("vários arquivos — use --write, --check ou --diff")
        return EXIT_ERROR

    exit_code = EXIT_ERROR if errors else EXIT_OK
    changed_count = failed = 0
    written = 0
    for path, flang in files:
        try:
            file_cfg, file_warnings = _build_config(args, _resolve_config_path(args, path), flang, cfg_cache)
            if not args.quiet:
                for w in file_warnings:
                    warn(f"{path}: {w}", "aviso (config):")
            src: SourceText = read_source(path, args.encoding)
        except (OSError, ConfigError) as e:
            err(f"{path}: {e}")
            failed += 1
            continue
        res = format_text(flang, src.text, file_cfg, safety=not args.no_safety)
        if not res.ok:
            err(f"{path}: {'; '.join(res.warnings)}")
            failed += 1
            continue
        if not args.quiet:
            for w in res.warnings:
                warn(f"{path}: {w}", "aviso:")
        if res.changed:
            changed_count += 1
        if args.check:
            if res.changed and not args.quiet:
                print(f"{so('seria alterado:', 'yellow')} {path}")
        elif args.diff:
            if res.changed:
                diff = difflib.unified_diff(src.text.splitlines(keepends=True), res.text.splitlines(keepends=True),
                                            fromfile=str(path), tofile=f"{path} (formatado)")
                sys.stdout.writelines(colorize_diff(diff, so))
        elif args.write:
            if res.changed:
                if args.backup:
                    Path(str(path) + ".bak").write_bytes(Path(path).read_bytes())
                try:
                    write_source(path, res.text, src, file_cfg.get(flang, "file", "line_ending"))
                except OSError as e:
                    err(f"{path}: {e}")
                    failed += 1
                    continue
                written += 1
                if not args.quiet:
                    print(f"{so('formatado:', 'green')} {path}")
            elif not args.quiet:
                print(so(f"sem alterações: {path}", "dim"))
        else:
            sys.stdout.buffer.write(encode_text(res.text, src, file_cfg.get(flang, "file", "line_ending")))

    if failed:
        return EXIT_ERROR
    if args.check and changed_count:
        if not args.quiet:
            verb = "seria alterado" if changed_count == 1 else "seriam alterados"
            print(se(f"{_plural(changed_count, 'arquivo', 'arquivos')} {verb}. "
                     f"Para aplicar, rode o mesmo comando com --write no lugar de --check.", "yellow"), file=sys.stderr)
        return EXIT_CHANGES
    if not args.quiet and not errors:
        if args.check:
            print(se(f"tudo certo: {_plural(len(files), 'arquivo já está formatado', 'arquivos já estão formatados')}",
                     "green"), file=sys.stderr)
        elif args.write:
            print(f"{_plural(written, 'arquivo formatado', 'arquivos formatados')}, "
                  f"{len(files) - written} sem alterações", file=sys.stderr)
            if args.staged and written:
                print("Os arquivos mudaram na pasta de trabalho, não no que estava preparado: "
                      "rode 'git add' neles para incluir no commit.", file=sys.stderr)
    return exit_code


def main_delphi(argv: list[str] | None = None) -> int:
    code = run("delphi", argv)
    raise SystemExit(code)


def main_sql(argv: list[str] | None = None) -> int:
    code = run("sql", argv)
    raise SystemExit(code)


def main_auto(argv: list[str] | None = None) -> int:
    code = run(None, argv)
    raise SystemExit(code)


def program_name(argv0: str | None = None) -> str:
    """Nome do executável sem pasta nem extensão, em minúsculas (``f4d``, ``fmtsql``…)."""
    value = argv0 if argv0 is not None else sys.argv[0]
    return PureWindowsPath(value).stem.lower()


def main_by_name(argv: list[str] | None = None, argv0: str | None = None) -> int:
    """Escolhe o modo pelo nome do executável: ``f4d`` formata Delphi, ``fmtsql`` formata SQL.

    Usado pelo executável avulso (PyInstaller), que é um único arquivo copiado com os dois nomes.
    Qualquer outro nome (``formatador``…) detecta a linguagem pela extensão, como ``formatador``.
    """
    name = program_name(argv0)
    if name == "f4d":
        return main_delphi(argv)
    if name == "fmtsql":
        return main_sql(argv)
    return main_auto(argv)


if __name__ == "__main__":  # pragma: no cover
    main_auto()
