"""Sessione di scansione: lista ordinata di pagine acquisite."""
from __future__ import annotations

from dataclasses import dataclass, field

import cv2
import numpy as np


@dataclass
class Page:
    image: np.ndarray  # BGR, gia' raddrizzata e migliorata
    text: str | None = None  # trascrizione OCR (Fase 7)


@dataclass
class ScanSession:
    pages: list[Page] = field(default_factory=list)

    def __len__(self) -> int:
        return len(self.pages)

    def add(self, image: np.ndarray, text: str | None = None) -> Page:
        page = Page(image=image, text=text)
        self.pages.append(page)
        return page

    def remove(self, index: int) -> None:
        del self.pages[index]

    def rotate(self, index: int, clockwise: bool = True) -> None:
        code = cv2.ROTATE_90_CLOCKWISE if clockwise else cv2.ROTATE_90_COUNTERCLOCKWISE
        self.pages[index].image = cv2.rotate(self.pages[index].image, code)

    def move(self, old_index: int, new_index: int) -> None:
        page = self.pages.pop(old_index)
        self.pages.insert(new_index, page)

    def clear(self) -> None:
        self.pages.clear()
