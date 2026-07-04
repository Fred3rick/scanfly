"""Orchestrazione della pipeline di scansione.

Lega rilevamento, stabilita', raddrizzamento, controllo nitidezza ed
enhancement. E' usata sia dal thread dell'interfaccia sia dai test headless.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.config.settings import Settings
from app.pipeline.blur import is_sharp
from app.pipeline.book import split_two_pages
from app.pipeline.detector import DocumentDetection, DocumentDetector
from app.pipeline.enhance import enhance
from app.pipeline.geometry import four_point_transform
from app.pipeline.stability import StabilityState, StabilityTracker


@dataclass
class CaptureResult:
    images: list[np.ndarray]  # una pagina, o due in modalita' libro
    sharp: bool
    sharpness: float
    cropped: bool  # True se e' stato trovato e ritagliato un bordo


class ScanPipeline:
    def __init__(self, settings: Settings):
        self.settings = settings
        self.detector = DocumentDetector(min_area_ratio=settings.min_area_ratio)
        self.tracker = StabilityTracker(
            hold_seconds=settings.hold_seconds,
            move_thresh_ratio=settings.move_thresh_ratio,
        )

    def analyze(self, frame: np.ndarray, now: float) -> tuple[DocumentDetection, StabilityState]:
        """Analizza un frame di anteprima: rilevamento + stato di stabilita'."""
        detection = self.detector.detect(frame)
        state = self.tracker.update(detection, frame.shape, now)
        return detection, state

    def capture(self, still: np.ndarray, book_mode: bool = False) -> CaptureResult:
        """Elabora uno scatto full-res in una o due pagine finali.

        Ri-rileva il bordo sull'immagine di scatto (robusto anche se la
        risoluzione dello scatto differisce dall'anteprima); se non trova un
        bordo valido usa il frame intero. In modalita' libro divide la doppia
        pagina e migliora ogni meta' separatamente.
        """
        detection = self.detector.detect(still)
        if detection.found and detection.quad is not None:
            warped = four_point_transform(still, detection.quad)
            cropped = True
        else:
            warped = still
            cropped = False

        sharp, score = is_sharp(warped, self.settings.blur_threshold)
        parts = split_two_pages(warped) if book_mode else [warped]
        images = [enhance(p, self.settings.enhance_mode) for p in parts]
        return CaptureResult(images=images, sharp=sharp, sharpness=score, cropped=cropped)

    def reset(self) -> None:
        self.tracker.reset()
