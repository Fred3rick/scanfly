"""Anteprima live con overlay del bordo rilevato e stato dell'auto-scatto."""
from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QPainter, QPen, QPolygonF
from PySide6.QtWidgets import QWidget

from app.ui.imageutil import bgr_to_qimage

_STATE_COLOR = {
    "idle": QColor(180, 180, 180),
    "moving": QColor(255, 170, 0),
    "holding": QColor(255, 215, 0),
    "ready": QColor(40, 220, 90),
    "cooldown": QColor(0, 160, 220),
}
_STATE_LABEL = {
    "idle": "In attesa di un documento…",
    "moving": "Tieni fermo…",
    "holding": "Fermo — scatto tra poco",
    "ready": "Scatto!",
    "cooldown": "Fatto — sposta la pagina",
}


class PreviewWidget(QWidget):
    def __init__(self):
        super().__init__()
        self.setMinimumSize(560, 400)
        self._qimg = None
        self._overlay = {}

    def set_frame(self, bgr, overlay: dict) -> None:
        self._qimg = bgr_to_qimage(bgr)
        self._overlay = overlay or {}
        self.update()

    def clear(self) -> None:
        self._qimg = None
        self._overlay = {}
        self.update()

    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.fillRect(self.rect(), QColor(18, 18, 20))

        if self._qimg is None:
            painter.setPen(QColor(170, 170, 170))
            painter.drawText(self.rect(), Qt.AlignmentFlag.AlignCenter, "In attesa del video dal telefono…")
            return

        area = self.rect()
        iw, ih = self._qimg.width(), self._qimg.height()
        scale = min(area.width() / iw, area.height() / ih)
        dw, dh = iw * scale, ih * scale
        ox = (area.width() - dw) / 2
        oy = (area.height() - dh) / 2
        painter.drawImage(QRectF(ox, oy, dw, dh), self._qimg)

        state = self._overlay.get("state", "idle")
        color = _STATE_COLOR.get(state, QColor(40, 220, 90))
        quad = self._overlay.get("quad")
        if quad is not None:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            pts = [QPointF(ox + px * scale, oy + py * scale) for (px, py) in quad]
            painter.setPen(QPen(color, 3))
            painter.setBrush(QBrush(QColor(color.red(), color.green(), color.blue(), 45)))
            painter.drawPolygon(QPolygonF(pts))

        # Barra di avanzamento del conto alla rovescia.
        progress = float(self._overlay.get("progress", 0.0))
        if state in ("holding", "moving") and progress > 0:
            painter.fillRect(QRectF(ox + 10, oy + dh - 22, (dw - 20) * progress, 10), color)

        # Etichetta di stato.
        painter.setPen(color)
        painter.drawText(int(ox + 12), int(oy + 26), _STATE_LABEL.get(state, ""))
