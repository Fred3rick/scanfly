"""Sessione di scansione: lista ordinata di pagine acquisite."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class Page:
    image: np.ndarray  # BGR, gia' raddrizzata e migliorata
    text: str | None = None  # trascrizione (non usata: campo per l'export PDF)
    # Dati per la correzione manuale dei bordi (a posteriori):
    source: np.ndarray | None = None  # scatto originale full-res; condiviso per
    #                                   riferimento tra le due meta' in modalita' libro
    quad: np.ndarray | None = None    # quadrilatero usato, in coordinate dello scatto;
    #                                   None = foto intera (bordo non trovato)
    book_half: int = -1               # -1 pagina singola; 0/1 meta' sinistra/destra
    rotation: int = 0                 # quarti di giro applicati dopo l'acquisizione


@dataclass
class ScanSession:
    pages: list[Page] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.pages)

    def add(
        self,
        image: np.ndarray,
        text: str | None = None,
        source: np.ndarray | None = None,
        quad: np.ndarray | None = None,
        book_half: int = -1,
    ) -> Page:
        page = Page(image=image, text=text, source=source, quad=quad, book_half=book_half)
        self.pages.append(page)
        return page

    def remove(self, index: int) -> None:
        del self.pages[index]

    def rotate(self, index: int, clockwise: bool = True) -> None:
        code = cv2.ROTATE_90_CLOCKWISE if clockwise else cv2.ROTATE_90_COUNTERCLOCKWISE
        page = self.pages[index]
        page.image = cv2.rotate(page.image, code)
        # Memorizza la rotazione: la rielaborazione dei bordi la ri-applica.
        page.rotation = (page.rotation + (1 if clockwise else -1)) % 4

    def move(self, old_index: int, new_index: int) -> None:
        page = self.pages.pop(old_index)
        self.pages.insert(new_index, page)

    def clear(self) -> None:
        self.pages.clear()
