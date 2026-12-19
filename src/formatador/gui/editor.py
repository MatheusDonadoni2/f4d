"""Editor de código: números de linha e guias verticais de indentação (hierarquia do aninhamento)."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRect, QSize, Qt
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QTextBlock
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from . import theme

SCAN_LIMIT = 200  # linhas olhadas para cima/baixo ao decidir o nível de linhas em branco


class _Gutter(QWidget):
    def __init__(self, editor: "CodeEditor"):
        super().__init__(editor)
        self.editor = editor

    def sizeHint(self) -> QSize:  # noqa: N802
        return QSize(self.editor.gutter_width(), 0)

    def paintEvent(self, e) -> None:  # noqa: N802
        self.editor.paint_gutter(e)

    def wheelEvent(self, e) -> None:  # noqa: N802
        self.editor.wheelEvent(e)


class CodeEditor(QPlainTextEdit):
    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.show_numbers = True
        self.show_guides = True
        self.indent_unit = 2   # colunas por nível de indentação
        self.tab_cols = 4      # largura de um TAB, em colunas
        self._gutter = _Gutter(self)
        self.blockCountChanged.connect(self._update_gutter_width)
        self.updateRequest.connect(self._on_update_request)
        self.cursorPositionChanged.connect(self._on_cursor_moved)
        self._update_gutter_width()

    # ------------------------------------------------------------ opções
    def set_show_numbers(self, on: bool) -> None:
        self.show_numbers = on
        self._update_gutter_width()
        self._gutter.setVisible(on)
        self.viewport().update()

    def set_show_guides(self, on: bool) -> None:
        self.show_guides = on
        self.viewport().update()

    def set_indent(self, unit_cols: int, tab_cols: int = 4) -> None:
        """Colunas por nível (tamanho da indentação configurado; com TAB, a largura do TAB)."""
        self.indent_unit = max(1, int(unit_cols))
        self.tab_cols = max(1, int(tab_cols))
        self.setTabStopDistance(self.fontMetrics().horizontalAdvance(" ") * self.tab_cols)
        self.viewport().update()

    # ------------------------------------------------------ números de linha
    def gutter_width(self) -> int:
        if not self.show_numbers:
            return 0
        digits = max(3, len(str(max(1, self.blockCount()))))
        return 22 + self.fontMetrics().horizontalAdvance("9") * digits

    def _update_gutter_width(self, *_args) -> None:
        self.setViewportMargins(self.gutter_width(), 0, 0, 0)

    def _on_update_request(self, rect: QRect, dy: int) -> None:
        if dy:
            self._gutter.scroll(0, dy)
        else:
            self._gutter.update(0, rect.y(), self._gutter.width(), rect.height())
        if rect.contains(self.viewport().rect()):
            self._update_gutter_width()

    def _on_cursor_moved(self) -> None:
        self._gutter.update()
        self.viewport().update()  # a guia ativa acompanha o cursor

    def resizeEvent(self, e) -> None:  # noqa: N802
        super().resizeEvent(e)
        cr = self.contentsRect()
        self._gutter.setGeometry(QRect(cr.left(), cr.top(), self.gutter_width(), cr.height()))

    def paint_gutter(self, e) -> None:
        if not self.show_numbers:
            return
        c = theme.colors()
        p = QPainter(self._gutter)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        font = QFont(self.font())
        font.setPointSizeF(max(8.0, self.font().pointSizeF() - 1.0))
        p.setFont(font)
        current = self.textCursor().blockNumber()
        block = self.firstVisibleBlock()
        number = block.blockNumber()
        top = self.blockBoundingGeometry(block).translated(self.contentOffset()).top()
        bottom = top + self.blockBoundingRect(block).height()
        width = self._gutter.width() - 10
        muted, strong = QColor(c["placeholder"]), QColor(c["text"])
        while block.isValid() and top <= e.rect().bottom():
            if block.isVisible() and bottom >= e.rect().top():
                p.setPen(strong if number == current else muted)
                p.drawText(0, int(top), width, self.fontMetrics().height(), Qt.AlignmentFlag.AlignRight, str(number + 1))
            block = block.next()
            top = bottom
            bottom = top + self.blockBoundingRect(block).height()
            number += 1

    # --------------------------------------------------- guias de indentação
    def indent_cols(self, text: str) -> int:
        """Colunas de indentação do início da linha (-1 se a linha é vazia ou só espaços)."""
        cols = 0
        for ch in text:
            if ch == " ":
                cols += 1
            elif ch == "\t":
                cols += self.tab_cols - cols % self.tab_cols
            else:
                return cols
        return -1

    def block_level(self, block: QTextBlock) -> int:
        """Nível de aninhamento de uma linha. Linha em branco herda o menor nível entre vizinhas com texto."""
        cols = self.indent_cols(block.text())
        if cols >= 0:
            return cols // self.indent_unit
        up = down = None
        b, n = block.previous(), 0
        while b.isValid() and n < SCAN_LIMIT:
            c = self.indent_cols(b.text())
            if c >= 0:
                up = c // self.indent_unit
                break
            b, n = b.previous(), n + 1
        b, n = block.next(), 0
        while b.isValid() and n < SCAN_LIMIT:
            c = self.indent_cols(b.text())
            if c >= 0:
                down = c // self.indent_unit
                break
            b, n = b.next(), n + 1
        if up is None or down is None:
            return 0
        return min(up, down)

    def paintEvent(self, e) -> None:  # noqa: N802
        super().paintEvent(e)
        if not self.show_guides:
            return
        rows: list[tuple[float, float, int, bool]] = []  # (topo, base, nível, é a linha do cursor)
        cur_no = self.textCursor().blockNumber()
        block = self.firstVisibleBlock()
        while block.isValid():
            geo = self.blockBoundingGeometry(block).translated(self.contentOffset())
            if geo.top() > e.rect().bottom():
                break
            if block.isVisible() and geo.bottom() >= e.rect().top():
                rows.append((geo.top(), geo.bottom(), self.block_level(block), block.blockNumber() == cur_no))
            block = block.next()
        if not rows or max(r[2] for r in rows) == 0:
            return
        # guia ativa: a do nível da linha do cursor, no trecho contínuo de linhas que a contêm
        active_level, lo, hi = 0, -1, -1
        for idx, r in enumerate(rows):
            if r[3]:
                active_level = r[2]
                lo = hi = idx
                while lo > 0 and rows[lo - 1][2] >= active_level:
                    lo -= 1
                while hi + 1 < len(rows) and rows[hi + 1][2] >= active_level:
                    hi += 1
                break
        c = theme.colors()
        faint = QColor(c["border_strong"])
        faint.setAlphaF(0.75)
        strong = QColor(c["accent"])
        strong.setAlphaF(0.85)
        char_w = self.fontMetrics().horizontalAdvance(" ")
        x0 = self.contentOffset().x() + self.document().documentMargin()
        p = QPainter(self.viewport())
        for idx, (top, bottom, level, _cur) in enumerate(rows):
            for k in range(1, level + 1):
                x = round(x0 + (k - 1) * self.indent_unit * char_w) + 0.5
                is_active = k == active_level and lo <= idx <= hi
                p.setPen(QPen(strong if is_active else faint, 1))
                p.drawLine(QPointF(x, top), QPointF(x, bottom))
        p.end()
