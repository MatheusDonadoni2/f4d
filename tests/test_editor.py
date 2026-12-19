import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtWidgets import QApplication  # noqa: E402


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ed(app):
    from formatador.gui.editor import CodeEditor
    e = CodeEditor()
    e.resize(500, 300)
    e.show()
    yield e
    e.close()


def levels(ed):
    return [ed.block_level(ed.document().findBlockByNumber(i)) for i in range(ed.blockCount())]


def test_levels_follow_indent_unit(ed):
    ed.set_indent(2)
    ed.setPlainText("begin\n  A;\n  if X then\n  begin\n    B;\n  end;\nend.")
    assert levels(ed) == [0, 1, 1, 1, 2, 1, 0]
    ed.set_indent(4)
    ed.setPlainText("begin\n    A;\n        B;\nend.")
    assert levels(ed) == [0, 1, 2, 0]


def test_tabs_count_as_tab_width(ed):
    ed.set_indent(4, 4)
    ed.setPlainText("begin\n\tA;\n\t\tB;\nend.")
    assert levels(ed) == [0, 1, 2, 0]


def test_blank_line_inherits_the_smaller_neighbour_level(ed):
    ed.set_indent(2)
    ed.setPlainText("begin\n  A;\n\n  B;\n    C;\n\n  D;\nend.")
    assert levels(ed) == [0, 1, 1, 1, 2, 1, 1, 0]
    ed.setPlainText("A;\n\n\n")          # sem linha de texto depois: nível 0
    assert levels(ed) == [0, 0, 0, 0]
    ed.setPlainText("begin\n  A;\n    \n    B;\nend.")  # só espaços também é linha em branco
    assert levels(ed)[2] == 1


def test_gutter_width_follows_digits_and_toggle(ed):
    w3 = ed.gutter_width()
    ed.setPlainText("\n" * 1200)
    assert ed.gutter_width() > w3
    ed.set_show_numbers(False)
    assert ed.gutter_width() == 0 and ed.viewportMargins().left() == 0
    ed.set_show_numbers(True)
    assert ed.viewportMargins().left() == ed.gutter_width() > 0


def test_paint_with_guides_does_not_crash_and_draws_pixels(ed, app):
    ed.set_indent(2)
    ed.setPlainText("begin\n" + "  A;\n" * 5 + "  if X then\n  begin\n    B;\n  end;\nend.")
    app.processEvents()
    on = ed.viewport().grab().toImage()
    ed.set_show_guides(False)
    app.processEvents()
    off = ed.viewport().grab().toImage()
    assert on != off


def test_main_window_toggles_and_persists(app, tmp_path):
    from formatador.gui.app import MainWindow, load_ui_state
    w = MainWindow()
    w.show()
    ed = w.tab_widgets["delphi"].editor
    assert ed.show_numbers and ed.show_guides
    w.act_guides.trigger()
    w.act_numbers.trigger()
    assert not ed.show_guides and not ed.show_numbers
    assert not w.tab_widgets["sql"].editor.show_guides
    st = load_ui_state()
    assert st["indent_guides"] is False and st["line_numbers"] is False
    w.close()
    w2 = MainWindow()
    assert not w2.tab_widgets["delphi"].editor.show_guides
    w2.close()


def test_indent_unit_tracks_configuration(app):
    from formatador.gui.app import MainWindow
    w = MainWindow()
    tab = w.tab_widgets["delphi"]
    assert tab.editor.indent_unit == 2
    w.cfg.data["delphi"]["indentation"]["indent_size"] = 4
    w.on_config_changed()
    assert tab.editor.indent_unit == 4
    w.cfg.data["delphi"]["indentation"]["use_tabs"] = True
    w.on_config_changed()
    assert tab.editor.indent_unit == 4 and tab.editor.tab_cols == 4
    w.close()
