"""Test della correzione manuale dei bordi: reprocess + QuadEditorDialog."""
import numpy as np

from app.config.settings import Settings
from app.pipeline.detector import DocumentDetector
from app.pipeline.scanner import ScanPipeline, reprocess
from app.session.document import ScanSession
from app.sources.synthetic import SyntheticSource


def _synthetic_still():
    src = SyntheticSource(settle_seconds=0.0)
    src.open()
    still = src.read()
    src.close()
    return still


def test_reprocess_with_detected_quad():
    still = _synthetic_still()
    detection = DocumentDetector(min_area_ratio=0.15).detect(still)
    assert detection.found

    images = reprocess(still, detection.quad, "auto")
    assert len(images) == 1
    # Ritagliata: piu' piccola dello scatto intero.
    assert images[0].shape[0] < still.shape[0] and images[0].shape[1] < still.shape[1]

    # Modalita' libro: due meta'.
    halves = reprocess(still, detection.quad, "auto", book_mode=True)
    assert len(halves) == 2

    # Senza quad: foto intera (solo migliorata).
    full = reprocess(still, None, "original")
    assert full[0].shape == still.shape


def test_reprocess_accepts_any_corner_order():
    still = _synthetic_still()
    quad = DocumentDetector(min_area_ratio=0.15).detect(still).quad.reshape(4, 2)
    shuffled = quad[[2, 0, 3, 1]]
    a = reprocess(still, quad, "original")[0]
    b = reprocess(still, shuffled, "original")[0]
    assert a.shape == b.shape


def test_capture_result_carries_source_and_quad():
    settings = Settings()
    settings.blur_threshold = 0.0
    still = _synthetic_still()
    result = ScanPipeline(settings).capture(still)
    assert result.source is still
    assert result.cropped and result.quad is not None


def test_session_rotation_is_tracked():
    session = ScanSession()
    page = session.add(np.zeros((40, 60, 3), np.uint8))
    session.rotate(0, clockwise=True)
    assert page.rotation == 1 and page.image.shape[:2] == (60, 40)
    session.rotate(0, clockwise=False)
    session.rotate(0, clockwise=False)
    assert page.rotation == 3  # -1 mod 4


def test_quad_editor_dialog():
    from PySide6.QtWidgets import QApplication

    from app.ui.quad_editor import QuadEditorDialog, default_quad

    QApplication.instance() or QApplication([])
    still = _synthetic_still()
    h, w = still.shape[:2]

    # Senza quad iniziale: parte dal quad di default (foto quasi intera).
    dlg = QuadEditorDialog(None, still, quad=None)
    assert np.allclose(dlg.canvas.quad(), default_quad(w, h))

    # Nudge da tastiera/API sull'angolo selezionato (TL), con clamp ai bordi.
    dlg.canvas.select_corner(0)
    before = dlg.canvas.quad()[0].copy()
    dlg.canvas.nudge(5, -3)
    after = dlg.canvas.quad()[0]
    assert np.allclose(after - before, [5, -3])
    dlg.canvas.nudge(-10_000, -10_000)
    assert tuple(dlg.canvas.quad()[0]) == (0.0, 0.0)

    # "Intero foglio" e ordinamento del risultato.
    dlg._full_frame()
    quad = dlg.result_quad()
    assert np.allclose(quad[0], [0, 0]) and np.allclose(quad[2], [w - 1, h - 1])

    # Quad passato in ordine qualsiasi -> normalizzato TL, TR, BR, BL.
    detected = DocumentDetector(min_area_ratio=0.15).detect(still).quad.reshape(4, 2)
    dlg2 = QuadEditorDialog(None, still, quad=detected[[3, 1, 0, 2]])
    q = dlg2.result_quad()
    assert q[0].sum() == min(p.sum() for p in q)  # TL ha somma x+y minima


def test_loupe_shows_zoomed_content():
    """Regressione: la lente d'ingrandimento deve mostrare l'immagine, non un
    cerchio vuoto (il brush pieno delle maniglie la copriva)."""
    from PySide6.QtWidgets import QApplication

    from app.ui.quad_editor import _LOUPE_SIZE, QuadCanvas

    QApplication.instance() or QApplication([])
    still = _synthetic_still()
    canvas = QuadCanvas(still, None)
    canvas.resize(800, 600)

    for corner in range(4):
        canvas._dragging = corner
        img = canvas.grab().toImage()
        anchor = canvas._to_widget(canvas._quad[corner])
        lx = anchor.x() + 24 if anchor.x() + 24 + _LOUPE_SIZE < canvas.width() else anchor.x() - 24 - _LOUPE_SIZE
        ly = anchor.y() - _LOUPE_SIZE - 24 if anchor.y() - _LOUPE_SIZE - 24 > 0 else anchor.y() + 24
        cx, cy = int(lx + _LOUPE_SIZE / 2), int(ly + _LOUPE_SIZE / 2)
        colors = [
            img.pixelColor(cx + dx, cy + dy)
            for dx in range(-40, 41, 8)
            for dy in range(-40, 41, 8)
        ]
        arr = np.array([(c.red(), c.green(), c.blue()) for c in colors])
        # Contenuto reale = pixel variabili; un cerchio in tinta unita ha varianza ~0.
        assert arr.var() > 50, f"lente vuota sull'angolo {corner}"


def test_quad_editor_redetect():
    from PySide6.QtWidgets import QApplication

    from app.ui.quad_editor import QuadEditorDialog

    QApplication.instance() or QApplication([])
    still = _synthetic_still()
    detector = DocumentDetector(min_area_ratio=0.15)

    def detect(img):
        d = detector.detect(img)
        return d.quad if d.found else None

    dlg = QuadEditorDialog(None, still, quad=None, detect=detect)
    dlg._redetect()
    expected = detector.detect(still).quad.reshape(4, 2)
    got = dlg.result_quad()
    assert np.allclose(np.sort(got, axis=0), np.sort(expected, axis=0), atol=1.0)
