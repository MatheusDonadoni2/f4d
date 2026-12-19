"""Perfis do usuário: conjuntos de opções salvos por linguagem.

Só o perfil "Padrão" é embutido. Todos os outros são criados pelo usuário ou importados de arquivos JSON.
Cada perfil é um arquivo JSON no mesmo formato da exportação (com apenas a seção da sua linguagem).
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from . import schema
from .config import Config, ConfigError
from .paths import profiles_dir

DEFAULT_NAME = "Padrão"
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def slug(name: str) -> str:
    s = _BAD.sub("_", name).strip(" .")
    return s or "perfil"


def validate_name(name: str) -> str:
    name = name.strip()
    if not name:
        raise ConfigError("o nome do perfil não pode ficar vazio")
    if len(name) > 80:
        raise ConfigError("o nome do perfil é muito longo (máximo 80 caracteres)")
    if name.casefold() == DEFAULT_NAME.casefold():
        raise ConfigError(f"'{DEFAULT_NAME}' é o perfil embutido e não pode ser sobrescrito; escolha outro nome")
    return name


class ProfileStore:
    def __init__(self, base: Path | None = None):
        self.base = Path(base) if base else profiles_dir()

    def _dir(self, lang: str) -> Path:
        return self.base / lang

    def _entries(self, lang: str) -> list[tuple[str, Path]]:
        d = self._dir(lang)
        out: list[tuple[str, Path]] = []
        if not d.is_dir():
            return out
        for f in sorted(d.glob("*.json")):
            try:
                raw = json.loads(f.read_text(encoding="utf-8-sig"))
                name = str(raw.get("name") or f.stem) if isinstance(raw, dict) else f.stem
            except (OSError, json.JSONDecodeError):
                continue
            out.append((name, f))
        out.sort(key=lambda e: e[0].casefold())
        return out

    def names(self, lang: str) -> list[str]:
        """Nomes dos perfis do usuário (sem o Padrão)."""
        return [n for n, _ in self._entries(lang)]

    def _find(self, lang: str, name: str) -> Path | None:
        for n, p in self._entries(lang):
            if n.casefold() == name.casefold():
                return p
        return None

    def exists(self, lang: str, name: str) -> bool:
        return self._find(lang, name) is not None

    def unique_name(self, lang: str, name: str) -> str:
        base = name.strip() or "Importado"
        if base.casefold() == DEFAULT_NAME.casefold():
            base = "Importado"
        cand, k = base, 2
        while self.exists(lang, cand):
            cand = f"{base} ({k})"
            k += 1
        return cand

    def save(self, lang: str, name: str, cfg: Config) -> Path:
        name = validate_name(name)
        existing = self._find(lang, name)
        d = self._dir(lang)
        d.mkdir(parents=True, exist_ok=True)
        path = existing or self._free_path(d, name)
        snap = cfg.copy()
        snap.name = name
        snap.save(path, (lang,))
        return path

    def _free_path(self, d: Path, name: str) -> Path:
        p = d / f"{slug(name)}.json"
        k = 2
        while p.exists():
            p = d / f"{slug(name)}-{k}.json"
            k += 1
        return p

    def load(self, lang: str, name: str) -> dict:
        """Retorna ``{grupo: {chave: valor}}`` validado do perfil (o Padrão devolve os valores padrão)."""
        if name.casefold() == DEFAULT_NAME.casefold():
            return schema.defaults(lang)
        p = self._find(lang, name)
        if p is None:
            raise ConfigError(f"perfil não encontrado: {name!r}")
        cfg, _ = Config.load(p)
        return cfg.data[lang]

    def delete(self, lang: str, name: str) -> None:
        p = self._find(lang, name)
        if p is None:
            raise ConfigError(f"perfil não encontrado: {name!r}")
        p.unlink()

    def import_file(self, path: str | Path) -> tuple[list[tuple[str, str]], list[str]]:
        """Importa um JSON de configuração como perfil(is) novo(s).

        Retorna ([(linguagem, nome_criado)], avisos). Nunca sobrescreve perfis existentes.
        """
        p = Path(path)
        try:
            raw = json.loads(p.read_text(encoding="utf-8-sig"))
        except OSError as e:
            raise ConfigError(f"não foi possível ler {p}: {e}") from e
        except json.JSONDecodeError as e:
            raise ConfigError(f"JSON inválido em {p}: {e}") from e
        cfg, warns = Config.from_dict(raw)
        present = [l for l in schema.LANGUAGES if isinstance(raw, dict) and isinstance(raw.get(l), dict)]
        if not present:
            raise ConfigError('o arquivo não contém as seções "delphi" ou "sql"')
        base_name = str(raw.get("name") or p.stem)
        created: list[tuple[str, str]] = []
        for lang in present:
            name = self.unique_name(lang, base_name)
            self.save(lang, name, cfg)
            created.append((lang, name))
        return created, warns
