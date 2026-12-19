"""Tema visual: paletas clara/escura, folha de estilo (QSS) e ícones desenhados em código."""

from __future__ import annotations

import tempfile
from pathlib import Path

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPalette, QPen, QPixmap
from PySide6.QtWidgets import QApplication

LIGHT = {
    "dark": False,
    "bg": "#F4F5F8", "surface": "#FFFFFF", "subtle": "#EEF0F5", "border": "#E2E5EC", "border_strong": "#C9CEDA",
    "text": "#1A1D26", "muted": "#6B7385", "placeholder": "#9AA1B1",
    "accent": "#4F5BE8", "accent_hover": "#4350D6", "accent_press": "#3A45BD", "on_accent": "#FFFFFF",
    "accent_soft": "#E8EAFD", "selection": "#D9DDFB",
    "ok": "#0F8A5F", "warn": "#B26A00", "err": "#C2362F", "switch_off": "#C4C9D6",
}
DARK = {
    "dark": True,
    "bg": "#0F1116", "surface": "#171A22", "subtle": "#1F232D", "border": "#272C38", "border_strong": "#3A4152",
    "text": "#E7E9EE", "muted": "#8D95A6", "placeholder": "#646C7D",
    "accent": "#6B79F2", "accent_hover": "#8089F5", "accent_press": "#5967DD", "on_accent": "#FFFFFF",
    "accent_soft": "#232850", "selection": "#2E3566",
    "ok": "#4ADE9A", "warn": "#F2B34A", "err": "#F27A74", "switch_off": "#3A4152",
}

_current: dict = LIGHT
_icon_dir: Path | None = None


def colors() -> dict:
    return _current


# ------------------------------------------------------------------ ícones
def _icons_path() -> Path:
    global _icon_dir
    if _icon_dir is None:
        _icon_dir = Path(tempfile.gettempdir()) / "formatador-delphi-sql-icons"
        _icon_dir.mkdir(parents=True, exist_ok=True)
    return _icon_dir


def _draw(name: str, color: str, size: int) -> QPixmap:
    scale = 2  # nitidez em telas de alta densidade
    px = QPixmap(size * scale, size * scale)
    px.fill(Qt.GlobalColor.transparent)
    p = QPainter(px)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    pen = QPen(QColor(color), 1.7 * scale, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    p.setPen(pen)
    s = size * scale
    m = s * 0.3
    if name == "chevron-down":
        p.drawPolyline([QPointF(m, s * 0.4), QPointF(s / 2, s * 0.62), QPointF(s - m, s * 0.4)])
    elif name == "chevron-right":
        p.drawPolyline([QPointF(s * 0.4, m), QPointF(s * 0.62, s / 2), QPointF(s * 0.4, s - m)])
    elif name == "more":
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(color))
        for dx in (-0.22, 0, 0.22):
            p.drawEllipse(QPointF(s / 2 + dx * s, s / 2), s * 0.07, s * 0.07)
    elif name == "sliders":
        for y, x in ((0.3, 0.62), (0.5, 0.36), (0.7, 0.6)):
            p.drawLine(QPointF(s * 0.2, s * y), QPointF(s * 0.8, s * y))
            p.setBrush(QColor(_current["surface"]))
            p.drawEllipse(QPointF(s * x, s * y), s * 0.09, s * 0.09)
    p.end()
    px.setDevicePixelRatio(scale)
    return px


def icon(name: str, color: str | None = None, size: int = 16) -> QIcon:
    return QIcon(_draw(name, color or _current["muted"], size))


def icon_url(name: str, color: str) -> str:
    """Caminho (para ``url()`` no QSS) de um PNG do ícone na cor pedida."""
    path = _icons_path() / f"{name}-{color.lstrip('#')}.png"
    if not path.exists():
        _draw(name, color, 16).save(str(path), "PNG")
    return path.as_posix()


# --------------------------------------------------------------- estilos
def build_qss(c: dict) -> str:
    qss = """
* { outline: 0; }
QWidget { color: @text; }
QMainWindow, QDialog, QMessageBox, QInputDialog { background: @bg; }
QWidget#root { background: @bg; }
QToolTip { background: @text; color: @bg; border: none; padding: 5px 8px; border-radius: 6px; }

/* ---------- cabeçalho ---------- */
QFrame#header { background: @surface; border-bottom: 1px solid @border; }
QLabel#logo { background: @accent; color: @on_accent; border-radius: 9px; font-weight: 700; font-size: 11pt; }
QLabel#appTitle { font-size: 11.5pt; font-weight: 600; }
QLabel#appSub { color: @muted; font-size: 9pt; }
QFrame#segmented { background: @subtle; border-radius: 10px; border: none; }
QPushButton#seg { background: transparent; border: none; border-radius: 8px; padding: 6px 20px; color: @muted;
                  font-weight: 600; min-width: 64px; }
QPushButton#seg:hover { color: @text; }
QPushButton#seg:checked { background: @surface; color: @text; border: 1px solid @border; padding: 5px 19px; }

/* ---------- cartões ---------- */
QFrame#card { background: @surface; border: 1px solid @border; border-radius: 14px; }
QFrame#cardBar { background: transparent; border: none; border-bottom: 1px solid @border; }
QFrame#cardFoot { background: transparent; border: none; border-top: 1px solid @border; }
QLabel#cardTitle { font-size: 11pt; font-weight: 600; }
QLabel#muted { color: @muted; font-size: 9pt; }

/* ---------- botões ---------- */
QPushButton, QToolButton { background: @surface; border: 1px solid @border_strong; border-radius: 8px;
                           padding: 6px 14px; color: @text; }
QPushButton:hover, QToolButton:hover { background: @subtle; }
QPushButton:pressed, QToolButton:pressed { background: @border; }
QPushButton:disabled, QToolButton:disabled { color: @placeholder; border-color: @border; background: transparent; }
QPushButton[variant="primary"] { background: @accent; color: @on_accent; border: 1px solid @accent; font-weight: 600;
                                 padding: 6px 18px; }
QPushButton[variant="primary"]:hover { background: @accent_hover; border-color: @accent_hover; }
QPushButton[variant="primary"]:pressed { background: @accent_press; border-color: @accent_press; }
QPushButton[variant="primary"]:disabled { background: @border; border-color: @border; color: @placeholder; }
QPushButton[variant="ghost"], QToolButton[variant="ghost"] { background: transparent; border: 1px solid transparent;
                                                             color: @muted; padding: 6px 10px; }
QPushButton[variant="ghost"]:hover, QToolButton[variant="ghost"]:hover { background: @subtle; color: @text; }
QPushButton[variant="ghost"]:disabled, QToolButton[variant="ghost"]:disabled { color: @placeholder; background: transparent; }
QPushButton[variant="ghost"]:checked, QToolButton[variant="ghost"]:checked { background: @accent_soft; color: @accent; }
QToolButton::menu-indicator { image: none; width: 0; }

/* ---------- campos ---------- */
QPlainTextEdit { background: @surface; border: none; padding: 10px 12px; selection-background-color: @selection;
                 selection-color: @text; }
QLineEdit { background: @surface; border: 1px solid @border_strong; border-radius: 8px; padding: 7px 10px;
            selection-background-color: @selection; selection-color: @text; }
QLineEdit:focus { border-color: @accent; }
QLineEdit:disabled { color: @placeholder; }
QComboBox { background: @surface; border: 1px solid @border_strong; border-radius: 8px; padding: 5px 10px;
            min-height: 20px; }
QComboBox:hover { border-color: @muted; }
QComboBox:focus, QComboBox:on { border-color: @accent; }
QComboBox::drop-down { border: none; width: 26px; }
QComboBox::down-arrow { image: url(@chev_down); width: 12px; height: 12px; }
QComboBox QAbstractItemView { background: @surface; border: 1px solid @border_strong; border-radius: 8px; padding: 4px;
                              selection-background-color: @accent_soft; selection-color: @text; outline: 0; }
QComboBox QAbstractItemView::item { min-height: 26px; padding: 2px 8px; border-radius: 6px; }
QFrame#stepper { background: @surface; border: 1px solid @border_strong; border-radius: 8px; }
QFrame#stepper:hover { border-color: @muted; }
QFrame#stepper QSpinBox { border: none; background: transparent; padding: 0; selection-background-color: @selection; }
QFrame#stepper QToolButton { border: none; background: transparent; border-radius: 6px; padding: 0;
                             color: @muted; font-size: 12pt; font-weight: 600; }
QFrame#stepper QToolButton:hover { background: @subtle; color: @text; }

/* ---------- painel de opções ---------- */
QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; border: none; }
QFrame#section { background: transparent; border: none; border-top: 1px solid @border; }
QToolButton#sectionHeader { background: transparent; border: none; border-radius: 8px; padding: 10px 6px;
                            font-weight: 600; text-align: left; color: @text; }
QToolButton#sectionHeader:hover { background: @subtle; }
QLabel#sectionCount { color: @muted; font-size: 9pt; }
QLabel#chip { background: @accent_soft; color: @accent; border-radius: 9px; padding: 2px 9px; font-size: 9pt;
              font-weight: 600; }
QLabel#chip[kind="dirty"] { background: transparent; color: @warn; padding: 2px 0; }
QLabel#status { color: @muted; font-size: 9pt; }
QLabel#status[kind="ok"] { color: @ok; }
QLabel#status[kind="warn"] { color: @warn; }
QLabel#status[kind="err"] { color: @err; }

/* ---------- popup de exemplo ---------- */
QFrame#popup { background: @surface; border: 1px solid @border_strong; border-radius: 12px; }
QLabel#popupTitle { font-size: 10.5pt; font-weight: 600; }
QLabel#caption { color: @muted; font-size: 8pt; font-weight: 700; }
QLabel#code { background: @subtle; border: 1px solid transparent; border-radius: 8px; padding: 8px 10px; }
QFrame#variant { background: transparent; border: none; }
QFrame#variant[current="true"] QLabel#code { background: @accent_soft; border: 1px solid @accent; }
QLabel#variantName { font-weight: 600; font-size: 9pt; }
QLabel#currentTag { color: @accent; font-size: 8.5pt; font-weight: 600; }

/* ---------- menus e barras ---------- */
QMenu { background: @surface; border: 1px solid @border_strong; border-radius: 10px; padding: 6px; }
QMenu::item { padding: 7px 28px 7px 14px; border-radius: 6px; }
QMenu::item:selected { background: @accent_soft; color: @text; }
QMenu::item:disabled { color: @placeholder; }
QMenu::separator { height: 1px; background: @border; margin: 5px 8px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 2px; }
QScrollBar::handle:vertical { background: @border_strong; border-radius: 4px; min-height: 36px; margin: 0 2px; }
QScrollBar::handle:vertical:hover { background: @muted; }
QScrollBar:horizontal { background: transparent; height: 12px; margin: 2px; }
QScrollBar::handle:horizontal { background: @border_strong; border-radius: 4px; min-width: 36px; margin: 2px 0; }
QScrollBar::handle:horizontal:hover { background: @muted; }
QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; background: none; }
QScrollBar::add-page, QScrollBar::sub-page { background: none; }
"""
    values = dict(c)
    values["chev_down"] = icon_url("chevron-down", c["muted"])
    for key in sorted(values, key=len, reverse=True):
        qss = qss.replace("@" + key, str(values[key]))
    return qss


def _palette(c: dict) -> QPalette:
    pal = QPalette()
    q = QColor
    pal.setColor(QPalette.ColorRole.Window, q(c["bg"]))
    pal.setColor(QPalette.ColorRole.WindowText, q(c["text"]))
    pal.setColor(QPalette.ColorRole.Base, q(c["surface"]))
    pal.setColor(QPalette.ColorRole.AlternateBase, q(c["subtle"]))
    pal.setColor(QPalette.ColorRole.Text, q(c["text"]))
    pal.setColor(QPalette.ColorRole.Button, q(c["surface"]))
    pal.setColor(QPalette.ColorRole.ButtonText, q(c["text"]))
    pal.setColor(QPalette.ColorRole.Highlight, q(c["accent"]))
    pal.setColor(QPalette.ColorRole.HighlightedText, q(c["on_accent"]))
    pal.setColor(QPalette.ColorRole.ToolTipBase, q(c["text"]))
    pal.setColor(QPalette.ColorRole.ToolTipText, q(c["bg"]))
    pal.setColor(QPalette.ColorRole.PlaceholderText, q(c["placeholder"]))
    for role in (QPalette.ColorRole.Text, QPalette.ColorRole.WindowText, QPalette.ColorRole.ButtonText):
        pal.setColor(QPalette.ColorGroup.Disabled, role, q(c["placeholder"]))
    return pal


def system_is_dark(app: QApplication) -> bool:
    try:
        return app.styleHints().colorScheme() == Qt.ColorScheme.Dark
    except Exception:  # Qt < 6.5
        return False


def apply(app: QApplication, mode: str = "auto") -> bool:
    """Aplica o tema (``auto``, ``light`` ou ``dark``). Retorna True se ficou escuro."""
    global _current
    dark = system_is_dark(app) if mode == "auto" else mode == "dark"
    _current = DARK if dark else LIGHT
    app.setStyle("Fusion")
    font = QFont("Segoe UI", 10)
    font.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    app.setFont(font)
    app.setPalette(_palette(_current))
    app.setStyleSheet(build_qss(_current))
    return dark


def editor_font() -> QFont:
    f = QFont()
    f.setFamilies(["Cascadia Code", "Cascadia Mono", "JetBrains Mono", "Consolas", "Courier New"])
    f.setStyleHint(QFont.StyleHint.Monospace)
    f.setFixedPitch(True)
    f.setPointSizeF(10.5)
    return f


def rect_f(w: int, h: int) -> QRectF:
    return QRectF(0, 0, w, h)
