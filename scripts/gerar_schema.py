"""Gera ``schema/formatador-config.schema.json`` a partir do esquema de opções.

Uso:  python scripts/gerar_schema.py          (grava o arquivo)
      python scripts/gerar_schema.py --check  (sai com 1 se o arquivo estiver desatualizado)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from formatador.core import schema  # noqa: E402

TARGET = ROOT / "schema" / "formatador-config.schema.json"


def render() -> str:
    return json.dumps(schema.json_schema(), indent=2, ensure_ascii=False) + "\n"


def main(argv: list[str]) -> int:
    text = render()
    if "--check" in argv:
        current = TARGET.read_text(encoding="utf-8") if TARGET.exists() else ""
        if current.replace("\r\n", "\n") != text:
            print(f"desatualizado: {TARGET.relative_to(ROOT)} (rode: python scripts/gerar_schema.py)", file=sys.stderr)
            return 1
        return 0
    TARGET.parent.mkdir(exist_ok=True)
    TARGET.write_text(text, encoding="utf-8", newline="\n")
    print(f"gravado: {TARGET.relative_to(ROOT)}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
