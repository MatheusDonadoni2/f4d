"""Painel de opções gerado a partir do schema, com perfis do usuário (criar, importar, excluir)."""

from __future__ import annotations

import copy

from PySide6.QtCore import QElapsedTimer, QTimer, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QComboBox, QFrame, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox, QPushButton, QScrollArea,
    QSizePolicy, QToolButton, QVBoxLayout, QWidget,
)

from ..core import schema
from ..core.config import Config, ConfigError
from ..core.profiles import DEFAULT_NAME, ProfileStore, validate_name
from . import theme
from .popup import ExamplePopup
from .widgets import ClickLabel, Section, Stepper, Switch


class OptionRow(QWidget):
    """Linha de uma opção: avisa quando o mouse entra/sai (para mostrar o exemplo)."""

    entered = Signal(object)
    left = Signal(object)

    def __init__(self, opt: schema.Option):
        super().__init__()
        self.opt = opt

    def enterEvent(self, e) -> None:  # noqa: N802
        self.entered.emit(self)
        super().enterEvent(e)

    def leaveEvent(self, e) -> None:  # noqa: N802
        self.left.emit(self)
        super().leaveEvent(e)


HOVER_DELAY_MS = 450   # espera antes do primeiro popup
HOVER_QUICK_MS = 90    # ao passar de uma opção para outra com o popup recém-aberto
HOVER_STICKY_MS = 500  # por quanto tempo "recém-aberto" vale


class OptionsPanel(QFrame):
    changed = Signal()
    import_requested = Signal()
    export_requested = Signal(str)  # linguagem

    def __init__(self, cfg: Config, lang: str, store: ProfileStore, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("card")
        self.cfg = cfg
        self.lang = lang
        self.store = store
        self.active: str | None = DEFAULT_NAME  # perfil selecionado (None = "Personalizado")
        self._saved: dict | None = None            # opções do perfil ativo, para detectar alterações
        self._widgets: dict[tuple[str, str], QWidget] = {}
        self._rows: list[tuple[str, QWidget, str]] = []  # (texto de busca, linha, grupo)
        self._sections: dict[str, Section] = {}
        self.popup: ExamplePopup | None = None
        self._hover_row: OptionRow | None = None
        self._hover_timer = QTimer(self)
        self._hover_timer.setSingleShot(True)
        self._hover_timer.timeout.connect(self._show_example)
        self._since_hide = QElapsedTimer()
        self._building = True
        self._build()
        self._building = False
        self.refresh()

    # ---------------------------------------------------------------- UI
    def _build(self) -> None:
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        # --- topo: título, perfil e ações
        top = QFrame()
        top.setObjectName("cardBar")
        tv = QVBoxLayout(top)
        tv.setContentsMargins(16, 14, 16, 14)
        tv.setSpacing(10)

        head = QHBoxLayout()
        title = QLabel("Configurações")
        title.setObjectName("cardTitle")
        self.chip = QLabel("")
        self.chip.setObjectName("chip")
        self.chip.setProperty("kind", "dirty")
        head.addWidget(title)
        head.addWidget(self.chip)
        head.addStretch(1)
        tv.addLayout(head)

        row = QHBoxLayout()
        row.setSpacing(6)
        self.profile_combo = QComboBox()
        self.profile_combo.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.profile_combo.setToolTip("Perfil de configuração")
        self.profile_combo.activated.connect(self._on_profile_picked)
        row.addWidget(self.profile_combo, 1)
        self.more = QToolButton()
        self.more.setProperty("variant", "ghost")
        self.more.setToolTip("Mais ações do perfil")
        self.more.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.more.setFixedSize(34, 34)
        self.menu = QMenu(self)
        self.act_save_as = self._action("Salvar como novo perfil…", self.save_as)
        self.act_import = self._action("Importar perfil de arquivo JSON…", self.import_requested.emit)
        self.act_export = self._action("Exportar esta aba (JSON)…", lambda: self.export_requested.emit(self.lang))
        self.act_delete = self._action("Excluir perfil", self.delete_profile)
        self.act_reset = self._action("Restaurar padrão", self.reset_to_default)
        self.menu.addAction(self.act_save_as)
        self.menu.addSeparator()
        self.menu.addAction(self.act_import)
        self.menu.addAction(self.act_export)
        self.menu.addSeparator()
        self.menu.addAction(self.act_reset)
        self.menu.addAction(self.act_delete)
        self.more.setMenu(self.menu)
        row.addWidget(self.more)
        tv.addLayout(row)

        btns = QHBoxLayout()
        btns.setSpacing(6)
        self.btn_save = QPushButton("Salvar")
        self.btn_save.setToolTip("Grava as alterações no perfil selecionado")
        self.btn_save.clicked.connect(self.save_active)
        self.btn_new = QPushButton("Novo perfil…")
        self.btn_new.setToolTip("Guarda as opções atuais em um novo perfil")
        self.btn_new.clicked.connect(self.save_as)
        btns.addWidget(self.btn_save)
        btns.addWidget(self.btn_new)
        btns.addStretch(1)
        tv.addLayout(btns)

        self.filter = QLineEdit()
        self.filter.setPlaceholderText("Buscar opção…")
        self.filter.setClearButtonEnabled(True)
        self.filter.textChanged.connect(self._apply_filter)
        tv.addWidget(self.filter)
        root.addWidget(top)

        # --- lista de opções
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        scroll.verticalScrollBar().valueChanged.connect(lambda _v: self.hide_example())
        holder = QWidget()
        vbox = QVBoxLayout(holder)
        vbox.setContentsMargins(8, 0, 8, 8)
        vbox.setSpacing(0)
        for i, (group, opts) in enumerate(schema.groups(self.lang)):
            sec = Section(schema.GROUP_LABELS.get(group, group), expanded=(i == 0))
            self._sections[group] = sec
            for opt in opts:
                row_w = self._make_row(opt)
                sec.body_layout.addWidget(row_w)
                self._rows.append((f"{opt.label} {opt.key}".lower(), row_w, group))
            vbox.addWidget(sec)
        vbox.addStretch(1)
        self.empty = QLabel("Nenhuma opção encontrada.")
        self.empty.setObjectName("muted")
        self.empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.empty.setVisible(False)
        vbox.addWidget(self.empty)
        scroll.setWidget(holder)
        root.addWidget(scroll, 1)

    def _action(self, text: str, slot) -> QAction:
        a = QAction(text, self)
        a.triggered.connect(lambda _c=False: slot())
        return a

    def _make_row(self, opt: schema.Option) -> QWidget:
        row = OptionRow(opt)
        row.entered.connect(self._row_entered)
        row.left.connect(self._row_left)
        lay = QHBoxLayout(row)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(12)
        label = ClickLabel(opt.label)
        label.setWordWrap(True)
        label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        control = self._make_control(opt)
        self._widgets[(opt.group, opt.key)] = control
        if isinstance(control, Switch):
            label.clicked.connect(control.toggle)
            label.setCursor(Qt.CursorShape.PointingHandCursor)
        lay.addWidget(label, 1)
        lay.addWidget(control, 0, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        return row

    def _make_control(self, opt: schema.Option) -> QWidget:
        if opt.type == "bool":
            w = Switch()
            w.toggled.connect(lambda v, o=opt: self._set(o, v))
            return w
        if opt.type == "int":
            w = Stepper(opt.min if opt.min is not None else 0, opt.max if opt.max is not None else 10000)
            w.valueChanged.connect(lambda v, o=opt: self._set(o, v))
            return w
        w = QComboBox()
        for value, label in opt.choices:
            w.addItem(label, value)
        w.setMinimumWidth(150)
        w.setMaximumWidth(190)
        w.currentIndexChanged.connect(lambda _i, o=opt, c=w: self._set(o, c.currentData()))
        return w

    # ------------------------------------------------------------ dados
    def _set(self, opt: schema.Option, value) -> None:
        if self._building:
            return
        self.cfg.data[self.lang][opt.group][opt.key] = value
        self._update_state()
        self.changed.emit()
        if self.popup is not None and self.popup.isVisible() and self._hover_row is not None \
                and self._hover_row.opt is opt:
            self._show_example()  # atualiza a marca "● atual"

    def refresh(self) -> None:
        """Carrega os valores atuais de ``cfg`` nos controles e reavalia o perfil ativo."""
        prev = self._building
        self._building = True
        try:
            for opt in schema.SCHEMAS[self.lang]:
                w = self._widgets[(opt.group, opt.key)]
                v = self.cfg.data[self.lang][opt.group][opt.key]
                if isinstance(w, Switch):
                    w.setChecked(bool(v))
                elif isinstance(w, Stepper):
                    w.setValue(int(v))
                elif isinstance(w, QComboBox):
                    w.setCurrentIndex(max(w.findData(v), 0))
            for sec in self._sections.values():
                sec.refresh_icons()
            self.more.setIcon(theme.icon("more", theme.colors()["muted"], 18))
        finally:
            self._building = prev
        self._sync_active()

    # ----------------------------------------------------------- perfis
    def _profile_data(self, name: str) -> dict | None:
        try:
            return self.store.load(self.lang, name)
        except ConfigError:
            return None

    def _sync_active(self) -> None:
        """Descobre qual perfil corresponde às opções atuais (ou 'Personalizado')."""
        data = self.cfg.data[self.lang]
        candidates = [self.active] if self.active else []
        candidates += [DEFAULT_NAME, *self.store.names(self.lang)]
        found: str | None = None
        saved: dict | None = None
        for name in candidates:
            pd = self._profile_data(name)
            if pd is not None and pd == data:
                found, saved = name, pd
                break
        if found is None and self.active and self._profile_data(self.active) is not None:
            found, saved = self.active, self._profile_data(self.active)  # perfil ativo com alterações
        self.active, self._saved = found, saved
        self._rebuild_combo()
        self._update_state()

    def _rebuild_combo(self) -> None:
        names = [DEFAULT_NAME, *self.store.names(self.lang)]
        self.profile_combo.blockSignals(True)
        self.profile_combo.clear()
        for n in names:
            self.profile_combo.addItem(n, n)
        if self.active is None:
            self.profile_combo.addItem("Personalizado (não salvo)", None)
            self.profile_combo.setCurrentIndex(self.profile_combo.count() - 1)
        else:
            self.profile_combo.setCurrentIndex(max(self.profile_combo.findData(self.active), 0))
        self.profile_combo.blockSignals(False)

    def is_dirty(self) -> bool:
        if self.active is None:
            return self.cfg.data[self.lang] != schema.defaults(self.lang)
        return self._saved is not None and self.cfg.data[self.lang] != self._saved

    def _update_state(self) -> None:
        dirty = self.is_dirty()
        user_profile = self.active is not None and self.active.casefold() != DEFAULT_NAME.casefold()
        self.chip.setText("● alterado" if dirty else ("perfil padrão" if not user_profile else "perfil salvo"))
        self.chip.setProperty("kind", "dirty" if dirty else "")
        self.chip.style().unpolish(self.chip)
        self.chip.style().polish(self.chip)
        self.btn_save.setEnabled(user_profile and dirty)
        self.act_delete.setEnabled(user_profile)
        self.act_reset.setEnabled(self.cfg.data[self.lang] != schema.defaults(self.lang))

    def _confirm_discard(self) -> bool:
        if not self.is_dirty():
            return True
        r = QMessageBox.question(
            self, "Alterações não salvas",
            "As opções desta aba foram alteradas e não foram salvas em um perfil.\nDescartar as alterações?",
            QMessageBox.StandardButton.Discard | QMessageBox.StandardButton.Cancel, QMessageBox.StandardButton.Cancel)
        return r == QMessageBox.StandardButton.Discard

    def _on_profile_picked(self, index: int) -> None:
        name = self.profile_combo.itemData(index)
        if name is None or (self.active and name.casefold() == self.active.casefold() and not self.is_dirty()):
            self._rebuild_combo()
            return
        if not self._confirm_discard():
            self._rebuild_combo()
            return
        self.select_profile(name)

    def select_profile(self, name: str) -> bool:
        data = self._profile_data(name)
        if data is None:
            QMessageBox.warning(self, "Perfil não encontrado", f"Não foi possível carregar o perfil {name!r}.")
            self._sync_active()
            return False
        self.cfg.apply_section(self.lang, data)
        self.active = name
        self.refresh()
        self.changed.emit()
        return True

    def reload_profiles(self) -> None:
        self._sync_active()

    def save_active(self) -> None:
        if not self.active or self.active.casefold() == DEFAULT_NAME.casefold():
            self.save_as()
            return
        try:
            self.store.save(self.lang, self.active, self.cfg)
        except (ConfigError, OSError) as e:
            QMessageBox.warning(self, "Não foi possível salvar", str(e))
            return
        self._sync_active()

    def save_as(self) -> None:
        suggestion = self.active if self.active and self.active.casefold() != DEFAULT_NAME.casefold() else ""
        while True:
            name, ok = QInputDialog.getText(self, "Novo perfil", f"Nome do perfil ({self._lang_label()}):", text=suggestion)
            if not ok:
                return
            try:
                name = validate_name(name)
            except ConfigError as e:
                QMessageBox.warning(self, "Nome inválido", str(e))
                suggestion = name
                continue
            if self.store.exists(self.lang, name):
                r = QMessageBox.question(self, "Perfil já existe", f"Já existe um perfil chamado {name!r}. Substituir?",
                                         QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                         QMessageBox.StandardButton.No)
                if r != QMessageBox.StandardButton.Yes:
                    suggestion = name
                    continue
            break
        try:
            self.store.save(self.lang, name, self.cfg)
        except (ConfigError, OSError) as e:
            QMessageBox.warning(self, "Não foi possível salvar", str(e))
            return
        self.active = name
        self._sync_active()

    def delete_profile(self) -> None:
        if not self.active or self.active.casefold() == DEFAULT_NAME.casefold():
            return
        r = QMessageBox.question(self, "Excluir perfil", f"Excluir o perfil {self.active!r}? Isso não pode ser desfeito.",
                                 QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
                                 QMessageBox.StandardButton.No)
        if r != QMessageBox.StandardButton.Yes:
            return
        try:
            self.store.delete(self.lang, self.active)
        except (ConfigError, OSError) as e:
            QMessageBox.warning(self, "Não foi possível excluir", str(e))
            return
        # as opções atuais continuam valendo, mas agora não pertencem a nenhum perfil salvo
        self.active = None
        self._sync_active()

    def reset_to_default(self) -> None:
        self.cfg.reset(self.lang)
        self.active = DEFAULT_NAME
        self.refresh()
        self.changed.emit()

    def _lang_label(self) -> str:
        return "Delphi" if self.lang == "delphi" else "SQL"

    # ------------------------------------------------ popup de exemplo
    def _row_entered(self, row: OptionRow) -> None:
        self._hover_row = row
        recent = self.popup is not None and (self.popup.isVisible() or (
            self._since_hide.isValid() and self._since_hide.elapsed() < HOVER_STICKY_MS))
        self._hover_timer.start(HOVER_QUICK_MS if recent else HOVER_DELAY_MS)

    def _row_left(self, row: OptionRow) -> None:
        if self._hover_row is row:
            self._hover_timer.stop()
            self.hide_example()
            self._hover_row = None

    def _show_example(self) -> None:
        row = self._hover_row
        if row is None or not row.isVisible():
            return
        if self.popup is None:
            self.popup = ExamplePopup(self.window())
        current = self.cfg.data[self.lang][row.opt.group][row.opt.key]
        if self.popup.build(self.lang, row.opt, current):
            self.popup.show_above(row)

    def hide_example(self) -> None:
        self._hover_timer.stop()
        if self.popup is not None and self.popup.isVisible():
            self.popup.hide()
            self._since_hide.restart()

    def hideEvent(self, e) -> None:  # noqa: N802
        self.hide_example()
        super().hideEvent(e)

    # ----------------------------------------------------------- filtro
    def _apply_filter(self, text: str) -> None:
        self.hide_example()
        t = text.strip().lower()
        matched: set[str] = set()
        for label, row, group in self._rows:
            show = not t or t in label or t in schema.GROUP_LABELS.get(group, group).lower()
            row.setVisible(show)
            if show:
                matched.add(group)
        for g, sec in self._sections.items():
            sec.setVisible(g in matched or not t)
            sec.force(True if t and g in matched else None)
        self.empty.setVisible(bool(t) and not matched)
