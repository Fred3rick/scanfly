"""Test offscreen della timeline di elaborazione (ProcessingStepsWidget)."""
import numpy as np
from PySide6.QtWidgets import QApplication

from app.pipeline import events


def _widget():
    from app.ui.steps_widget import ProcessingStepsWidget

    QApplication.instance() or QApplication([])
    return ProcessingStepsWidget()


def _drain(widget):
    """Consuma tutta la coda senza aspettare il timer di pacing."""
    app = QApplication.instance()
    while widget._queue:
        widget._advance()
        app.processEvents()


def _thumb():
    return np.full((60, 80, 3), 200, np.uint8)


def test_full_sequence_success():
    w = _widget()
    # A riposo: request e split nascoste, il resto pending.
    assert w._cards[events.STEP_REQUEST].isHidden()
    assert w._cards[events.STEP_SPLIT].isHidden()
    assert w._cards[events.STEP_RECEIVED].state == "pending"

    w.enqueue(events.StepEvent(events.STEP_RECEIVED, thumbnail=_thumb()))
    w.enqueue(events.StepEvent(events.STEP_EDGES, ok=True, thumbnail=_thumb(), info={"found": True}))
    w.enqueue(events.StepEvent(events.STEP_WARP, ok=True, thumbnail=_thumb()))
    w.enqueue(events.StepEvent(events.STEP_SHARPNESS, ok=True, info={"sharpness": 142.0, "threshold": 60.0}))
    w.enqueue(events.StepEvent(events.STEP_ENHANCE, thumbnail=_thumb()))
    w.enqueue(events.StepEvent(events.STEP_DONE, info={"pages": 1, "sharp": True}))
    w.finish(True, "Pagina acquisita — totale 1")
    _drain(w)

    assert w._cards[events.STEP_RECEIVED].state == "ok"
    assert w._cards[events.STEP_EDGES].state == "ok"
    assert w._cards[events.STEP_WARP].state == "ok"
    assert w._cards[events.STEP_SHARPNESS].state == "ok"
    assert "142" in w._cards[events.STEP_SHARPNESS].detail
    assert w._cards[events.STEP_DONE].state == "ok"
    assert "Pagina acquisita" in w._cards[events.STEP_DONE].detail


def test_blurry_shot_discarded():
    w = _widget()
    w.enqueue(events.StepEvent(events.STEP_RECEIVED))
    w.enqueue(events.StepEvent(events.STEP_EDGES, ok=True))
    w.enqueue(events.StepEvent(events.STEP_WARP, ok=True))
    w.enqueue(events.StepEvent(events.STEP_SHARPNESS, ok=False, info={"sharpness": 12.0, "threshold": 60.0}))
    w.enqueue(events.StepEvent(events.STEP_ENHANCE))
    w.enqueue(events.StepEvent(events.STEP_DONE))
    w.finish(False, "Scatto mosso — scartato")
    _drain(w)

    assert w._cards[events.STEP_SHARPNESS].state == "failed"
    assert w._cards[events.STEP_DONE].state == "failed"
    assert "scartato" in w._cards[events.STEP_DONE].detail


def test_book_mode_shows_split_and_request():
    w = _widget()
    w.enqueue(events.StepEvent(events.STEP_REQUEST))
    _drain(w)
    assert w._cards[events.STEP_REQUEST].state == "active"

    w.enqueue(events.StepEvent(events.STEP_RECEIVED))
    w.enqueue(events.StepEvent(events.STEP_EDGES, ok=True))
    w.enqueue(events.StepEvent(events.STEP_WARP, ok=True))
    w.enqueue(events.StepEvent(events.STEP_SHARPNESS, ok=True, info={"sharpness": 90.0, "threshold": 60.0}))
    w.enqueue(events.StepEvent(events.STEP_SPLIT, thumbnail=_thumb(), info={"pages": 2}))
    _drain(w)

    assert w._cards[events.STEP_REQUEST].state == "ok"  # completata all'arrivo della foto
    split = w._cards[events.STEP_SPLIT]
    assert not split.isHidden()
    assert split.state == "ok" and "2 pagine" in split.detail


def test_new_sequence_resets_cards():
    w = _widget()
    w.enqueue(events.StepEvent(events.STEP_RECEIVED))
    w.enqueue(events.StepEvent(events.STEP_EDGES, ok=True))
    _drain(w)
    assert w._cards[events.STEP_EDGES].state == "ok"

    # Nuova foto spontanea: la timeline riparte da zero.
    w.enqueue(events.StepEvent(events.STEP_RECEIVED))
    _drain(w)
    assert w._cards[events.STEP_EDGES].state in ("pending", "active")
