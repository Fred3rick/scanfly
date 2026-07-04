"""Rilevamento del documento: trova il quadrilatero della pagina inquadrata.

Strategia: si lavora su un frame ridotto per velocita', si cercano i bordi
(Canny) e, in fallback, una soglia (Otsu); tra i contorni si sceglie il
quadrilatero convesso piu' grande. Le coordinate del quad vengono poi riportate
alla risoluzione piena del frame originale.
"""
from __future__ import annotations

from dataclasses import dataclass

import cv2
import numpy as np

from app.pipeline.geometry import order_points


@dataclass
class DocumentDetection:
    """Esito del rilevamento su un frame."""

    found: bool
    quad: np.ndarray | None = None  # (4,2) float32 in coordinate del frame pieno, ordinato TL,TR,BR,BL
    area_ratio: float = 0.0  # area del quad / area del frame


def _auto_canny(gray: np.ndarray, sigma: float = 0.33) -> np.ndarray:
    """Soglie di Canny calcolate automaticamente dalla mediana dell'immagine."""
    v = float(np.median(gray))
    lower = int(max(0, (1.0 - sigma) * v))
    upper = int(min(255, (1.0 + sigma) * v))
    return cv2.Canny(gray, lower, upper)


def _largest_quad(binary: np.ndarray, frame_area: float, min_area_ratio: float, max_area_ratio: float):
    """Ritorna (quad 4x2, area_ratio) del quadrilatero convesso piu' grande, o None."""
    contours, _ = cv2.findContours(binary, cv2.RETR_LIST, cv2.CHAIN_APPROX_SIMPLE)
    best_quad = None
    best_area = 0.0
    for cnt in sorted(contours, key=cv2.contourArea, reverse=True)[:12]:
        peri = cv2.arcLength(cnt, True)
        approx = cv2.approxPolyDP(cnt, 0.02 * peri, True)
        if len(approx) != 4 or not cv2.isContourConvex(approx):
            continue
        area = cv2.contourArea(approx)
        ratio = area / frame_area
        # Scarta il quadrilatero che coincide col bordo dell'inquadratura
        # (superficie uniforme senza documento): non e' una pagina.
        if ratio > max_area_ratio:
            continue
        if ratio >= min_area_ratio and area > best_area:
            best_area = area
            best_quad = approx.reshape(4, 2).astype(np.float32)
    if best_quad is None:
        return None
    return best_quad, best_area / frame_area


class DocumentDetector:
    """Rileva la pagina in un frame BGR."""

    def __init__(self, proc_width: int = 640, min_area_ratio: float = 0.15, max_area_ratio: float = 0.985):
        self.proc_width = proc_width
        self.min_area_ratio = min_area_ratio
        self.max_area_ratio = max_area_ratio
        self._kernel = cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5))

    def detect(self, frame_bgr: np.ndarray) -> DocumentDetection:
        h, w = frame_bgr.shape[:2]
        if w == 0 or h == 0:
            return DocumentDetection(found=False)

        scale = self.proc_width / float(w)
        small = cv2.resize(frame_bgr, (self.proc_width, max(1, int(round(h * scale)))))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY)
        gray = cv2.GaussianBlur(gray, (5, 5), 0)
        frame_area = float(small.shape[0] * small.shape[1])

        # Strategia 1: bordi Canny, chiusi morfologicamente per unire i tratti.
        edges = _auto_canny(gray)
        edges = cv2.morphologyEx(edges, cv2.MORPH_CLOSE, self._kernel, iterations=2)
        result = _largest_quad(edges, frame_area, self.min_area_ratio, self.max_area_ratio)

        # Strategia 2 (fallback): sogliatura Otsu, utile con documenti chiari su
        # sfondo scuro dove Canny frammenta il bordo.
        if result is None:
            _, otsu = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            otsu = cv2.morphologyEx(otsu, cv2.MORPH_CLOSE, self._kernel, iterations=2)
            result = _largest_quad(otsu, frame_area, self.min_area_ratio, self.max_area_ratio)

        if result is None:
            return DocumentDetection(found=False)

        quad_small, area_ratio = result
        quad_full = order_points(quad_small / scale)
        return DocumentDetection(found=True, quad=quad_full, area_ratio=area_ratio)
