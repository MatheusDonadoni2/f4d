"""Configuração: carregar, salvar, validar e importar/exportar JSON."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

from . import schema

FORMAT_ID = "formatador-delphi-sql"
FORMAT_VERSION = 1
CONFIG_FILENAMES = ("formatador.json", ".formatador.json")

class ConfigError(Exception):
    pass


class Config:
    def __init__(self, data: dict | None = None, name: str = "Padrão"):
        self.name = name
        self.data: dict[str, dict[str, dict[str, Any]]] = {lang: schema.defaults(lang) for lang in schema.LANGUAGES}
        if data:
            for lang in schema.LANGUAGES:
                self._merge(lang, data.get(lang, {}), [])

    # -- construção -----------------------------------------------------
    @classmethod
    def default(cls) -> "Config":
        return cls()

    @classmethod
    def from_dict(cls, raw: Any) -> tuple["Config", list[str]]:
        warnings: list[str] = []
        if not isinstance(raw, dict):
            raise ConfigError("O arquivo de configuração deve conter um objeto JSON.")
        fmt = raw.get("format")
        if fmt not in (None, FORMAT_ID):
            warnings.append(f"campo 'format' inesperado: {fmt!r}")
        version = raw.get("version", FORMAT_VERSION)
        if not isinstance(version, int):
            warnings.append("campo 'version' inválido; assumindo 1")
        elif version > FORMAT_VERSION:
            warnings.append(f"versão {version} é mais nova que a suportada ({FORMAT_VERSION}); alguns campos podem ser ignorados")
        cfg = cls(name=str(raw.get("name", "Importado")))
        known = set(schema.LANGUAGES) | {"$schema", "format", "version", "name"}
        for k in raw:
            if k not in known:
                warnings.append(f"seção desconhecida ignorada: {k!r}")
        for lang in schema.LANGUAGES:
            section = raw.get(lang)
            if section is None:
                continue
            if not isinstance(section, dict):
                warnings.append(f"[{lang}] deve ser um objeto; ignorado")
                continue
            cfg._merge(lang, section, warnings)
        return cfg, warnings

    def _merge(self, lang: str, section: dict, warnings: list[str]) -> None:
        index = schema.option_index(lang)
        for group, items in section.items():
            if not isinstance(items, dict):
                warnings.append(f"[{lang}.{group}] deve ser um objeto; ignorado")
                continue
            for key, value in items.items():
                opt = index.get((group, key))
                if opt is None:
                    warnings.append(f"opção desconhecida ignorada: {lang}.{group}.{key}")
                    continue
                v, err = schema.coerce(opt, value)
                if err:
                    warnings.append(f"{lang}.{group}.{key}: {err}")
                self.data[lang][group][key] = v

    # -- acesso ---------------------------------------------------------
    def get(self, lang: str, group: str, key: str) -> Any:
        return self.data[lang][group][key]

    def set(self, lang: str, group: str, key: str, value: Any) -> None:
        opt = schema.option_index(lang)[(group, key)]
        v, err = schema.coerce(opt, value)
        if err and opt.type != "int":
            raise ConfigError(f"{lang}.{group}.{key}: {err}")
        self.data[lang][group][key] = v

    def options(self, lang: str) -> SimpleNamespace:
        """Acesso plano por nome (as chaves são únicas dentro de cada linguagem)."""
        flat: dict[str, Any] = {}
        for g in self.data[lang].values():
            flat.update(g)
        return SimpleNamespace(**flat)

    def reset(self, lang: str | None = None) -> None:
        for l in ([lang] if lang else schema.LANGUAGES):
            self.data[l] = schema.defaults(l)

    def apply_section(self, lang: str, section: dict) -> None:
        """Substitui as opções de ``lang`` pelo padrão + ``section`` (usado ao aplicar um perfil)."""
        self.reset(lang)
        self._merge(lang, section, [])

    def apply_overrides(self, lang: str, overrides: dict[str, str]) -> None:
        """Aplica ``chave=valor`` planos (ex.: ``wrap_column=100``)."""
        by_key = {o.key: o for o in schema.SCHEMAS[lang]}
        for key, raw in overrides.items():
            opt = by_key.get(key)
            if opt is None:
                raise ConfigError(f"opção desconhecida para {lang}: {key!r}")
            v, err = schema.coerce(opt, raw)
            if err and opt.type != "int":
                raise ConfigError(f"{key}: {err}")
            self.data[lang][opt.group][opt.key] = v

    def copy(self) -> "Config":
        c = Config(name=self.name)
        c.data = copy.deepcopy(self.data)
        return c

    def differs_from_default(self, lang: str) -> bool:
        return self.data[lang] != schema.defaults(lang)

    # -- serialização ---------------------------------------------------
    def to_dict(self, languages: tuple[str, ...] = schema.LANGUAGES) -> dict:
        out: dict[str, Any] = {
            "$schema": "formatador-config.schema.json",
            "format": FORMAT_ID,
            "version": FORMAT_VERSION,
            "name": self.name,
        }
        for lang in languages:
            out[lang] = copy.deepcopy(self.data[lang])
        return out

    def to_json(self, languages: tuple[str, ...] = schema.LANGUAGES) -> str:
        return json.dumps(self.to_dict(languages), indent=2, ensure_ascii=False) + "\n"

    def save(self, path: str | Path, languages: tuple[str, ...] = schema.LANGUAGES) -> None:
        Path(path).write_text(self.to_json(languages), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> tuple["Config", list[str]]:
        p = Path(path)
        try:
            text = p.read_text(encoding="utf-8-sig")
        except OSError as e:
            raise ConfigError(f"não foi possível ler {p}: {e}") from e
        try:
            raw = json.loads(text)
        except json.JSONDecodeError as e:
            raise ConfigError(f"JSON inválido em {p}: {e}") from e
        return cls.from_dict(raw)


def find_config_file(start: str | Path) -> Path | None:
    """Procura formatador.json subindo a partir de ``start``."""
    p = Path(start).resolve()
    if p.is_file():
        p = p.parent
    for folder in (p, *p.parents):
        for name in CONFIG_FILENAMES:
            cand = folder / name
            if cand.is_file():
                return cand
    return None
