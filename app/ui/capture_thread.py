"""Thread di acquisizione: legge i frame, esegue la pipeline, emette segnali.

Tiene l'elaborazione pesante fuori dal thread dell'interfaccia, cosi' la GUI
resta reattiva.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QMutex, QThread, Signal

from app.pipeline.events import STEP_REQUEST, StepEvent
from app.pipeline.scanner import ScanPipeline
from app.sources.base import CameraSource


class CaptureWorker(QThread):
    frame_ready = Signal(object, object)               # (frame_bgr, overlay: dict)
    pages_captured = Signal(object, bool)              # (CaptureResult, is_auto)
    processing_step = Signal(object)                   # StepEvent di avanzamento elaborazione
    opened = Signal(object)                            # sorgente aperta con successo
    error = Signal(str)

    def __init__(self, source: CameraSource, pipeline: ScanPipeline):
        super().__init__()
        self.source = source
        self.pipeline = pipeline
        self._stop = False
        self._auto = pipeline.settings.auto_capture
        self._book = pipeline.settings.book_mode
        self._manual_request = False
        self._mutex = QMutex()

    def set_auto(self, on: bool) -> None:
        self._auto = on

    def set_book(self, on: bool) -> None:
        self._book = on

    def request_manual(self) -> None:
        self._mutex.lock()
        self._manual_request = True
        self._mutex.unlock()

    def _take_manual(self) -> bool:
        self._mutex.lock()
        v = self._manual_request
        self._manual_request = False
        self._mutex.unlock()
        return v

    def run(self) -> None:
        try:
            self.source.open()
        except Exception as exc:  # noqa: BLE001 - riportiamo il messaggio all'utente
            self.error.emit(str(exc))
            return
        self.opened.emit(self.source)

        while not self._stop:
            # Scatto spontaneo dalla sorgente (es. pulsante "Scatta" sul telefono).
            pending = self.source.pop_pending_still()
            if pending is not None:
                result = self.pipeline.capture(
                    pending, book_mode=self._book, on_step=self.processing_step.emit
                )
                self.pages_captured.emit(result, False)

            frame = self.source.read()
            if frame is None:
                self.msleep(15)
                continue

            now = time.monotonic()
            detection, state = self.pipeline.analyze(frame, now)
            overlay = {
                "quad": detection.quad if detection.found else None,
                "state": state.state,
                "progress": state.progress,
                "frame_w": frame.shape[1],
                "frame_h": frame.shape[0],
            }
            self.frame_ready.emit(frame, overlay)

            manual = self._take_manual()
            if manual or (self._auto and state.should_capture):
                # Con la sorgente telefono lo scatto ha latenza: avvisa subito la UI.
                self.processing_step.emit(StepEvent(STEP_REQUEST))
                still = self.source.capture_still()
                if still is not None:
                    result = self.pipeline.capture(
                        still, book_mode=self._book, on_step=self.processing_step.emit
                    )
                    # is_auto=False per lo scatto manuale: non va scartato per nitidezza.
                    self.pages_captured.emit(result, not manual)
            self.msleep(8)

        self.source.close()

    def stop(self) -> None:
        self._stop = True
        self.wait(3000)
