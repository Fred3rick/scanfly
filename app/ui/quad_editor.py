"""Editor manuale dei bordi di una pagina.

Mostra lo scatto originale con il quadrilatero dei bordi sovraimpresso: gli
angoli si trascinano con il mouse (con lente d'ingrandimento per la precisione)
o si spostano di 1 px con le frecce (Shift = 10 px). Un pannello laterale mostra
l'anteprima del risultato raddrizzato. Alla conferma il chiamante rielabora la
pagina con `app.pipeline.scanner.reprocess`.
"""
from __future__ import annotations

from typing import Callable

import cv2
import numpy as np
from PySide6.QtCore import QPointF, QRectF, Qt, Signal
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen, QPolygonF
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.pipeline.geometry import four_point_transform, order_points
from app.ui.imageutil import bgr_to_qimage, bgr_to_thumbnail

_QUAD_COLOR = QColor(40, 220, 90)     # stesso verde dell'anteprima live
_HANDLE_RADIUS = 7                    # raggio disegnato della maniglia (px widget)
_HIT_RADIUS = 16                      # raggio di aggancio del mouse (px widget)
_LOUPE_SIZE = 160                     # lato della lente (px widget)
_LOUPE_ZOOM = 3.0
_DISPLAY_MAX = 1600                   # lato max dell'immagine usata per il disegno


def default_quad(width: int, height: int, inset_ratio: float = 0.03) -> np.ndarray:
    """Quadrilatero di partenza quando il bordo non e' stato trovato: foto
    intera, rientrata un poco per rendere subito visibili le maniglie."""
    dx, dy = width * inset_ratio, height * inset_ratio
    return np.array(
        [[dx, dy], [width - 1 - dx, dy], [width - 1 - dx, height - 1 - dy], [dx, height - 1 - dy]],
        dtype=np.float32,
    )


class QuadCanvas(QWidget):
    """Tela con lo scatto e le 4 maniglie trascinabili del quadrilatero."""

    quad_changed = Signal()  # emesso a fine trascinamento o dopo un nudge

    def __init__(self, source_bgr: np.ndarray, quad: np.ndarray | None):
        super().__init__()
        self.setMinimumSize(480, 360)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)

        self.source = source_bgr
        sh, sw = source_bgr.shape[:2]
        # Copia ridotta per il disegno (lo scatto full-res sarebbe lento da
        # scalare a ogni paintEvent); la lente invece attinge al full-res.
        disp_scale = min(1.0, _DISPLAY_MAX / max(sh, sw))
        disp = (
            cv2.resize(source_bgr, (max(1, round(sw * disp_scale)), max(1, round(sh * disp_scale))),
                       interpolation=cv2.INTER_AREA)
            if disp_scale < 1.0
            else source_bgr
        )
        self._display = bgr_to_qimage(disp)

        self._quad = (
            order_points(quad) if quad is not None else default_quad(sw, sh)
        ).astype(np.float32)
        self._selected = 0     # angolo attivo per la tastiera
        self._dragging = -1    # angolo in trascinamento col mouse (-1 = nessuno)

    # ----------------------------------------------------------------- API
    def quad(self) -> np.ndarray:
        return self._quad.copy()

    def set_quad(self, quad: np.ndarray) -> None:
        self._quad = order_points(quad).astype(np.float32)
        self._clamp_all()
        self.update()
        self.quad_changed.emit()

    def select_corner(self, index: int) -> None:
        self._selected = index % 4
        self.update()

    def nudge(self, dx: float, dy: float) -> None:
        """Sposta l'angolo selezionato di (dx, dy) px dello scatto originale."""
        self._quad[self._selected] += (dx, dy)
        self._clamp_all()
        self.update()
        self.quad_changed.emit()

    # ------------------------------------------------------- trasformazioni
    def _fit(self) -> tuple[float, float, float]:
        """(offset_x, offset_y, scala) per adattare lo scatto al widget."""
        sh, sw = self.source.shape[:2]
        area = self.rect()
        scale = min(area.width() / sw, area.height() / sh)
        return (area.width() - sw * scale) / 2, (area.height() - sh * scale) / 2, scale

    def _to_widget(self, pt: np.ndarray) -> QPointF:
        ox, oy, s = self._fit()
        return QPointF(ox + float(pt[0]) * s, oy + float(pt[1]) * s)

    def _to_source(self, pos) -> np.ndarray:
        ox, oy, s = self._fit()
        return np.array([(pos.x() - ox) / s, (pos.y() - oy) / s], dtype=np.float32)

    def _clamp_all(self) -> None:
        sh, sw = self.source.shape[:2]
        self._quad[:, 0] = np.clip(self._quad[:, 0], 0, sw - 1)
        self._quad[:, 1] = np.clip(self._quad[:, 1], 0, sh - 1)

    def _hit_corner(self, pos) -> int:
        for i in range(4):
            if (self._to_widget(self._quad[i]) - QPointF(pos)).manhattanLength() <= _HIT_RADIUS:
                return i
        return -1

    # ---------------------------------------------------------------- mouse
    def mousePressEvent(self, event) -> None:
        i = self._hit_corner(event.position())
        if i >= 0:
            self._dragging = i
            self._selected = i
            self.update()

    def mouseMoveEvent(self, event) -> None:
        if self._dragging >= 0:
            self._quad[self._dragging] = self._to_source(event.position())
            self._clamp_all()
            self.update()
        else:
            over = self._hit_corner(event.position()) >= 0
            self.setCursor(Qt.CursorShape.CrossCursor if over else Qt.CursorShape.ArrowCursor)

    def mouseReleaseEvent(self, _event) -> None:
        if self._dragging >= 0:
            self._dragging = -1
            self.update()
            self.quad_changed.emit()

    def focusNextPrevChild(self, _next: bool) -> bool:
        # Tab resta al canvas (cambia l'angolo selezionato, non il focus).
        return False

    def keyPressEvent(self, event) -> None:
        step = 10.0 if event.modifiers() & Qt.KeyboardModifier.ShiftModifier else 1.0
        moves = {
            Qt.Key.Key_Left: (-step, 0.0),
            Qt.Key.Key_Right: (step, 0.0),
            Qt.Key.Key_Up: (0.0, -step),
            Qt.Key.Key_Down: (0.0, step),
        }
        if event.key() in moves:
            self.nudge(*moves[event.key()])
        elif event.key() == Qt.Key.Key_Tab:
            self.select_corner(self._selected + 1)
        else:
            super().keyPressEvent(event)

    # --------------------------------------------------------------- disegno
    def paintEvent(self, _event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.fillRect(self.rect(), QColor(18, 18, 20))

        ox, oy, s = self._fit()
        sh, sw = self.source.shape[:2]
        img_rect = QRectF(ox, oy, sw * s, sh * s)
        painter.drawImage(img_rect, self._display)

        pts = [self._to_widget(p) for p in self._quad]
        poly = QPolygonF(pts)

        # Velo scuro fuori dal quadrilatero: mette a fuoco la zona che restera'.
        outside = QPainterPath()
        outside.addRect(img_rect)
        inside = QPainterPath()
        inside.addPolygon(poly)
        inside.closeSubpath()
        painter.fillPath(outside.subtracted(inside), QColor(0, 0, 0, 110))

        painter.setPen(QPen(_QUAD_COLOR, 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawPolygon(poly)

        for i, p in enumerate(pts):
            selected = i == self._selected
            painter.setPen(QPen(QColor(255, 255, 255), 2))
            painter.setBrush(QBrush(_QUAD_COLOR if selected else QColor(255, 255, 255)))
            painter.drawEllipse(p, _HANDLE_RADIUS, _HANDLE_RADIUS)

        if self._dragging >= 0:
            self._draw_loupe(painter, self._dragging)

    def _draw_loupe(self, painter: QPainter, corner: int) -> None:
        """Lente d'ingrandimento sull'angolo trascinato, dal full-res."""
        sh, sw = self.source.shape[:2]
        cx, cy = self._quad[corner]
        half = int(_LOUPE_SIZE / _LOUPE_ZOOM / 2)
        x0, y0 = int(cx) - half, int(cy) - half
        x1, y1 = x0 + 2 * half, y0 + 2 * half
        # Ritaglio con padding ai bordi, cosi' la lente resta centrata sull'angolo.
        pad_l, pad_t = max(0, -x0), max(0, -y0)
        pad_r, pad_b = max(0, x1 - sw), max(0, y1 - sh)
        crop = self.source[max(0, y0):min(sh, y1), max(0, x0):min(sw, x1)]
        if crop.size == 0:
            return
        crop = cv2.copyMakeBorder(crop, pad_t, pad_b, pad_l, pad_r, cv2.BORDER_CONSTANT)
        zoom = cv2.resize(crop, (_LOUPE_SIZE, _LOUPE_SIZE), interpolation=cv2.INTER_NEAREST)

        # Posiziona la lente vicino all'angolo, dentro il widget e lontana dal cursore.
        anchor = self._to_widget(self._quad[corner])
        lx = anchor.x() + 24 if anchor.x() + 24 + _LOUPE_SIZE < self.width() else anchor.x() - 24 - _LOUPE_SIZE
        ly = anchor.y() - _LOUPE_SIZE - 24 if anchor.y() - _LOUPE_SIZE - 24 > 0 else anchor.y() + 24
        rect = QRectF(lx, ly, _LOUPE_SIZE, _LOUPE_SIZE)

        path = QPainterPath()
        path.addEllipse(rect)
        painter.save()
        painter.setClipPath(path)
        painter.drawImage(rect, bgr_to_qimage(zoom))
        # Mirino al centro della lente = posizione esatta dell'angolo.
        painter.setPen(QPen(_QUAD_COLOR, 1))
        painter.drawLine(QPointF(rect.center().x(), rect.top()), QPointF(rect.center().x(), rect.bottom()))
        painter.drawLine(QPointF(rect.left(), rect.center().y()), QPointF(rect.right(), rect.center().y()))
        painter.restore()
        # Solo il contorno: il brush pieno delle maniglie coprirebbe l'immagine.
        painter.setPen(QPen(QColor(255, 255, 255), 2))
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.drawEllipse(rect)


class QuadEditorDialog(QDialog):
    """Dialog: canvas a sinistra, anteprima raddrizzata e comandi a destra."""

    def __init__(
        self,
        parent,
        source_bgr: np.ndarray,
        quad: np.ndarray | None = None,
        detect: Callable[[np.ndarray], np.ndarray | None] | None = None,
        book_mode: bool = False,
    ):
        super().__init__(parent)
        title = "Modifica bordi"
        if book_mode:
            title += " — doppia pagina (aggiorna entrambe le metà)"
        self.setWindowTitle(title)
        self.resize(980, 620)

        self._detect = detect
        self.canvas = QuadCanvas(source_bgr, quad)
        self.canvas.quad_changed.connect(self._update_preview)

        # Versione ridotta dello scatto per l'anteprima raddrizzata (veloce).
        sh, sw = source_bgr.shape[:2]
        self._preview_scale = min(1.0, 900 / max(sh, sw))
        self._preview_src = (
            cv2.resize(source_bgr, (round(sw * self._preview_scale), round(sh * self._preview_scale)),
                       interpolation=cv2.INTER_AREA)
            if self._preview_scale < 1.0
            else source_bgr
        )

        side = QVBoxLayout()
        side_title = QLabel("Anteprima raddrizzata")
        side_title.setStyleSheet("font-weight: 600;")
        side.addWidget(side_title)
        self._preview = QLabel()
        self._preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._preview.setFixedWidth(260)
        self._preview.setMinimumHeight(300)
        side.addWidget(self._preview, 1)

        hint = QLabel(
            "Trascina gli angoli (lente per la precisione).\n"
            "Frecce: 1 px · Shift+frecce: 10 px · Tab: cambia angolo."
        )
        hint.setStyleSheet("color: palette(placeholder-text); font-size: 11px;")
        hint.setWordWrap(True)
        side.addWidget(hint)

        self.detect_btn = QPushButton("Rileva di nuovo")
        self.detect_btn.clicked.connect(self._redetect)
        self.detect_btn.setEnabled(detect is not None)
        side.addWidget(self.detect_btn)

        self.full_btn = QPushButton("Intero foglio")
        self.full_btn.clicked.connect(self._full_frame)
        side.addWidget(self.full_btn)

        buttons = QDialogButtonBox()
        apply_btn = buttons.addButton("Applica", QDialogButtonBox.ButtonRole.AcceptRole)
        buttons.addButton("Annulla", QDialogButtonBox.ButtonRole.RejectRole)
        apply_btn.setDefault(True)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        side.addWidget(buttons)

        layout = QHBoxLayout(self)
        layout.addWidget(self.canvas, 1)
        layout.addLayout(side)

        self._update_preview()

    # ----------------------------------------------------------------- API
    def result_quad(self) -> np.ndarray:
        """Quadrilatero finale, ordinato, in coordinate dello scatto."""
        return order_points(self.canvas.quad())

    # ------------------------------------------------------------- comandi
    def _redetect(self) -> None:
        if self._detect is None:
            return
        quad = self._detect(self.canvas.source)
        if quad is not None:
            self.canvas.set_quad(quad)
        else:
            self._preview.setText("Nessun bordo trovato")

    def _full_frame(self) -> None:
        sh, sw = self.canvas.source.shape[:2]
        self.canvas.set_quad(
            np.array([[0, 0], [sw - 1, 0], [sw - 1, sh - 1], [0, sh - 1]], dtype=np.float32)
        )

    def _update_preview(self) -> None:
        quad = self.canvas.quad() * self._preview_scale
        warped = four_point_transform(self._preview_src, quad)
        self._preview.setPixmap(bgr_to_thumbnail(warped, max_side=250))
