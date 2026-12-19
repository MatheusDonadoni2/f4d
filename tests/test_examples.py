import pytest

from formatador.core import examples, schema

ALL = [(lang, o) for lang in schema.LANGUAGES for o in schema.SCHEMAS[lang]]
IDS = [f"{lang}.{o.group}.{o.key}" for lang, o in ALL]


@pytest.mark.parametrize("lang,opt", ALL, ids=IDS)
def test_every_option_has_an_example(lang, opt):
    r = examples.render(lang, opt.group, opt.key)
    assert r is not None, "opção sem exemplo antes/depois"
    assert r.source.strip()


@pytest.mark.parametrize("lang,opt", ALL, ids=IDS)
def test_values_produce_visibly_different_results(lang, opt):
    r = examples.render(lang, opt.group, opt.key)
    texts = [v.text for v in r.variants]
    if opt.key == "dialect":  # reservado: sem efeito hoje, e o exemplo diz isso
        assert texts == [] and r.note and "Reservado" in r.note
        return
    assert len(texts) >= 2
    assert len(set(texts)) > 1, f"o exemplo não mostra diferença: {texts}"
    for t in texts:
        assert t.strip()
        assert max(len(line) for line in t.split("\n")) <= 52, "linha longa demais para o popup"


@pytest.mark.parametrize("lang,opt", ALL, ids=IDS)
def test_examples_cover_all_values(lang, opt):
    r = examples.render(lang, opt.group, opt.key)
    if opt.type == "enum" and opt.key != "dialect":
        assert [v.value for v in r.variants] == [v for v, _ in opt.choices]
    if opt.type == "bool":
        assert [v.value for v in r.variants] == [True, False]


def test_no_example_for_unknown_option():
    assert examples.render("sql", "nope", "nada") is None


def test_examples_match_real_behaviour():
    r = examples.render("sql", "lists", "comma_position")
    by = {v.value: v.text for v in r.variants}
    assert by["trailing"] == "SELECT\n    a,\n    b,\n    c\nFROM t"
    assert by["leading"] == "SELECT\n    a\n    , b\n    , c\nFROM t"


def test_tabs_and_line_ends_are_made_visible():
    r = examples.render("delphi", "indentation", "use_tabs")
    assert "→" in {v.value: v.text for v in r.variants}[True]
    r = examples.render("delphi", "file", "final_newline")
    by = {v.value: v.text for v in r.variants}
    assert by[True].endswith("[fim]") and by[True].count("↵") == 3
    assert by[False].endswith("end.[fim]") and by[False].count("↵") == 2
