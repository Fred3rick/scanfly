"""Orchestrazione della pipeline di scansione.

Lega rilevamento, stabilita', raddrizzamento, controllo nitidezza ed
enhancement. E' usata sia dal thread dell'interfaccia sia dai test headless.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

import cv2

from app.config.settings import Settings
from app.pipeline.blur import is_sharp
from app.pipeline.book import split_two_pages
from app.pipeline.detector import DocumentDetection, DocumentDetector
from app.pipeline.enhance import enhance
from app.pipeline.events import (
    STEP_DONE,
    STEP_EDGES,
    STEP_ENHANCE,
    STEP_RECEIVED,
    STEP_SHARPNESS,
    STEP_SPLIT,
    STEP_WARP,
    PipelineObserver,
    StepEvent,
    make_thumbnail,
)
from app.pipeline.geometry import four_point_transform
from app.pipeline.stability import StabilityState, StabilityTracker


def _emit(on_step: PipelineObserver | None, event: StepEvent) -> None:
    """Notifica l'osservatore; un errore nel callback non deve fermare la pipeline."""
    if on_step is None:
        return
    try:
        on_step(event)
    except Exception:  # noqa: BLE001
        pass


@dataclass
class CaptureResult:
    images: list[np.ndarray]  # una pagina, o due in modalita' libro
    sharp: bool
    sharpness: float
    cropped: bool  # True se e' stato trovato e ritagliato un bordo
    # Per la correzione manuale dei bordi a posteriori:
    source: np.ndarray | None = None  # scatto originale full-res
    quad: np.ndarray | None = None    # quadrilatero usato (None = foto intera)


def reprocess(
    source: np.ndarray,
    quad: np.ndarray | None,
    enhance_mode: str,
    book_mode: bool = False,
) -> list[np.ndarray]:
    """Rielabora uno scatto con un quadrilatero scelto (es. corretto a mano).

    `quad` in qualsiasi ordine (four_point_transform li ordina); None = foto
    intera senza raddrizzamento. Indipendente da pipeline/worker attivi.
    """
    warped = four_point_transform(source, quad) if quad is not None else source
    parts = split_two_pages(warped) if book_mode else [warped]
    return [enhance(p, enhance_mode) for p in parts]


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

    def capture(
        self,
        still: np.ndarray,
        book_mode: bool = False,
        on_step: PipelineObserver | None = None,
    ) -> CaptureResult:
        """Elabora uno scatto full-res in una o due pagine finali.

        Ri-rileva il bordo sull'immagine di scatto (robusto anche se la
        risoluzione dello scatto differisce dall'anteprima); se non trova un
        bordo valido usa il frame intero. In modalita' libro divide la doppia
        pagina e migliora ogni meta' separatamente.

        `on_step` riceve uno `StepEvent` per ogni passaggio (con miniature
        intermedie), cosi' la UI puo' mostrare l'avanzamento in tempo reale.
        """
        _emit(on_step, StepEvent(STEP_RECEIVED, thumbnail=make_thumbnail(still)))

        detection = self.detector.detect(still)
        edges_thumb = make_thumbnail(still)
        if detection.found and detection.quad is not None:
            # Disegna il quadrilatero trovato sulla miniatura (scala anteprima).
            scale = edges_thumb.shape[1] / still.shape[1]
            quad = (detection.quad.reshape(-1, 2) * scale).astype(int)
            cv2.polylines(edges_thumb, [quad], isClosed=True, color=(90, 220, 40), thickness=2)
        _emit(on_step, StepEvent(STEP_EDGES, ok=detection.found, thumbnail=edges_thumb,
                                 info={"found": detection.found}))

        if detection.found and detection.quad is not None:
            warped = four_point_transform(still, detection.quad)
            cropped = True
        else:
            warped = still
            cropped = False
        _emit(on_step, StepEvent(STEP_WARP, ok=cropped, thumbnail=make_thumbnail(warped)))

        sharp, score = is_sharp(warped, self.settings.blur_threshold)
        _emit(on_step, StepEvent(STEP_SHARPNESS, ok=sharp,
                                 info={"sharpness": score, "threshold": self.settings.blur_threshold}))

        if book_mode:
            parts = split_two_pages(warped)
            _emit(on_step, StepEvent(STEP_SPLIT, thumbnail=make_thumbnail(parts[0]),
                                     info={"pages": len(parts)}))
        else:
            parts = [warped]

        images = [enhance(p, self.settings.enhance_mode) for p in parts]
        _emit(on_step, StepEvent(STEP_ENHANCE, thumbnail=make_thumbnail(images[0]),
                                 info={"mode": self.settings.enhance_mode}))

        _emit(on_step, StepEvent(STEP_DONE, info={"pages": len(images), "sharp": sharp}))
        return CaptureResult(
            images=images,
            sharp=sharp,
            sharpness=score,
            cropped=cropped,
            source=still,
            quad=detection.quad if cropped else None,
        )

    def reset(self) -> None:
        self.tracker.reset()
