import json

import pytest

from formatador.core import schema
from formatador.core.config import Config, ConfigError, find_config_file


def test_defaults_cover_every_option():
    cfg = Config.default()
    for lang in schema.LANGUAGES:
        for opt in schema.SCHEMAS[lang]:
            assert cfg.get(lang, opt.group, opt.key) == opt.default


def test_keys_unique_per_language():
    for lang in schema.LANGUAGES:
        keys = [o.key for o in schema.SCHEMAS[lang]]
        assert len(keys) == len(set(keys)), lang


def test_roundtrip(tmp_path):
    cfg = Config.default()
    cfg.set("sql", "casing", "keyword_case", "lower")
    cfg.set("delphi", "indentation", "indent_size", 4)
    p = tmp_path / "c.json"
    cfg.save(p)
    loaded, warns = Config.load(p)
    assert warns == []
    assert loaded.data == cfg.data
    raw = json.loads(p.read_text(encoding="utf-8"))
    assert raw["format"] == "formatador-delphi-sql" and raw["version"] == 1


def test_partial_file_keeps_defaults():
    cfg, warns = Config.from_dict({"sql": {"casing": {"keyword_case": "lower"}}})
    assert warns == []
    assert cfg.get("sql", "casing", "keyword_case") == "lower"
    assert cfg.get("delphi", "indentation", "indent_size") == 2


def test_invalid_values_warn_and_fall_back():
    cfg, warns = Config.from_dict({
        "delphi": {"indentation": {"indent_size": "abc", "bogus": 1}, "nogroup": {"x": 1}},
        "sql": {"casing": {"keyword_case": "weird"}},
        "extra": {},
    })
    assert len(warns) >= 4
    assert cfg.get("delphi", "indentation", "indent_size") == 2
    assert cfg.get("sql", "casing", "keyword_case") == "upper"


def test_out_of_range_is_clamped():
    cfg, warns = Config.from_dict({"delphi": {"indentation": {"indent_size": 999}}})
    assert cfg.get("delphi", "indentation", "indent_size") == 16
    assert warns


def test_not_an_object_is_error():
    with pytest.raises(ConfigError):
        Config.from_dict([1, 2])


def test_bad_json_file(tmp_path):
    p = tmp_path / "x.json"
    p.write_text("{oops", encoding="utf-8")
    with pytest.raises(ConfigError):
        Config.load(p)


def test_no_builtin_presets_only_default():
    import formatador.core.config as config_module
    assert not hasattr(config_module, "PRESETS")
    cfg = Config.default()
    cfg.set("sql", "casing", "keyword_case", "lower")
    cfg.apply_section("sql", {})  # perfil vazio = padrão
    assert cfg.get("sql", "casing", "keyword_case") == "upper"


def test_overrides():
    cfg = Config.default()
    cfg.apply_overrides("delphi", {"wrap_column": "100", "use_tabs": "true", "keyword_case": "upper"})
    assert cfg.get("delphi", "line_breaks", "wrap_column") == 100
    assert cfg.get("delphi", "indentation", "use_tabs") is True
    with pytest.raises(ConfigError):
        cfg.apply_overrides("delphi", {"nao_existe": "1"})
    with pytest.raises(ConfigError):
        cfg.apply_overrides("delphi", {"begin_style": "xxx"})


def test_find_config_file(tmp_path):
    (tmp_path / "a" / "b").mkdir(parents=True)
    cfgfile = tmp_path / "formatador.json"
    cfgfile.write_text("{}", encoding="utf-8")
    assert find_config_file(tmp_path / "a" / "b") == cfgfile


def test_json_schema_is_serializable():
    s = schema.json_schema()
    json.dumps(s)
    assert "delphi" in s["properties"] and "sql" in s["properties"]
