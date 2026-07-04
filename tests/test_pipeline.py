import time

from app.config.settings import Settings
from app.export import images as export_images
from app.export import pdf as export_pdf
from app.pipeline.scanner import ScanPipeline
from app.session.document import ScanSession
from app.sources.synthetic import SyntheticSource


def test_synthetic_autocapture_and_export(tmp_path):
    settings = Settings()
    settings.hold_seconds = 0.4
    settings.blur_threshold = 0.0  # in test non scartiamo per nitidezza
    settings.enhance_mode = "auto"

    src = SyntheticSource(settle_seconds=0.3)
    src.open()
    pipe = ScanPipeline(settings)

    captured = None
    t0 = time.monotonic()
    while time.monotonic() - t0 < 8.0:
        frame = src.read()
        assert frame is not None
        _det, state = pipe.analyze(frame, time.monotonic())
        if state.should_capture:
            captured = pipe.capture(src.capture_still())
            break
        time.sleep(0.03)
    src.close()

    assert captured is not None, "l'auto-scatto non e' avvenuto entro il timeout"
    assert captured.cropped, "il bordo del documento non e' stato ritagliato"
    assert len(captured.images) == 1

    # Export end-to-end
    session = ScanSession()
    session.add(captured.images[0])
    session.add(captured.images[0])

    pdf_path = tmp_path / "scansione.pdf"
    export_pdf.save_pdf(session.pages, pdf_path, dpi=150)
    assert pdf_path.exists() and pdf_path.stat().st_size > 0

    written = export_images.save_pages(session.pages, tmp_path / "imgs", ext="png")
    assert len(written) == 2 and all(p.exists() for p in written)


def test_mainwindow_smoke():
    from PySide6.QtWidgets import QApplication

    from app.ui.main_window import MainWindow

    app = QApplication.instance() or QApplication([])
    window = MainWindow(source_factory=lambda: SyntheticSource(settle_seconds=0.2))
    window.show()
    # All'avvio si vede il pannello di collegamento (QR).
    assert window.stack.currentWidget() is window.connect_panel

    # Aspetta che il worker parta e arrivi il primo frame -> anteprima live.
    t0 = time.monotonic()
    while time.monotonic() - t0 < 5.0 and window.stack.currentWidget() is not window.preview:
        app.processEvents()
        time.sleep(0.02)
    assert window.stack.currentWidget() is window.preview

    window.close()
    app.processEvents()
