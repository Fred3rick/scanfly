"""Entry point dell'app. Avvio: python -m app.main

Con la variabile d'ambiente SCANFLY_SELFTEST=1 esegue un auto-test headless
(verifica che tutte le dipendenze siano presenti ed elabora una pagina finta):
utile per collaudare il bundle portable senza fotocamera ne' interfaccia.
"""
from __future__ import annotations

import os
import sys


def _selftest() -> int:
    import time

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])

    # Le dipendenze pesanti devono essere nel bundle.
    import cv2  # noqa: F401
    import fitz  # noqa: F401
    import numpy  # noqa: F401
    import PIL  # noqa: F401
    import segno  # noqa: F401

    import aiortc  # noqa: F401
    import av  # noqa: F401

    from app.config.settings import Settings
    from app.pipeline import events
    from app.pipeline.scanner import ScanPipeline
    from app.sources.phone_webrtc import PhoneSource  # noqa: F401 - verifica import
    from app.sources.synthetic import SyntheticSource

    settings = Settings()
    settings.hold_seconds = 0.4
    settings.blur_threshold = 0.0
    src = SyntheticSource(settle_seconds=0.3)
    src.open()
    pipe = ScanPipeline(settings)
    result = None
    steps: list = []
    t0 = time.monotonic()
    while time.monotonic() - t0 < 8:
        frame = src.read()
        _det, state = pipe.analyze(frame, time.monotonic())
        if state.should_capture:
            result = pipe.capture(src.capture_still(), on_step=steps.append)
            break
        time.sleep(0.03)
    src.close()

    ok = result is not None and len(result.images) == 1
    # Gli eventi di avanzamento devono arrivare nell'ordine atteso anche nel bundle.
    ok = ok and [e.step for e in steps] == [
        events.STEP_RECEIVED,
        events.STEP_EDGES,
        events.STEP_WARP,
        events.STEP_SHARPNESS,
        events.STEP_ENHANCE,
        events.STEP_DONE,
    ]
    print("SELFTEST_OK" if ok else "SELFTEST_FAIL")
    return 0 if ok else 1


def main() -> int:
    if os.environ.get("SCANFLY_SELFTEST"):
        return _selftest()

    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow

    app = QApplication(sys.argv)
    app.setApplicationName("Scanfly")
    app.setApplicationDisplayName("Scanfly")
    window = MainWindow()
    window.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
