"""Geometria: ordinamento angoli e correzione prospettica (raddrizzamento)."""
from __future__ import annotations

import cv2
import numpy as np


def order_points(pts: np.ndarray) -> np.ndarray:
    """Ordina 4 punti come TL, TR, BR, BL (alto-sx, alto-dx, basso-dx, basso-sx)."""
    pts = np.asarray(pts, dtype=np.float32).reshape(4, 2)
    rect = np.zeros((4, 2), dtype=np.float32)

    # L'angolo in alto a sinistra ha la somma x+y minima, in basso a destra la massima.
    s = pts.sum(axis=1)
    rect[0] = pts[np.argmin(s)]
    rect[2] = pts[np.argmax(s)]

    # In alto a destra ha la differenza (y-x) minima, in basso a sinistra la massima.
    diff = np.diff(pts, axis=1).ravel()
    rect[1] = pts[np.argmin(diff)]
    rect[3] = pts[np.argmax(diff)]
    return rect


def quad_target_size(rect: np.ndarray) -> tuple[int, int]:
    """Dimensione (larghezza, altezza) del rettangolo raddrizzato, dai lati del quad ordinato."""
    (tl, tr, br, bl) = rect
    width = max(np.linalg.norm(br - bl), np.linalg.norm(tr - tl))
    height = max(np.linalg.norm(tr - br), np.linalg.norm(tl - bl))
    return max(int(round(width)), 1), max(int(round(height)), 1)


def four_point_transform(image: np.ndarray, quad: np.ndarray) -> np.ndarray:
    """Warp prospettico: dal quadrilatero inquadrato a una vista top-down rettangolare."""
    rect = order_points(quad)
    max_w, max_h = quad_target_size(rect)
    dst = np.array(
        [[0, 0], [max_w - 1, 0], [max_w - 1, max_h - 1], [0, max_h - 1]],
        dtype=np.float32,
    )
    matrix = cv2.getPerspectiveTransform(rect, dst)
    return cv2.warpPerspective(image, matrix, (max_w, max_h))
