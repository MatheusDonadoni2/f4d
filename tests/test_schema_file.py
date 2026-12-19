"""O JSON Schema versionado em schema/ tem que refletir as opções do código."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_schema_file_is_up_to_date():
    p = subprocess.run([sys.executable, str(ROOT / "scripts" / "gerar_schema.py"), "--check"],
                       capture_output=True, text=True)
    assert p.returncode == 0, p.stderr
