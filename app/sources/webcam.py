"""Sorgente webcam / UVC via OpenCV.

Copre webcam USB, fotocamere in 'modalita' webcam' (UVC) e, su macOS, anche la
Continuity Camera dell'iPhone (appare come normale dispositivo video).
"""
from __future__ import annotations

import cv2
import numpy as np

from app.sources.base import CameraSource


class WebcamSource(CameraSource):
    def __init__(self, index: int = 0, width: int = 1920, height: int = 1080, name: str | None = None):
        self.index = index
        self.width = width
        self.height = height
        self.name = name or f"Webcam {index}"
        self._cap: cv2.VideoCapture | None = None

    def open(self) -> None:
        cap = cv2.VideoCapture(self.index)
        if not cap.isOpened():
            cap.release()
            raise RuntimeError(
                f"Impossibile aprire la webcam {self.index}. "
                "Verifica il collegamento e i permessi Fotocamera in Impostazioni di sistema."
            )
        # Richiede alta risoluzione (la webcam sceglie il valore supportato piu' vicino).
        cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
        cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
        self._cap = cap

    def read(self) -> np.ndarray | None:
        if self._cap is None:
            return None
        ok, frame = self._cap.read()
        return frame if ok else None

    def close(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None

    def is_open(self) -> bool:
        return self._cap is not None and self._cap.isOpened()
