"""Eventi di avanzamento della pipeline di scansione.

La pipeline emette uno `StepEvent` per ogni passaggio dell'elaborazione di uno
scatto (foto ricevuta, bordi, raddrizzamento, ...). Chi osserva (es. la UI)
riceve gli eventi tramite un semplice callable: la pipeline resta indipendente
da Qt e utilizzabile nei test headless.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Callable

import cv2
import numpy as np

# Identificatori degli step, nell'ordine in cui vengono emessi.
STEP_REQUEST = "request"      # richiesta di scatto inviata al telefono (emesso dal worker)
STEP_RECEIVED = "received"    # foto arrivata alla pipeline
STEP_EDGES = "edges"          # rilevamento del bordo del documento
STEP_WARP = "warp"            # correzione prospettica
STEP_SHARPNESS = "sharpness"  # controllo nitidezza
STEP_SPLIT = "split"          # divisione doppia pagina (solo modalita' libro)
STEP_ENHANCE = "enhance"      # miglioramento dell'immagine
STEP_DONE = "done"            # elaborazione conclusa


@dataclass
class StepEvent:
    step: str
    ok: bool = True
    # Miniatura BGR (lato massimo ~240 px), mai l'immagine full-res: attraversa
    # i thread e finisce nella UI, deve restare leggera.
    thumbnail: np.ndarray | None = None
    info: dict = field(default_factory=dict)


PipelineObserver = Callable[[StepEvent], None]


def make_thumbnail(image: np.ndarray, max_side: int = 240) -> np.ndarray:
    """Riduce un'immagine BGR a una miniatura con lato massimo `max_side`."""
    h, w = image.shape[:2]
    scale = max_side / max(h, w)
    if scale >= 1.0:
        return image.copy()
    return cv2.resize(image, (max(1, round(w * scale)), max(1, round(h * scale))), interpolation=cv2.INTER_AREA)
