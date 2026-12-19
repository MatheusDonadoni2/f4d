import json

import pytest

from formatador.core.config import Config, ConfigError
from formatador.core.profiles import DEFAULT_NAME, ProfileStore


def make(**sql):
    cfg = Config.default()
    for k, v in sql.items():
        cfg.apply_overrides("sql", {k: str(v)})
    return cfg


def test_only_default_exists_at_first():
    store = ProfileStore()
    assert store.names("sql") == [] and store.names("delphi") == []
    assert store.load("sql", DEFAULT_NAME) == Config.default().data["sql"]


def test_save_load_delete_roundtrip():
    store = ProfileStore()
    store.save("sql", "Meu estilo", make(keyword_case="lower", comma_position="leading"))
    assert store.names("sql") == ["Meu estilo"] and store.names("delphi") == []
    data = store.load("sql", "meu ESTILO")  # nome sem diferenciar maiúsculas
    assert data["casing"]["keyword_case"] == "lower" and data["lists"]["comma_position"] == "leading"
    store.save("sql", "Meu estilo", make(keyword_case="upper"))  # sobrescreve
    assert store.names("sql") == ["Meu estilo"]
    assert store.load("sql", "Meu estilo")["casing"]["keyword_case"] == "upper"
    store.delete("sql", "Meu estilo")
    assert store.names("sql") == []
    with pytest.raises(ConfigError):
        store.delete("sql", "Meu estilo")


def test_default_cannot_be_overwritten_and_bad_names():
    store = ProfileStore()
    for bad in ("Padrão", "padrão", "", "   "):
        with pytest.raises(ConfigError):
            store.save("sql", bad, Config.default())
    store.save("sql", 'a/b:c*?"<>|', Config.default())  # caracteres inválidos em arquivo são tratados
    assert store.names("sql") == ['a/b:c*?"<>|']


def test_same_slug_does_not_collide():
    store = ProfileStore()
    store.save("sql", "a/b", make(keyword_case="lower"))
    store.save("sql", "a\\b", make(keyword_case="preserve"))
    assert sorted(store.names("sql")) == ["a/b", "a\\b"]
    assert store.load("sql", "a/b")["casing"]["keyword_case"] == "lower"


def test_profile_file_is_a_valid_export(tmp_path):
    store = ProfileStore()
    path = store.save("delphi", "X", Config.default())
    raw = json.loads(path.read_text(encoding="utf-8"))
    assert raw["name"] == "X" and "delphi" in raw and "sql" not in raw
    cfg, warns = Config.load(path)
    assert warns == []


def test_import_file_creates_profiles_and_never_overwrites(tmp_path):
    exported = tmp_path / "e.json"
    cfg = Config(name="Time A")
    cfg.apply_overrides("sql", {"keyword_case": "lower"})
    cfg.apply_overrides("delphi", {"indent_size": "4"})
    cfg.save(exported)
    store = ProfileStore()
    created, warns = store.import_file(exported)
    assert sorted(created) == [("delphi", "Time A"), ("sql", "Time A")]
    created2, _ = store.import_file(exported)  # segunda vez: nome novo, nada sobrescrito
    assert sorted(created2) == [("delphi", "Time A (2)"), ("sql", "Time A (2)")]
    assert store.load("delphi", "Time A")["indentation"]["indent_size"] == 4


def test_import_only_one_language_and_name_padrao(tmp_path):
    f = tmp_path / "so_sql.json"
    f.write_text(json.dumps({"name": "Padrão", "sql": {"casing": {"keyword_case": "lower"}}}), encoding="utf-8")
    store = ProfileStore()
    created, _ = store.import_file(f)
    assert created == [("sql", "Importado")]
    assert store.names("delphi") == []


def test_import_errors(tmp_path):
    store = ProfileStore()
    bad = tmp_path / "bad.json"
    bad.write_text("{oops", encoding="utf-8")
    with pytest.raises(ConfigError):
        store.import_file(bad)
    empty = tmp_path / "empty.json"
    empty.write_text("{}", encoding="utf-8")
    with pytest.raises(ConfigError):
        store.import_file(empty)
    with pytest.raises(ConfigError):
        store.import_file(tmp_path / "nao_existe.json")


def test_corrupt_profile_file_is_ignored(tmp_path):
    store = ProfileStore()
    store.save("sql", "Bom", Config.default())
    (store.base / "sql" / "lixo.json").write_text("{nao e json", encoding="utf-8")
    assert store.names("sql") == ["Bom"]
