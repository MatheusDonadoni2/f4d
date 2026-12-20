"""Ícone do aplicativo, desenhado em código (sem arquivo de imagem): um quadrado arredondado com um "F".

O mesmo desenho gera o ``packaging/icon/f4d.ico`` (veja ``scripts/gerar_icone.py``).
"""
from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QIcon, QImage, QLinearGradient, QPainter, QPixmap

SIZES = (16, 24, 32, 48, 64, 128, 256)
TOP, BOTTOM = "#6B79F2", "#4F5BE8"  # as cores de destaque do tema


def render(size: int) -> QImage:
    img = QImage(size, size, QImage.Format.Format_ARGB32)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    grad = QLinearGradient(0, 0, 0, size)
    grad.setColorAt(0, QColor(TOP))
    grad.setColorAt(1, QColor(BOTTOM))
    p.setBrush(grad)
    p.drawRoundedRect(QRectF(0, 0, size, size), size * 0.22, size * 0.22)

    p.setBrush(QColor("#FFFFFF"))
    w = size * 0.15            # espessura dos traços
    x, top, bottom = size * 0.30, size * 0.22, size * 0.78
    r = w * 0.35
    p.drawRoundedRect(QRectF(x, top, w, bottom - top), r, r)            # haste
    p.drawRoundedRect(QRectF(x, top, size * 0.42, w), r, r)             # barra de cima
    p.drawRoundedRect(QRectF(x, size * 0.46, size * 0.31, w), r, r)     # barra do meio
    p.end()
    return img


def app_icon() -> QIcon:
    icon = QIcon()
    for s in SIZES:
        icon.addPixmap(QPixmap.fromImage(render(s)))
    return icon
