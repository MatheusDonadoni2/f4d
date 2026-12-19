"""Pastas de dados do usuário (compartilhadas pela interface e pela linha de comando)."""

from __future__ import annotations

import os
from pathlib import Path

APP_DIR_NAME = "FormatadorDelphiSQL"


def data_dir() -> Path:
    """Pasta com a configuração atual e os perfis do usuário.

    Pode ser trocada com a variável de ambiente ``FORMATADOR_HOME`` (útil em testes e uso portátil).
    """
    override = os.environ.get("FORMATADOR_HOME")
    if override:
        return Path(override)
    base = os.environ.get("APPDATA") or os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / APP_DIR_NAME


def current_config_path() -> Path:
    return data_dir() / "current.json"


def profiles_dir() -> Path:
    return data_dir() / "profiles"
