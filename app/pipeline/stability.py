"""Trigger dell'auto-scatto: scatta quando la pagina e' presente e ferma.

Macchina a stati semplice basata sul movimento degli angoli tra frame:
- IDLE       nessun documento inquadrato
- MOVING     documento presente ma in movimento
- HOLDING    documento fermo, conto alla rovescia in corso (progress 0..1)
- READY      raggiunta la stabilita' -> scatto (una sola volta)
- COOLDOWN   dopo lo scatto: si aspetta che la pagina esca o si muova molto
             prima di poter riscattare (evita scatti ripetuti sulla stessa pagina)
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np


@dataclass
class StabilityState:
    state: str  # 'idle' | 'moving' | 'holding' | 'ready' | 'cooldown'
    progress: float  # 0..1, riempimento del conto alla rovescia
    should_capture: bool  # True per un solo frame quando scatta


class StabilityTracker:
    def __init__(
        self,
        hold_seconds: float = 1.2,
        move_thresh_ratio: float = 0.02,
        cooldown_move_ratio: float = 0.15,
    ):
        self.hold_seconds = hold_seconds
        self.move_thresh_ratio = move_thresh_ratio  # movimento max per considerarsi "fermo"
        self.cooldown_move_ratio = cooldown_move_ratio  # spostamento per uscire dal cooldown
        self._last_quad: np.ndarray | None = None
        self._hold_start: float | None = None
        self._captured_quad: np.ndarray | None = None  # quad dello scatto in cooldown

    def reset(self) -> None:
        self._last_quad = None
        self._hold_start = None
        self._captured_quad = None

    @staticmethod
    def _max_corner_move(a: np.ndarray, b: np.ndarray, diag: float) -> float:
        """Massimo spostamento di un angolo tra due quad, normalizzato sulla diagonale."""
        return float(np.max(np.linalg.norm(a - b, axis=1)) / diag)

    def update(self, detection, frame_shape, now: float) -> StabilityState:
        h, w = frame_shape[:2]
        diag = float(np.hypot(w, h)) or 1.0

        if detection is None or not detection.found:
            # Pagina uscita dall'inquadratura: azzera tutto (anche il cooldown).
            self.reset()
            return StabilityState("idle", 0.0, False)

        quad = detection.quad

        # In cooldown finche' non ci si allontana abbastanza dallo scatto precedente.
        if self._captured_quad is not None:
            if self._max_corner_move(quad, self._captured_quad, diag) > self.cooldown_move_ratio:
                self._captured_quad = None  # nuova pagina: si riparte
                self._hold_start = None
            else:
                self._last_quad = quad
                return StabilityState("cooldown", 1.0, False)

        moved = (
            self._max_corner_move(quad, self._last_quad, diag)
            if self._last_quad is not None
            else 1.0
        )
        self._last_quad = quad

        if moved > self.move_thresh_ratio:
            self._hold_start = None
            return StabilityState("moving", 0.0, False)

        # Fermo: avanza il conto alla rovescia.
        if self._hold_start is None:
            self._hold_start = now
        elapsed = now - self._hold_start
        progress = min(elapsed / self.hold_seconds, 1.0)

        if elapsed >= self.hold_seconds:
            self._captured_quad = quad  # entra in cooldown
            self._hold_start = None
            return StabilityState("ready", 1.0, True)

        return StabilityState("holding", progress, False)
