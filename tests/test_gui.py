import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication, QInputDialog, QLabel, QMessageBox  # noqa: E402

from formatador.core.config import Config  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def win(app):
    from formatador.gui.app import MainWindow
    w = MainWindow()
    w.show()
    yield w
    w.close()


def test_two_tabs_format_both_languages(win):
    d, s = win.tab_widgets["delphi"], win.tab_widgets["sql"]
    d.editor.setPlainText("begin x:=1; end.")
    assert d.format_now()
    assert d.editor.toPlainText() == "begin\n  x := 1;\nend.\n"
    win.show_tab("sql")
    s.editor.setPlainText("select a from t")
    assert s.format_now()
    assert s.editor.toPlainText() == "SELECT a\nFROM t\n"


def test_only_default_profile_is_builtin(win):
    for lang in ("delphi", "sql"):
        combo = win.tab_widgets[lang].panel.profile_combo
        assert [combo.itemText(i) for i in range(combo.count())] == ["Padrão"]


def test_every_schema_option_has_a_control(win):
    from formatador.core import schema
    for lang in schema.LANGUAGES:
        assert set(win.tab_widgets[lang].panel._widgets) == {(o.group, o.key) for o in schema.SCHEMAS[lang]}


def test_create_apply_and_delete_profile(win, monkeypatch):
    s = win.tab_widgets["sql"].panel
    box = s._widgets[("casing", "keyword_case")]
    box.setCurrentIndex(box.findData("lower"))
    assert s.is_dirty() and win.cfg.get("sql", "casing", "keyword_case") == "lower"
    monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("Meu SQL", True)))
    s.save_as()
    assert s.store.names("sql") == ["Meu SQL"] and not s.is_dirty() and s.active == "Meu SQL"
    s.select_profile("Padrão")
    assert win.cfg.get("sql", "casing", "keyword_case") == "upper" and box.currentData() == "upper"
    s.select_profile("Meu SQL")
    assert box.currentData() == "lower"
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    s.delete_profile()
    assert s.store.names("sql") == []


def test_export_then_import_makes_new_profile(win, tmp_path):
    spin = win.tab_widgets["delphi"].panel._widgets[("indentation", "indent_size")]
    spin.setValue(4)
    out = tmp_path / "exp.json"
    assert win.export_config_path(out, ("delphi", "sql"))
    win.cfg.reset()
    win.refresh_panels()
    assert spin.value() == 2
    assert win.import_config_path(out)
    assert spin.value() == 4
    assert win.tab_widgets["delphi"].panel.store.names("delphi") == ["Importado"]


def test_state_is_persisted_in_home(win, isolated_home):
    win.on_config_changed()
    assert (isolated_home / "current.json").is_file()
    assert Config.load(isolated_home / "current.json")[1] == []


def test_theme_switch_and_filter(win):
    for mode in ("dark", "light", "auto"):
        win.apply_theme(mode)
    panel = win.tab_widgets["sql"].panel
    win.show_tab("sql")
    panel.filter.setText("vírgula")
    assert any(sec.isVisible() for sec in panel._sections.values())
    assert not panel.empty.isVisible()
    panel.filter.setText("zzzz")
    assert panel.empty.isVisible()
    panel.filter.setText("")


def test_popup_builds_for_every_option_and_marks_current(win):
    from formatador.core import schema
    from formatador.gui.popup import ExamplePopup
    for lang in schema.LANGUAGES:
        panel = win.tab_widgets[lang].panel
        pop = ExamplePopup(win)
        for opt in schema.SCHEMAS[lang]:
            current = win.cfg.data[lang][opt.group][opt.key]
            assert pop.build(lang, opt, current), opt.key
            texts = [w.text() for w in pop.findChildren(QLabel)]
            assert opt.label in texts
        assert panel.popup is None  # só é criado ao passar o mouse


def test_hover_shows_and_leave_hides_popup(win):
    from PySide6.QtTest import QTest
    win.show_tab("sql")
    panel = win.tab_widgets["sql"].panel
    panel._sections["lists"].force(True)
    QTest.qWait(30)
    row = next(r for _, r, g in panel._rows if r.opt.key == "comma_position")
    panel._row_entered(row)
    assert panel.popup is None or not panel.popup.isVisible()  # só depois do atraso
    panel._show_example()  # simula o fim do atraso
    assert panel.popup is not None and panel.popup.isVisible()
    # alterar o valor com o popup aberto atualiza a marca "atual"
    combo = panel._widgets[("lists", "comma_position")]
    before = panel.popup.key
    combo.setCurrentIndex(combo.findData("leading"))
    assert panel.popup.key != before and panel.popup.key[-1] == "leading"
    panel._row_left(row)
    assert not panel.popup.isVisible()


def test_popup_hides_on_filter_and_when_panel_hidden(win):
    win.show_tab("delphi")
    panel = win.tab_widgets["delphi"].panel
    panel._sections["indentation"].force(True)
    row = next(r for _, r, g in panel._rows if r.opt.key == "use_tabs")
    panel._hover_row = row
    panel._show_example()
    assert panel.popup.isVisible()
    panel.filter.setText("tab")
    assert not panel.popup.isVisible()
    panel._hover_row = row
    panel._show_example()
    win.set_panels_visible(False)
    assert not panel.popup.isVisible()
    win.set_panels_visible(True)


def test_line_count_uses_singular_and_plural(win):
    d = win.tab_widgets["delphi"]
    d.editor.setPlainText("x")
    assert d.pos_label.text().endswith("1 linha")
    d.editor.setPlainText("a\nb\nc")
    assert d.pos_label.text().endswith("3 linhas")


def test_application_has_an_icon(app):
    from formatador.gui.appicon import SIZES, app_icon
    icon = app_icon()
    assert not icon.isNull()
    assert all(not icon.pixmap(s).isNull() for s in (16, 32, 256)) and len(SIZES) == 7
