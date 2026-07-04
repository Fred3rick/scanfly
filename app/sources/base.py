"""Interfaccia comune delle sorgenti fotocamera.

Ogni sorgente (webcam, telefono via WebRTC, reflex via gphoto2, sintetica di
test) espone lo stesso contratto, cosi' la pipeline non sa da dove arrivano i
frame.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

import numpy as np


class CameraSource(ABC):
    name: str = "sorgente"

    @abstractmethod
    def open(self) -> None:
        """Apre la sorgente. Solleva RuntimeError se non disponibile."""

    @abstractmethod
    def read(self) -> np.ndarray | None:
        """Ritorna l'ultimo frame BGR per l'anteprima, o None se non pronto."""

    def capture_still(self) -> np.ndarray | None:
        """Scatto ad alta risoluzione per la scansione vera.

        Di default coincide con l'anteprima; le sorgenti che possono fare uno
        scatto full-res (telefono, reflex) sovrascrivono questo metodo.
        """
        return self.read()

    @abstractmethod
    def close(self) -> None:
        """Rilascia la sorgente."""

    @abstractmethod
    def is_open(self) -> bool:
        ...
