"""Rilevamento della nitidezza: scarta gli scatti mossi o sfocati."""
from __future__ import annotations

import cv2
import numpy as np


def sharpness_score(image: np.ndarray) -> float:
    """Varianza del Laplaciano: piu' e' alta, piu' l'immagine e' a fuoco."""
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    return float(cv2.Laplacian(gray, cv2.CV_64F).var())


def is_sharp(image: np.ndarray, threshold: float = 60.0) -> tuple[bool, float]:
    """Ritorna (nitida?, punteggio). Soglia tarabile nelle impostazioni."""
    score = sharpness_score(image)
    return score >= threshold, score
