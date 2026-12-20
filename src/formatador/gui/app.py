"""Janela principal: cabeçalho com abas DELPHI / SQL, editor em cartão e painel de configurações."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAction, QKeySequence
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QFileDialog, QFrame, QHBoxLayout, QLabel, QMainWindow, QMenu, QMessageBox,
    QPlainTextEdit, QPushButton, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from .. import __version__
from ..core import schema
from ..core.config import Config, ConfigError
from ..core.engine import format_text
from ..core.paths import current_config_path, data_dir
from ..core.profiles import ProfileStore
from ..core.textio import decode_bytes, encode_text
from . import theme
from .editor import CodeEditor
from .highlighters import CodeHighlighter
from .options_panel import OptionsPanel

TAB_TITLES = {"delphi": "DELPHI", "sql": "SQL"}
FILE_FILTERS = {
    "delphi": "Código Delphi (*.pas *.dpr *.dpk *.inc);;Todos os arquivos (*)",
    "sql": "Scripts SQL (*.sql *.ddl *.dml *.prc *.fnc *.pks *.pkb);;Todos os arquivos (*)",
}
SQL_EXTS = (".sql", ".ddl", ".dml", ".prc", ".fnc", ".pks", ".pkb")
JSON_FILTER = "Configuração do formatador (*.json);;Todos os arquivos (*)"
PANEL_WIDTH = 410


def ui_state_path() -> Path:
    return data_dir() / "ui.json"


def load_ui_state() -> dict:
    try:
        raw = json.loads(ui_state_path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, json.JSONDecodeError):
        return {}


def save_ui_state(state: dict) -> None:
    try:
        ui_state_path().parent.mkdir(parents=True, exist_ok=True)
        ui_state_path().write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError:
        pass


class LangTab(QWidget):
    """Conteúdo de uma aba: cartão do editor + painel de configurações."""

    def __init__(self, lang: str, window: "MainWindow"):
        super().__init__()
        self.lang = lang
        self.win = window
        self.encoding_info = None  # SourceText do último arquivo aberto
        self.file_path: Path | None = None

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 18, 20, 20)
        root.setSpacing(16)

        # --- cartão do editor
        card = QFrame()
        card.setObjectName("card")
        cv = QVBoxLayout(card)
        cv.setContentsMargins(0, 0, 0, 0)
        cv.setSpacing(0)

        bar = QFrame()
        bar.setObjectName("cardBar")
        bl = QHBoxLayout(bar)
        bl.setContentsMargins(12, 10, 12, 10)
        bl.setSpacing(6)
        self.btn_format = self._button("Formatar", "Formatar o texto (Ctrl+Enter ou F5)", self.format_now, "primary")
        self.btn_paste = self._button("Colar e formatar", "Substitui o texto pelo da área de transferência e formata",
                                      self.paste_and_format)
        self.btn_copy = self._button("Copiar", "Copia todo o texto para a área de transferência", self.copy_all, "ghost")
        self.btn_open = self._button("Abrir…", "Abrir um arquivo (Ctrl+O)", self.open_file, "ghost")
        self.btn_save = self._button("Salvar como…", "Salvar o texto em um arquivo (Ctrl+S)", self.save_file, "ghost")
        self.btn_clear = self._button("Limpar", "Apagar o texto", lambda: self.editor.clear(), "ghost")
        bl.addWidget(self.btn_format)
        bl.addWidget(self.btn_paste)
        bl.addStretch(1)
        for b in (self.btn_copy, self.btn_open, self.btn_save, self.btn_clear):
            bl.addWidget(b)
        cv.addWidget(bar)

        self.editor = CodeEditor()
        self.editor.setFrameShape(QFrame.Shape.NoFrame)
        self.editor.setLineWrapMode(QPlainTextEdit.LineWrapMode.NoWrap)
        self.editor.setPlaceholderText(
            "Cole aqui o código %s e clique em Formatar…" % ("Delphi" if lang == "delphi" else "SQL"))
        self.editor.setFont(theme.editor_font())
        self.editor.setTabStopDistance(self.editor.fontMetrics().horizontalAdvance(" ") * 4)
        self.highlighter = CodeHighlighter(self.editor.document(), lang, theme.colors()["dark"])
        cv.addWidget(self.editor, 1)

        foot = QFrame()
        foot.setObjectName("cardFoot")
        fl = QHBoxLayout(foot)
        fl.setContentsMargins(14, 8, 14, 8)
        self.pos_label = QLabel("Linha 1, coluna 1")
        self.pos_label.setObjectName("status")
        self.status = QLabel("")
        self.status.setObjectName("status")
        fl.addWidget(self.pos_label)
        fl.addStretch(1)
        fl.addWidget(self.status)
        cv.addWidget(foot)
        self.editor.cursorPositionChanged.connect(self._update_pos)
        self.editor.textChanged.connect(self._update_pos)

        # --- painel de configurações
        self.panel = OptionsPanel(window.cfg, lang, window.store)
        self.panel.setFixedWidth(PANEL_WIDTH)
        self.panel.changed.connect(window.on_config_changed)
        self.panel.import_requested.connect(window.import_config)
        self.panel.export_requested.connect(window.export_config_lang)

        root.addWidget(card, 1)
        root.addWidget(self.panel)
        self.sync_editor()

    @staticmethod
    def _button(text: str, tip: str, slot, variant: str | None = None) -> QPushButton:
        b = QPushButton(text)
        b.setToolTip(tip)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        if variant:
            b.setProperty("variant", variant)
        b.clicked.connect(lambda _c=False: slot())
        return b

    # ---------------------------------------------------------- estado
    def sync_editor(self) -> None:
        """Alinha as guias de indentação do editor com a indentação configurada para esta aba."""
        ind = self.win.cfg.data[self.lang]["indentation"]
        self.editor.set_indent(4 if ind["use_tabs"] else ind["indent_size"], 4)

    def set_dark(self, dark: bool) -> None:
        self.highlighter.setDocument(None)
        self.highlighter = CodeHighlighter(self.editor.document(), self.lang, dark)

    def set_status(self, text: str, kind: str = "") -> None:
        self.status.setText(text)
        self.status.setProperty("kind", kind)
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)

    def _update_pos(self) -> None:
        c = self.editor.textCursor()
        n = self.editor.document().blockCount()
        total = f"{n} linha" if n == 1 else f"{n} linhas"
        self.pos_label.setText(f"Linha {c.blockNumber() + 1}, coluna {c.positionInBlock() + 1}  ·  {total}")

    # ----------------------------------------------------------- ações
    def format_now(self) -> bool:
        text = self.editor.toPlainText()
        if not text.strip():
            self.set_status("Nada para formatar.")
            return False
        res = format_text(self.lang, text, self.win.cfg)
        if not res.ok:
            self.set_status("Não foi possível formatar com segurança; o texto original foi mantido.", "err")
            QMessageBox.warning(
                self, "Não foi possível formatar com segurança",
                "O texto original foi mantido.\n\n" + "\n".join(res.warnings))
            return False
        if res.changed:
            cur = self.editor.textCursor()
            cur.beginEditBlock()
            cur.select(cur.SelectionType.Document)
            cur.insertText(res.text)
            cur.endEditBlock()
            msg, kind = "Formatado.", "ok"
        else:
            msg, kind = "O código já estava formatado.", "ok"
        if res.warnings:
            msg += "  Aviso: " + "; ".join(res.warnings)
            kind = "warn"
        self.set_status(msg, kind)
        return True

    def paste_and_format(self) -> None:
        self.editor.selectAll()
        self.editor.paste()
        self.format_now()

    def copy_all(self) -> None:
        QApplication.clipboard().setText(self.editor.toPlainText())
        self.set_status("Texto copiado.", "ok")

    def open_file(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Abrir arquivo", str(self.file_path.parent) if self.file_path else "",
                                              FILE_FILTERS[self.lang])
        if path:
            self.load_path(Path(path))

    def load_path(self, path: Path) -> None:
        try:
            src = decode_bytes(path.read_bytes())
        except OSError as e:
            QMessageBox.critical(self, "Erro ao abrir", str(e))
            return
        self.encoding_info = src
        self.file_path = path
        self.editor.setPlainText(src.text)
        self.set_status(f"Aberto: {path.name}  ({src.encoding}{' com BOM' if src.bom else ''})")

    def save_file(self) -> None:
        start = str(self.file_path) if self.file_path else ""
        path, _ = QFileDialog.getSaveFileName(self, "Salvar como", start, FILE_FILTERS[self.lang])
        if not path:
            return
        text = self.editor.toPlainText()
        info = self.encoding_info or decode_bytes(b"")
        try:
            Path(path).write_bytes(encode_text(text, info, self.win.cfg.get(self.lang, "file", "line_ending")))
        except OSError as e:
            QMessageBox.critical(self, "Erro ao salvar", str(e))
            return
        self.file_path = Path(path)
        self.set_status(f"Salvo: {Path(path).name}", "ok")


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("Formatador Delphi & SQL")
        self.resize(1360, 840)
        self.setMinimumSize(980, 600)
        self.setAcceptDrops(True)
        self.store = ProfileStore()
        self.cfg = self._load_saved_config()
        self.ui = load_ui_state()
        self.theme_mode: str = self.ui.get("theme", "auto") if self.ui.get("theme") in ("auto", "light", "dark") else "auto"

        central = QWidget()
        central.setObjectName("root")
        outer = QVBoxLayout(central)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        self.tabs = QStackedWidget()
        self.tab_widgets: dict[str, LangTab] = {}
        for lang in schema.LANGUAGES:
            t = LangTab(lang, self)
            self.tab_widgets[lang] = t
            self.tabs.addWidget(t)

        outer.addWidget(self._build_header())
        outer.addWidget(self.tabs, 1)
        self.setCentralWidget(central)
        self._build_actions()
        self.set_panels_visible(bool(self.ui.get("panel", True)))
        self.set_editor_view(bool(self.ui.get("line_numbers", True)), bool(self.ui.get("indent_guides", True)))
        self.apply_theme(self.theme_mode)
        app = QApplication.instance()
        try:
            app.styleHints().colorSchemeChanged.connect(lambda *_: self.theme_mode == "auto" and self.apply_theme("auto"))
        except Exception:
            pass

    # ---------------------------------------------------------- cabeçalho
    def _build_header(self) -> QFrame:
        header = QFrame()
        header.setObjectName("header")
        header.setFixedHeight(62)
        hl = QHBoxLayout(header)
        hl.setContentsMargins(20, 0, 20, 0)
        hl.setSpacing(12)

        logo = QLabel("F")
        logo.setObjectName("logo")
        logo.setAlignment(Qt.AlignmentFlag.AlignCenter)
        logo.setFixedSize(34, 34)
        titles = QVBoxLayout()
        titles.setSpacing(0)
        t = QLabel("Formatador")
        t.setObjectName("appTitle")
        s = QLabel("Delphi & SQL")
        s.setObjectName("appSub")
        titles.addStretch(1)
        titles.addWidget(t)
        titles.addWidget(s)
        titles.addStretch(1)
        hl.addWidget(logo)
        hl.addLayout(titles)
        hl.addSpacing(24)

        seg = QFrame()
        seg.setObjectName("segmented")
        seg.setFixedHeight(40)
        sl = QHBoxLayout(seg)
        sl.setContentsMargins(4, 4, 4, 4)
        sl.setSpacing(2)
        self.seg_group = QButtonGroup(self)
        self.seg_group.setExclusive(True)
        self.seg_buttons: dict[str, QPushButton] = {}
        for lang in schema.LANGUAGES:
            b = QPushButton(TAB_TITLES[lang])
            b.setObjectName("seg")
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(lambda _c=False, l=lang: self.show_tab(l))
            self.seg_group.addButton(b)
            self.seg_buttons[lang] = b
            sl.addWidget(b)
        self.seg_buttons[schema.LANGUAGES[0]].setChecked(True)
        hl.addWidget(seg)
        hl.addStretch(1)

        self.btn_panel = QPushButton("Configurações")
        self.btn_panel.setProperty("variant", "ghost")
        self.btn_panel.setCheckable(True)
        self.btn_panel.setCursor(Qt.CursorShape.PointingHandCursor)
        self.btn_panel.setToolTip("Mostrar ou ocultar o painel de configurações")
        self.btn_panel.toggled.connect(self.set_panels_visible)
        hl.addWidget(self.btn_panel)

        self.btn_menu = QToolButton()
        self.btn_menu.setProperty("variant", "ghost")
        self.btn_menu.setFixedSize(36, 36)
        self.btn_menu.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.btn_menu.setToolTip("Mais opções")
        hl.addWidget(self.btn_menu)
        return header

    def _build_actions(self) -> None:
        menu = QMenu(self)
        self._act(menu, "Abrir arquivo…", lambda: self.current_tab().open_file(), QKeySequence.StandardKey.Open)
        self._act(menu, "Salvar como…", lambda: self.current_tab().save_file(), QKeySequence.StandardKey.Save)
        menu.addSeparator()
        self._act(menu, "Importar perfil de arquivo JSON…", self.import_config, QKeySequence("Ctrl+I"))
        self._act(menu, "Exportar tudo (JSON)…", self.export_config_all, QKeySequence("Ctrl+E"))
        self._act(menu, "Salvar JSON Schema (para editores)…", self.export_schema)
        menu.addSeparator()
        self.act_numbers = QAction("Mostrar números de linha", self, checkable=True)
        self.act_numbers.triggered.connect(lambda on: self.set_editor_view(on, self.act_guides.isChecked()))
        self.act_guides = QAction("Mostrar guias de indentação", self, checkable=True)
        self.act_guides.triggered.connect(lambda on: self.set_editor_view(self.act_numbers.isChecked(), on))
        menu.addAction(self.act_numbers)
        menu.addAction(self.act_guides)
        menu.addSeparator()
        theme_menu = menu.addMenu("Tema")
        self.theme_actions: dict[str, QAction] = {}
        for mode, label in (("auto", "Automático (sistema)"), ("light", "Claro"), ("dark", "Escuro")):
            a = QAction(label, self, checkable=True)
            a.triggered.connect(lambda _c=False, m=mode: self.apply_theme(m))
            theme_menu.addAction(a)
            self.theme_actions[mode] = a
        menu.addSeparator()
        self._act(menu, "Sobre", self.about)
        self.btn_menu_menu = menu
        self.btn_menu.setMenu(menu)

        # atalhos fora do menu
        fmt = QAction(self)
        fmt.setShortcuts([QKeySequence("Ctrl+Return"), QKeySequence("Ctrl+Enter"), QKeySequence("F5")])
        fmt.triggered.connect(lambda: self.current_tab().format_now())
        self.addAction(fmt)
        for seq, slot in (("Ctrl+Shift+V", lambda: self.current_tab().paste_and_format()),
                          ("Ctrl+Shift+C", lambda: self.current_tab().copy_all()),
                          ("Ctrl+1", lambda: self.show_tab("delphi")), ("Ctrl+2", lambda: self.show_tab("sql"))):
            a = QAction(self)
            a.setShortcut(QKeySequence(seq))
            a.triggered.connect(lambda _c=False, s=slot: s())
            self.addAction(a)

    def _act(self, menu: QMenu, text: str, slot, shortcut=None) -> QAction:
        a = QAction(text, self)
        if shortcut is not None:
            a.setShortcut(shortcut)
        a.triggered.connect(lambda _checked=False: slot())
        menu.addAction(a)
        self.addAction(a)
        return a

    # ------------------------------------------------------------ navegação
    def current_tab(self) -> LangTab:
        return self.tabs.currentWidget()  # type: ignore[return-value]

    def show_tab(self, lang: str) -> None:
        self.tabs.setCurrentWidget(self.tab_widgets[lang])
        self.seg_buttons[lang].setChecked(True)

    def set_panels_visible(self, visible: bool) -> None:
        for t in self.tab_widgets.values():
            t.panel.setVisible(visible)
        self.btn_panel.blockSignals(True)
        self.btn_panel.setChecked(visible)
        self.btn_panel.blockSignals(False)
        self.ui["panel"] = visible

    def set_editor_view(self, numbers: bool, guides: bool) -> None:
        for t in self.tab_widgets.values():
            t.editor.set_show_numbers(numbers)
            t.editor.set_show_guides(guides)
        self.act_numbers.setChecked(numbers)
        self.act_guides.setChecked(guides)
        self.ui["line_numbers"] = numbers
        self.ui["indent_guides"] = guides
        save_ui_state(self.ui)

    def apply_theme(self, mode: str) -> None:
        app = QApplication.instance()
        self.theme_mode = mode
        dark = theme.apply(app, mode)
        for m, a in self.theme_actions.items():
            a.setChecked(m == mode)
        for t in self.tab_widgets.values():
            t.set_dark(dark)
            t.panel.refresh()
        self.btn_menu.setIcon(theme.icon("more", theme.colors()["muted"], 20))
        self.ui["theme"] = mode
        save_ui_state(self.ui)

    # ----------------------------------------------------------- configuração
    def _load_saved_config(self) -> Config:
        p = current_config_path()
        if p.is_file():
            try:
                cfg, _ = Config.load(p)
                return cfg
            except ConfigError:
                pass
        return Config.default()

    def _persist(self) -> None:
        p = current_config_path()
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            self.cfg.save(p)
        except OSError:
            pass

    def on_config_changed(self) -> None:
        self._persist()
        for t in self.tab_widgets.values():
            t.sync_editor()

    def refresh_panels(self) -> None:
        for t in self.tab_widgets.values():
            t.panel.refresh()
            t.sync_editor()

    def import_config(self) -> None:
        path, _ = QFileDialog.getOpenFileName(self, "Importar perfil", "", JSON_FILTER)
        if path:
            self.import_config_path(Path(path))

    def import_config_path(self, path: Path) -> bool:
        """Importa um JSON como perfil(is) novo(s) e já os aplica nas abas correspondentes."""
        try:
            created, warns = self.store.import_file(path)
        except ConfigError as e:
            QMessageBox.critical(self, "Não foi possível importar", str(e))
            return False
        for lang, name in created:
            self.tab_widgets[lang].panel.select_profile(name)
        for t in self.tab_widgets.values():
            t.panel.reload_profiles()
        self._persist()
        first = created[0][0]
        self.show_tab(first)
        names = ", ".join(f"{TAB_TITLES[l]}: {n}" for l, n in created)
        msg = f"Perfil importado ({names})."
        self.current_tab().set_status(msg, "ok")
        if warns:
            QMessageBox.information(self, "Importação com avisos", msg + "\n\nAvisos:\n- " + "\n- ".join(warns[:20]))
        return True

    def export_config_all(self) -> None:
        self.export_config(schema.LANGUAGES)

    def export_config_lang(self, lang: str) -> None:
        self.export_config((lang,))

    def export_config(self, langs: tuple[str, ...]) -> None:
        suggested = "formatador-" + "-".join(langs) + ".json" if len(langs) < 2 else "formatador.json"
        path, _ = QFileDialog.getSaveFileName(self, "Exportar configuração", suggested, JSON_FILTER)
        if path:
            self.export_config_path(Path(path), tuple(langs))

    def export_config_path(self, path: Path, langs: tuple[str, ...]) -> bool:
        try:
            self.cfg.save(path, langs)
        except OSError as e:
            QMessageBox.critical(self, "Erro ao exportar", str(e))
            return False
        self.current_tab().set_status(f"Exportado: {path.name}", "ok")
        return True

    def export_schema(self) -> None:
        path, _ = QFileDialog.getSaveFileName(self, "Salvar JSON Schema", "formatador-config.schema.json", JSON_FILTER)
        if path:
            Path(path).write_text(json.dumps(schema.json_schema(), indent=2, ensure_ascii=False) + "\n",
                                  encoding="utf-8")
            self.current_tab().set_status(f"Schema salvo: {Path(path).name}", "ok")

    # ------------------------------------------------------------------ misc
    def about(self) -> None:
        QMessageBox.about(
            self, "Sobre",
            f"<b>Formatador Delphi & SQL</b> {__version__}<br><br>"
            "Cole o código em uma das abas, ajuste as opções e clique em Formatar.<br>"
            "Salve combinações de opções como <b>perfis</b>, importe/exporte em JSON e use o mesmo arquivo na "
            "linha de comando:<br>"
            "<code>f4d arquivo.pas -c formatador.json --write</code><br>"
            "<code>fmtsql script.sql --profile \"Meu perfil\" --write</code>")

    def dragEnterEvent(self, e) -> None:  # noqa: N802
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dropEvent(self, e) -> None:  # noqa: N802
        for url in e.mimeData().urls():
            p = Path(url.toLocalFile())
            if p.suffix.lower() == ".json":
                self.import_config_path(p)
            elif p.suffix.lower() in SQL_EXTS:
                self.show_tab("sql")
                self.tab_widgets["sql"].load_path(p)
            elif p.is_file():
                self.show_tab("delphi")
                self.tab_widgets["delphi"].load_path(p)

    def closeEvent(self, e) -> None:  # noqa: N802
        self._persist()
        save_ui_state(self.ui)
        super().closeEvent(e)


def main() -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("FormatadorDelphiSQL")
    app.setOrganizationName("FormatadorDelphiSQL")
    from .appicon import app_icon
    app.setWindowIcon(app_icon())
    win = MainWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":  # pragma: no cover
    main()
