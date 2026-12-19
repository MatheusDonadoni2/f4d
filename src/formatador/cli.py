"""Interface de linha de comando: ``f4d``, ``fmtsql`` e ``formatador``."""

from __future__ import annotations

import argparse
import difflib
import sys
from pathlib import Path

from . import __version__
from .core import schema
from .core.config import Config, ConfigError, find_config_file
from .core.profiles import DEFAULT_NAME, ProfileStore
from .core.engine import format_text
from .core.textio import SourceText, decode_bytes, encode_text, read_source, write_source

EXTENSIONS = {
    "delphi": {".pas", ".dpr", ".dpk", ".inc", ".dpkw", ".lpr"},
    "sql": {".sql", ".ddl", ".dml", ".prc", ".fnc", ".pks", ".pkb", ".vw", ".trg"},
}
LANG_NAMES = {"delphi": "Delphi", "sql": "SQL"}
SKIP_DIRS = {".git", ".svn", ".hg", "__history", "__recovery", "node_modules", ".venv", "Win32", "Win64"}

EXIT_OK, EXIT_CHANGES, EXIT_ERROR = 0, 1, 2


def _build_parser(lang: str | None) -> argparse.ArgumentParser:
    prog = {"delphi": "f4d", "sql": "fmtsql"}.get(lang or "", "formatador")
    what = LANG_NAMES.get(lang or "", "Delphi e SQL")
    p = argparse.ArgumentParser(
        prog=prog,
        description=f"Formata código {what}. Sem --write/--check/--diff, imprime o resultado na saída padrão "
                    f"(um único arquivo).",
        epilog="Configuração usada em cada arquivo, em ordem: -c ARQ; senão o formatador.json (ou .formatador.json) mais "
               "próximo, procurado na pasta do ARQUIVO e depois em cada pasta acima (a configuração mais próxima "
               "vale sozinha, não há mistura com as de pastas acima); senão os padrões embutidos. --profile e -C são "
               "aplicados por cima. Na entrada padrão ('-') a busca começa na pasta atual. Use --which-config para "
               "ver qual vale para cada arquivo e --no-config para ignorar todo formatador.json.\n"
               "Códigos de saída: 0 = ok, 1 = --check encontrou arquivos que seriam alterados, 2 = erro.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("paths", nargs="*", help="arquivos ou pastas ('-' lê da entrada padrão)")
    p.add_argument("-r", "--recursive", action="store_true", help="entra em subpastas")
    mode = p.add_mutually_exclusive_group()
    mode.add_argument("-w", "--write", action="store_true", help="grava o resultado no próprio arquivo")
    mode.add_argument("--check", action="store_true", help="não altera nada; sai com 1 se algum arquivo mudaria")
    mode.add_argument("--diff", action="store_true", help="mostra as diferenças em formato unified diff")
    p.add_argument("-c", "--config", metavar="ARQ", help="arquivo de configuração JSON, usado em todos os arquivos "
                                                         "(padrão: formatador.json procurado na pasta de cada "
                                                         "arquivo e acima)")
    p.add_argument("--no-config", action="store_true",
                   help="não procura formatador.json: usa os padrões embutidos (-c, --profile e -C continuam valendo)")
    p.add_argument("--which-config", action="store_true",
                   help="mostra qual configuração vale para cada arquivo e sai, sem formatar")
    p.add_argument("-C", dest="overrides", action="append", default=[], metavar="CHAVE=VALOR",
                   help="sobrescreve uma opção (ex.: -C wrap_column=100); pode repetir")
    p.add_argument("-p", "--profile", metavar="NOME",
                   help="aplica um perfil salvo na interface antes das opções (veja --list-profiles)")
    p.add_argument("--ext", action="append", default=[], metavar=".EXT", help="extensões extras ao varrer pastas")
    p.add_argument("--encoding", help="força a codificação de leitura (padrão: detecta UTF-8/BOM/cp1252)")
    p.add_argument("--backup", action="store_true", help="com --write, guarda cópia .bak do original")
    p.add_argument("--no-safety", action="store_true", help="desliga a checagem de segurança de tokens")
    p.add_argument("-q", "--quiet", action="store_true", help="só mostra erros")
    p.add_argument("--list-options", action="store_true", help="lista todas as opções e valores padrão")
    p.add_argument("--list-profiles", action="store_true", help="lista os perfis do usuário (além do Padrão)")
    p.add_argument("--dump-config", action="store_true", help="imprime a configuração efetiva em JSON")
    p.add_argument("--validate-config", metavar="ARQ", help="valida um arquivo de configuração e sai")
    p.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return p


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
            if lang is None:
                errors.append(f"{p}: extensão desconhecida (use 'formatador delphi|sql ARQUIVO')")
            else:
                files.append((p, lang))
        else:
            errors.append(f"{p}: arquivo ou pasta não encontrado")
    return files, errors


def _resolve_config_path(args, anchor: Path | None) -> Path | None:
    """Arquivo de configuração de um arquivo/pasta: -c, ou o mais próximo subindo as pastas, ou nenhum."""
    if args.config:
        return Path(args.config)
    if args.no_config or anchor is None:
        return None
    return find_config_file(anchor)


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


def _print_options(lang: str | None) -> None:
    for l in ([lang] if lang else schema.LANGUAGES):
        print(f"[{LANG_NAMES[l]}]")
        for g, opts in schema.groups(l):
            print(f"  {schema.GROUP_LABELS.get(g, g)}  ({g})")
            for o in opts:
                if o.type == "enum":
                    vals = "|".join(o.choice_values())
                elif o.type == "int":
                    vals = f"{o.min}..{o.max}"
                else:
                    vals = "true|false"
                print(f"    {o.key} = {json_val(o.default)}   # {o.label} [{vals}]")
        print()


def json_val(v) -> str:
    import json
    return json.dumps(v, ensure_ascii=False)


def run(lang: str | None, argv: list[str] | None = None) -> int:
    parser = _build_parser(lang)
    args = parser.parse_args(argv)
    sys.stdout.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stdout, "reconfigure") else None
    sys.stderr.reconfigure(encoding="utf-8", errors="replace") if hasattr(sys.stderr, "reconfigure") else None
    paths = list(args.paths)

    # 'formatador delphi arquivo' / 'formatador sql arquivo'
    if lang is None and paths and paths[0] in ("delphi", "sql"):
        lang = paths.pop(0)

    if args.list_profiles:
        store = ProfileStore()
        for l in ([lang] if lang else schema.LANGUAGES):
            print(f"[{LANG_NAMES[l]}] " + ", ".join([DEFAULT_NAME, *store.names(l)]))
        return EXIT_OK
    if args.list_options:
        _print_options(lang)
        return EXIT_OK
    if args.validate_config:
        try:
            cfg, warns = Config.load(args.validate_config)
        except ConfigError as e:
            print(f"erro: {e}", file=sys.stderr)
            return EXIT_ERROR
        for w in warns:
            print(f"aviso: {w}", file=sys.stderr)
        print("configuração válida" + (f" ({len(warns)} aviso(s))" if warns else ""))
        return EXIT_OK

    cfg_cache: dict = {}
    anchor = Path(paths[0]) if paths and paths[0] != "-" and Path(paths[0]).exists() else Path.cwd()
    try:
        cfg, cfg_warnings = _build_config(args, _resolve_config_path(args, anchor), lang, cfg_cache)
    except ConfigError as e:
        print(f"erro: {e}", file=sys.stderr)
        return EXIT_ERROR
    # avisos do arquivo de configuração do primeiro caminho: aqui só quando ele é o que vale (dump/entrada padrão);
    # com arquivos, cada configuração avisa uma vez ao ser usada
    if not args.quiet and (args.dump_config or paths == ["-"]):
        for w in cfg_warnings:
            print(f"aviso (config): {w}", file=sys.stderr)

    if args.dump_config:
        print(cfg.to_json(tuple([lang]) if lang else schema.LANGUAGES), end="")
        return EXIT_OK

    if not paths:
        parser.print_usage(sys.stderr)
        print("erro: informe arquivos/pastas ou '-' para a entrada padrão", file=sys.stderr)
        return EXIT_ERROR

    extra = {e.lower() if e.startswith(".") else "." + e.lower() for e in args.ext}

    # ---- entrada padrão
    if paths == ["-"]:
        if args.which_config:
            print(f"(entrada padrão)  <-  {_config_source(args, _resolve_config_path(args, Path.cwd()))}")
            return EXIT_OK
        if lang is None:
            print("erro: com '-' informe a linguagem: formatador delphi - | formatador sql -", file=sys.stderr)
            return EXIT_ERROR
        data = sys.stdin.buffer.read()
        src = decode_bytes(data, args.encoding)
        res = format_text(lang, src.text, cfg, safety=not args.no_safety)
        for w in res.warnings:
            print(f"aviso: {w}", file=sys.stderr)
        if not res.ok:
            print("erro: " + "; ".join(res.warnings), file=sys.stderr)
            sys.stdout.buffer.write(data)
            return EXIT_ERROR
        if args.check:
            return EXIT_CHANGES if res.changed else EXIT_OK
        sys.stdout.buffer.write(encode_text(res.text, src, cfg.get(lang, "file", "line_ending")))
        return EXIT_OK

    files, errors = _collect(paths, args.recursive, lang, extra)
    for e in errors:
        print(f"erro: {e}", file=sys.stderr)
    if not files:
        if not errors:
            print("nenhum arquivo para formatar", file=sys.stderr)
        return EXIT_ERROR

    if args.which_config:
        for path, flang in files:
            try:
                print(f"{path}  <-  {_config_source(args, _resolve_config_path(args, path))}")
            except OSError as e:
                print(f"erro: {path}: {e}", file=sys.stderr)
        return exit_code_for_listing(errors)

    explicit_mode = args.write or args.check or args.diff
    if not explicit_mode and len(files) > 1:
        print("erro: vários arquivos — use --write, --check ou --diff", file=sys.stderr)
        return EXIT_ERROR

    exit_code = EXIT_ERROR if errors else EXIT_OK
    changed_count = failed = 0
    for path, flang in files:
        try:
            file_cfg, file_warnings = _build_config(args, _resolve_config_path(args, path), flang, cfg_cache)
            if not args.quiet:
                for w in file_warnings:
                    print(f"aviso (config): {path}: {w}", file=sys.stderr)
            src: SourceText = read_source(path, args.encoding)
        except (OSError, ConfigError) as e:
            print(f"erro: {path}: {e}", file=sys.stderr)
            failed += 1
            continue
        res = format_text(flang, src.text, file_cfg, safety=not args.no_safety)
        if not res.ok:
            print(f"erro: {path}: {'; '.join(res.warnings)}", file=sys.stderr)
            failed += 1
            continue
        if not args.quiet:
            for w in res.warnings:
                print(f"aviso: {path}: {w}", file=sys.stderr)
        if res.changed:
            changed_count += 1
        if args.check:
            if res.changed and not args.quiet:
                print(f"seria alterado: {path}")
        elif args.diff:
            if res.changed:
                diff = difflib.unified_diff(src.text.splitlines(keepends=True), res.text.splitlines(keepends=True),
                                            fromfile=str(path), tofile=f"{path} (formatado)")
                sys.stdout.writelines(diff)
        elif args.write:
            if res.changed:
                if args.backup:
                    Path(str(path) + ".bak").write_bytes(Path(path).read_bytes())
                try:
                    write_source(path, res.text, src, file_cfg.get(flang, "file", "line_ending"))
                except OSError as e:
                    print(f"erro: {path}: {e}", file=sys.stderr)
                    failed += 1
                    continue
                if not args.quiet:
                    print(f"formatado: {path}")
            elif not args.quiet:
                print(f"sem alterações: {path}")
        else:
            sys.stdout.buffer.write(encode_text(res.text, src, file_cfg.get(flang, "file", "line_ending")))

    if failed:
        return EXIT_ERROR
    if args.check and changed_count:
        if not args.quiet:
            print(f"{changed_count} arquivo(s) seriam alterados", file=sys.stderr)
        return EXIT_CHANGES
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
    return Path(argv0 if argv0 is not None else sys.argv[0]).stem.lower()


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
