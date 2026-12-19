"""Popup flutuante com o exemplo "antes e depois" de uma opção."""

from __future__ import annotations

from PySide6.QtCore import QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QFrame, QGraphicsDropShadowEffect, QGridLayout, QHBoxLayout, QLabel, QVBoxLayout, QWidget,
)

from ..core import examples, schema
from . import theme

SHADOW = 14  # margem transparente onde a sombra é desenhada


def _label(text: str, name: str = "", wrap: bool = False) -> QLabel:
    lab = QLabel(text)
    if name:
        lab.setObjectName(name)
    lab.setWordWrap(wrap)
    lab.setTextFormat(Qt.TextFormat.PlainText)
    return lab


def _code(text: str) -> QLabel:
    lab = _label(text, "code")
    lab.setFont(theme.editor_font())
    lab.font().setPointSizeF(9.5)
    f = lab.font()
    f.setPointSizeF(9.5)
    lab.setFont(f)
    lab.setTextInteractionFlags(Qt.TextInteractionFlag.NoTextInteraction)
    lab.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
    return lab


class ExamplePopup(QWidget):
    """Janela sem moldura e sem foco, transparente ao mouse (não atrapalha o hover da linha)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent, Qt.WindowType.ToolTip | Qt.WindowType.FramelessWindowHint
                         | Qt.WindowType.NoDropShadowWindowHint)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(SHADOW, SHADOW, SHADOW, SHADOW)
        self.frame = QFrame()
        self.frame.setObjectName("popup")
        shadow = QGraphicsDropShadowEffect(self.frame)
        shadow.setBlurRadius(SHADOW * 2)
        shadow.setOffset(0, 4)
        shadow.setColor(QColor(0, 0, 0, 70))
        self.frame.setGraphicsEffect(shadow)
        outer.addWidget(self.frame)
        self.body = QVBoxLayout(self.frame)
        self.body.setContentsMargins(16, 14, 16, 14)
        self.body.setSpacing(8)
        self.key: tuple | None = None

    # ------------------------------------------------------------ conteúdo
    def _clear(self) -> None:
        def drop(layout) -> None:
            while layout.count():
                item = layout.takeAt(0)
                if item.widget() is not None:
                    item.widget().deleteLater()
                elif item.layout() is not None:
                    drop(item.layout())
        drop(self.body)

    def build(self, lang: str, opt: schema.Option, current) -> bool:
        ex = examples.render(lang, opt.group, opt.key)
        if ex is None:
            return False
        self._clear()
        self.body.addWidget(_label(opt.label, "popupTitle"))
        if opt.description:
            desc = _label(opt.description, "muted", wrap=True)
            desc.setMaximumWidth(520)
            self.body.addWidget(desc)

        if ex.variants and any(v.text for v in ex.variants) and not ex.variants[0].text.startswith("Mantém"):
            self.body.addSpacing(2)
            self.body.addWidget(_label("ANTES", "caption"))
            self.body.addWidget(_code(ex.source))
            self.body.addWidget(_label("DEPOIS", "caption"))

        widest = max((len(line) for v in ex.variants for line in v.text.split("\n")), default=0)
        cols = 2 if (len(ex.variants) > 1 and widest <= 34) else 1
        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(10)
        for n, v in enumerate(ex.variants):
            cell = QFrame()
            cell.setObjectName("variant")
            cell.setProperty("current", "true" if v.value == current else "false")
            cl = QVBoxLayout(cell)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(4)
            head = QHBoxLayout()
            head.setSpacing(6)
            head.addWidget(_label(v.label, "variantName"))
            if v.value == current:
                head.addWidget(_label("● atual", "currentTag"))
            head.addStretch(1)
            cl.addLayout(head)
            cl.addWidget(_code(v.text))
            grid.addWidget(cell, n // cols, n % cols, Qt.AlignmentFlag.AlignTop)
        for c in range(cols):
            grid.setColumnStretch(c, 1)
        self.body.addLayout(grid)
        if ex.note:
            note = _label(ex.note, "muted", wrap=True)
            note.setMaximumWidth(520)
            self.body.addWidget(note)
        self.key = (lang, opt.group, opt.key, current)
        self.frame.style().unpolish(self.frame)
        self.frame.style().polish(self.frame)
        return True

    # ---------------------------------------------------------- posição
    def show_above(self, anchor: QWidget) -> None:
        self.adjustLayout()
        screen = anchor.screen().availableGeometry() if anchor.screen() else None
        top_left = anchor.mapToGlobal(QPoint(0, 0))
        w, h = self.width(), self.height()
        # alinhado à direita da linha (o painel fica na borda direita da janela), acima dela
        x = top_left.x() + anchor.width() - w + SHADOW
        y = top_left.y() - h + SHADOW - 6
        if screen is not None:
            if y < screen.top():
                y = top_left.y() + anchor.height() - SHADOW + 6  # sem espaço acima: mostra abaixo
            x = max(screen.left(), min(x, screen.right() - w))
            y = max(screen.top(), min(y, screen.bottom() - h))
        self.move(x, y)
        self.show()
        self.raise_()

    def adjustLayout(self) -> None:  # noqa: N802
        # o estilo (QSS) acrescenta margens internas: aplicar antes de medir
        for w in (self.frame, *self.frame.findChildren(QWidget)):
            w.ensurePolished()
        self.layout().activate()
        self.frame.layout().activate()
        self.resize(self.sizeHint())
        self.adjustSize()
