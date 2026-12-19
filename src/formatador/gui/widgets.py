"""Widgets próprios: interruptor, contador numérico e seção recolhível."""

from __future__ import annotations

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (
    QAbstractButton, QFrame, QHBoxLayout, QLabel, QSizePolicy, QSpinBox, QToolButton, QVBoxLayout, QWidget,
)

from . import theme


class Switch(QAbstractButton):
    """Interruptor liga/desliga (substitui a caixa de seleção)."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setCheckable(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setFixedSize(QSize(38, 22))

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(38, 22)

    def paintEvent(self, _event) -> None:  # noqa: N802
        c = theme.colors()
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        track = QColor(c["accent"] if self.isChecked() else c["switch_off"])
        if not self.isEnabled():
            track.setAlphaF(0.4)
        w, h = self.width(), self.height()
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(QRectF(0, 0, w, h), h / 2, h / 2)
        d = h - 6
        x = w - 3 - d if self.isChecked() else 3
        p.setBrush(QColor("#FFFFFF"))
        p.drawEllipse(QRectF(x, 3, d, d))
        if self.hasFocus():
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(QColor(c["accent"]), 1.5))
            p.drawRoundedRect(QRectF(-1, -1, w + 2, h + 2), (h + 2) / 2, (h + 2) / 2)


class Stepper(QFrame):
    """Campo numérico com botões − e +."""

    valueChanged = Signal(int)

    def __init__(self, lo: int = 0, hi: int = 100, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("stepper")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(0)
        self.spin = QSpinBox()
        self.spin.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.spin.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.spin.setRange(lo, hi)
        self.spin.setFixedWidth(46)
        self.spin.valueChanged.connect(self.valueChanged)
        self.minus = self._button("−", -1)
        self.plus = self._button("+", 1)
        lay.addWidget(self.minus)
        lay.addWidget(self.spin)
        lay.addWidget(self.plus)

    def _button(self, text: str, step: int) -> QToolButton:
        b = QToolButton()
        b.setText(text)
        b.setFixedSize(26, 26)
        b.setAutoRepeat(True)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.clicked.connect(lambda: self.spin.setValue(self.spin.value() + step))
        return b

    def value(self) -> int:
        return self.spin.value()

    def setValue(self, v: int) -> None:  # noqa: N802
        self.spin.setValue(v)


class ClickLabel(QLabel):
    clicked = Signal()

    def mouseReleaseEvent(self, e) -> None:  # noqa: N802
        if e.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
        super().mouseReleaseEvent(e)


class Section(QFrame):
    """Grupo de opções com cabeçalho que recolhe/expande."""

    def __init__(self, title: str, expanded: bool = False, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("section")
        self._expanded = expanded
        self._forced: bool | None = None
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 4, 0, 4)
        outer.setSpacing(0)
        self.header = QToolButton()
        self.header.setObjectName("sectionHeader")
        self.header.setText("  " + title)
        self.header.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.header.setCursor(Qt.CursorShape.PointingHandCursor)
        self.header.clicked.connect(self._toggle)
        outer.addWidget(self.header)
        self.body = QWidget()
        self.body_layout = QVBoxLayout(self.body)
        self.body_layout.setContentsMargins(8, 2, 8, 10)
        self.body_layout.setSpacing(11)
        outer.addWidget(self.body)
        self._sync()

    def _toggle(self) -> None:
        self._expanded = not self._shown()
        self._forced = None
        self._sync()

    def _shown(self) -> bool:
        return self._expanded if self._forced is None else self._forced

    def force(self, value: bool | None) -> None:
        """Mostra/oculta temporariamente (usado pelo filtro); ``None`` volta ao estado do usuário."""
        self._forced = value
        self._sync()

    def _sync(self) -> None:
        shown = self._shown()
        self.body.setVisible(shown)
        self.header.setIcon(theme.icon("chevron-down" if shown else "chevron-right"))

    def refresh_icons(self) -> None:
        self._sync()
