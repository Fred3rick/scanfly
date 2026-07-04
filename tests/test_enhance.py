import numpy as np

from app.pipeline.enhance import MODES, enhance


def _sample():
    img = np.full((200, 300, 3), 200, np.uint8)
    img[50:150, 60:240] = 30  # una macchia scura (finto testo)
    return img


def test_all_modes_return_bgr_same_size():
    img = _sample()
    for mode in MODES:
        out = enhance(img, mode)
        assert out.shape == img.shape
        assert out.dtype == np.uint8
