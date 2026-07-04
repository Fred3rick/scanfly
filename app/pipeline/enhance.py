"""Enhancement 'documento perfetto': ombre/riflessi, bilanciamento, contrasto.

Modalita' disponibili:
- 'original'   nessuna elaborazione
- 'auto'       rimozione ombre + bilanciamento bianco + contrasto (resa a colori pulita)
- 'grayscale'  scala di grigi con illuminazione normalizzata
- 'blackwhite' bianco e nero (sogliatura adattiva), ideale per testo
"""
from __future__ import annotations

import cv2
import numpy as np

MODES = ("original", "auto", "grayscale", "blackwhite")


def remove_shadows(bgr: np.ndarray) -> np.ndarray:
    """Normalizza l'illuminazione stimando lo sfondo canale per canale.

    Dilatazione + median blur ricostruiscono lo 'sfondo' (carta illuminata in
    modo non uniforme); sottraendolo si eliminano ombre e gradienti.
    """
    planes = cv2.split(bgr)
    out = []
    kernel = np.ones((7, 7), np.uint8)
    for plane in planes:
        bg = cv2.medianBlur(cv2.dilate(plane, kernel), 21)
        diff = 255 - cv2.absdiff(plane, bg)
        norm = cv2.normalize(diff, None, 0, 255, cv2.NORM_MINMAX, cv2.CV_8UC1)
        out.append(norm)
    return cv2.merge(out)


def white_balance(bgr: np.ndarray) -> np.ndarray:
    """Bilanciamento del bianco 'gray world': porta il grigio medio in equilibrio."""
    result = bgr.astype(np.float32)
    avg = result.reshape(-1, 3).mean(axis=0)
    scale = avg.mean() / (avg + 1e-6)
    result *= scale
    return np.clip(result, 0, 255).astype(np.uint8)


def apply_clahe(bgr: np.ndarray, clip: float = 2.0) -> np.ndarray:
    """Contrasto adattivo (CLAHE) sul canale di luminanza in spazio LAB."""
    lab = cv2.cvtColor(bgr, cv2.COLOR_BGR2LAB)
    l, a, b = cv2.split(lab)
    clahe = cv2.createCLAHE(clipLimit=clip, tileGridSize=(8, 8))
    l = clahe.apply(l)
    return cv2.cvtColor(cv2.merge((l, a, b)), cv2.COLOR_LAB2BGR)


def to_grayscale(bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(remove_shadows(bgr), cv2.COLOR_BGR2GRAY)
    return cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)


def to_blackwhite(bgr: np.ndarray) -> np.ndarray:
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    bw = cv2.adaptiveThreshold(
        gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C, cv2.THRESH_BINARY, 31, 12
    )
    return cv2.cvtColor(bw, cv2.COLOR_GRAY2BGR)


def enhance(bgr: np.ndarray, mode: str = "auto") -> np.ndarray:
    """Applica la modalita' scelta. Ritorna sempre un'immagine BGR."""
    if mode == "original":
        return bgr
    if mode == "grayscale":
        return to_grayscale(bgr)
    if mode == "blackwhite":
        return to_blackwhite(bgr)
    # 'auto': resa a colori pulita
    out = remove_shadows(bgr)
    out = white_balance(out)
    return apply_clahe(out, clip=1.5)
