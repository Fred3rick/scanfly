"""Orchestrazione della pipeline di scansione.

Lega rilevamento, stabilita', raddrizzamento, controllo nitidezza ed
enhancement. E' usata sia dal thread dell'interfaccia sia dai test headless.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from app.config.settings import Settings
from app.pipeline.blur import is_sharp
from app.pipeline.detector import DocumentDetection, DocumentDetector
from app.pipeline.enhance import enhance
from app.pipeline.geometry import four_point_transform
from app.pipeline.stability import StabilityState, StabilityTracker


@dataclass
class CaptureResult:
    image: np.ndarray  # pagina finale (raddrizzata + migliorata)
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

    def capture(self, still: np.ndarray) -> CaptureResult:
        """Elabora uno scatto full-res in una pagina finale.

        Ri-rileva il bordo sull'immagine di scatto (robusto anche se la
        risoluzione dello scatto differisce dall'anteprima); se non trova un
        bordo valido usa il frame intero.
        """
        detection = self.detector.detect(still)
        if detection.found and detection.quad is not None:
            warped = four_point_transform(still, detection.quad)
            cropped = True
        else:
            warped = still
            cropped = False

        sharp, score = is_sharp(warped, self.settings.blur_threshold)
        final = enhance(warped, self.settings.enhance_mode)
        return CaptureResult(image=final, sharp=sharp, sharpness=score, cropped=cropped)

    def reset(self) -> None:
        self.tracker.reset()
