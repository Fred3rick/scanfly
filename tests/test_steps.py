"""Test degli eventi di avanzamento (StepEvent) emessi da ScanPipeline.capture."""
from app.config.settings import Settings
from app.pipeline import events
from app.pipeline.scanner import ScanPipeline
from app.sources.synthetic import SyntheticSource


def _synthetic_still():
    src = SyntheticSource(settle_seconds=0.0)
    src.open()
    still = src.read()
    src.close()
    assert still is not None
    return still


def _capture_events(book_mode: bool):
    settings = Settings()
    settings.blur_threshold = 0.0
    pipe = ScanPipeline(settings)
    collected: list[events.StepEvent] = []
    result = pipe.capture(_synthetic_still(), book_mode=book_mode, on_step=collected.append)
    return result, collected


def test_step_sequence_single_page():
    result, collected = _capture_events(book_mode=False)
    assert [e.step for e in collected] == [
        events.STEP_RECEIVED,
        events.STEP_EDGES,
        events.STEP_WARP,
        events.STEP_SHARPNESS,
        events.STEP_ENHANCE,
        events.STEP_DONE,
    ]
    assert all(e.ok for e in collected)  # pagina sintetica: tutto deve riuscire
    assert result.cropped

    # Le miniature devono essere leggere (attraversano i thread verso la UI).
    for e in collected:
        if e.thumbnail is not None:
            assert max(e.thumbnail.shape[:2]) <= 240

    sharp_event = next(e for e in collected if e.step == events.STEP_SHARPNESS)
    assert "sharpness" in sharp_event.info and "threshold" in sharp_event.info

    done_event = collected[-1]
    assert done_event.info == {"pages": 1, "sharp": result.sharp}


def test_step_sequence_book_mode():
    result, collected = _capture_events(book_mode=True)
    steps = [e.step for e in collected]
    assert events.STEP_SPLIT in steps
    assert steps.index(events.STEP_SPLIT) < steps.index(events.STEP_ENHANCE)

    split_event = next(e for e in collected if e.step == events.STEP_SPLIT)
    assert split_event.info["pages"] == len(result.images) == 2


def test_observer_errors_do_not_break_capture():
    def broken(_event):
        raise RuntimeError("callback rotto")

    settings = Settings()
    settings.blur_threshold = 0.0
    pipe = ScanPipeline(settings)
    result = pipe.capture(_synthetic_still(), on_step=broken)
    assert len(result.images) == 1
