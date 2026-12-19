"""Imprime as notas de uma versão a partir do CHANGELOG.md (usado pelo workflow de release).

Uso:  python scripts/notas_da_versao.py 0.1.0
"""
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def notes_for(version: str, changelog: str) -> str:
    """Texto entre o título ``## [versão]`` e o próximo ``## [``. Vazio se a versão não existir."""
    lines = changelog.replace("\r\n", "\n").split("\n")
    start = next((i for i, l in enumerate(lines) if re.match(rf"##\s*\[{re.escape(version)}\]", l)), None)
    if start is None:
        return ""
    end = next((i for i in range(start + 1, len(lines)) if lines[i].startswith("## [")), len(lines))
    return "\n".join(lines[start + 1:end]).strip()


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print(__doc__, file=sys.stderr)
        return 2
    text = notes_for(argv[0], (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"))
    if not text:
        print(f"erro: a versão {argv[0]} não está no CHANGELOG.md", file=sys.stderr)
        return 1
    print(text)
    return 0


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    raise SystemExit(main(sys.argv[1:]))
