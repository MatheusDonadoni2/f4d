import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))


@pytest.fixture(autouse=True)
def isolated_home(tmp_path, monkeypatch):
    """Nenhum teste lê ou grava os perfis/configurações reais do usuário."""
    home = tmp_path / "_home"
    monkeypatch.setenv("FORMATADOR_HOME", str(home))
    return home
