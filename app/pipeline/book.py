"""Modalita' libro: divisione di una doppia pagina (libro aperto) in due pagine.

L'avanzamento automatico al giro pagina non richiede codice dedicato: quando si
gira la pagina il documento si muove molto, il tracker di stabilita' esce dal
cooldown e, appena la nuova doppia pagina e' ferma, scatta di nuovo.
"""
from __future__ import annotations

import cv2
import numpy as np


def find_gutter_x(bgr: np.ndarray, band: float = 0.18) -> int:
    """Colonna del dorso (gutter): la piu' scura nella fascia centrale.

    `band` = semi-ampiezza della fascia centrale in cui cercarlo (0.18 -> 32%..68%).
    """
    gray = cv2.cvtColor(bgr, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    lo = int(w * (0.5 - band))
    hi = int(w * (0.5 + band))
    profile = gray[:, lo:hi].mean(axis=0).astype(np.float32)
    # Leviga il profilo per non farsi ingannare dal rumore.
    if profile.size >= 9:
        profile = cv2.GaussianBlur(profile.reshape(-1, 1), (9, 1), 0).ravel()
    x = lo + int(np.argmin(profile))
    # Sicurezza: se cade troppo ai bordi, taglia al centro.
    if x < w * 0.30 or x > w * 0.70:
        x = w // 2
    return x


def split_two_pages(bgr: np.ndarray) -> list[np.ndarray]:
    """Divide una doppia pagina in [sinistra, destra]. Se troppo stretta, non divide."""
    h, w = bgr.shape[:2]
    if w < 200:
        return [bgr]
    x = find_gutter_x(bgr)
    left = bgr[:, :x]
    right = bgr[:, x:]
    pages = [p for p in (left, right) if p.shape[1] >= 20]
    return pages if pages else [bgr]
