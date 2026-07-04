"""Conversioni immagine OpenCV (BGR) <-> Qt."""
from __future__ import annotations

import cv2
import numpy as np
from PySide6.QtGui import QImage, QPixmap


def bgr_to_qimage(bgr: np.ndarray) -> QImage:
    rgb = cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB)
    rgb = np.ascontiguousarray(rgb)
    h, w = rgb.shape[:2]
    # .copy() -> la QImage possiede i propri dati (il buffer numpy puo' morire).
    return QImage(rgb.data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()


def bgr_to_thumbnail(bgr: np.ndarray, max_side: int = 160) -> QPixmap:
    h, w = bgr.shape[:2]
    scale = max_side / float(max(h, w))
    small = cv2.resize(bgr, (max(1, int(w * scale)), max(1, int(h * scale))))
    return QPixmap.fromImage(bgr_to_qimage(small))
