"""Sorgente sintetica per test e selftest: una 'pagina' che si muove e si ferma.

Non e' selezionabile dall'utente: serve a collaudare l'intera pipeline
(rilevamento -> stabilita' -> scatto -> raddrizzamento -> enhancement) senza un
telefono collegato, anche dentro il bundle impacchettato (selftest).
"""
from __future__ import annotations

import time

import cv2
import numpy as np

from app.sources.base import CameraSource


def _make_background(h: int, w: int) -> np.ndarray:
    rng = np.random.default_rng(42)
    base = rng.integers(60, 110, size=(h, w, 3), dtype=np.uint8)
    return cv2.GaussianBlur(base, (0, 0), 8)


def _make_page(pw: int, ph: int) -> np.ndarray:
    page = np.full((ph, pw, 3), 250, dtype=np.uint8)
    # Titolo
    cv2.rectangle(page, (40, 40), (pw - 40, 90), (30, 30, 30), -1)
    # Righe di 'testo'
    y = 140
    rng = np.random.default_rng(7)
    while y < ph - 60:
        x2 = pw - 40 - int(rng.integers(0, pw // 4))
        cv2.line(page, (40, y), (x2, y), (40, 40, 40), 6)
        y += 46
    return page


class SyntheticSource(CameraSource):
    def __init__(self, size: tuple[int, int] = (720, 960), settle_seconds: float = 0.8):
        self.h, self.w = size
        self.settle_seconds = settle_seconds
        self.name = "Sorgente di test"
        self._bg = _make_background(self.h, self.w)
        self._page = _make_page(500, 680)
        self._start: float | None = None
        self._open = False

    def open(self) -> None:
        self._start = time.monotonic()
        self._open = True

    def _compose(self, offset: np.ndarray) -> np.ndarray:
        ph, pw = self._page.shape[:2]
        src = np.array([[0, 0], [pw, 0], [pw, ph], [0, ph]], dtype=np.float32)
        # Pagina leggermente inclinata (prospettiva) piu' l'oscillazione.
        cx, cy = self.w / 2, self.h / 2
        dst = np.array(
            [
                [cx - 230, cy - 300],
                [cx + 250, cy - 250],
                [cx + 230, cy + 300],
                [cx - 250, cy + 260],
            ],
            dtype=np.float32,
        ) + offset
        matrix = cv2.getPerspectiveTransform(src, dst)
        warped = cv2.warpPerspective(self._page, matrix, (self.w, self.h))
        mask = cv2.warpPerspective(
            np.full((ph, pw), 255, np.uint8), matrix, (self.w, self.h)
        )
        out = self._bg.copy()
        out[mask > 0] = warped[mask > 0]
        return out

    def read(self) -> np.ndarray | None:
        if not self._open or self._start is None:
            return None
        elapsed = time.monotonic() - self._start
        if elapsed < self.settle_seconds:
            # Fase di movimento: la pagina oscilla.
            a = 22.0
            offset = np.array([a * np.sin(elapsed * 12), a * np.cos(elapsed * 9)], dtype=np.float32)
        else:
            offset = np.array([0.0, 0.0], dtype=np.float32)
        return self._compose(offset)

    def close(self) -> None:
        self._open = False

    def is_open(self) -> bool:
        return self._open
