import cv2
import numpy as np

from app.pipeline.detector import DocumentDetector


def _scene_with_page():
    img = np.full((600, 800, 3), 70, np.uint8)  # sfondo scuro
    cv2.rectangle(img, (200, 120), (620, 500), (245, 245, 245), -1)  # foglio chiaro
    return img


def test_detects_page():
    det = DocumentDetector(min_area_ratio=0.1)
    result = det.detect(_scene_with_page())
    assert result.found
    assert result.quad is not None and result.quad.shape == (4, 2)
    assert result.area_ratio > 0.1
    # Gli angoli devono cadere vicino al rettangolo disegnato (tolleranza).
    xs = result.quad[:, 0]
    ys = result.quad[:, 1]
    assert xs.min() < 240 and xs.max() > 580
    assert ys.min() < 160 and ys.max() > 460


def test_no_page_on_blank():
    det = DocumentDetector(min_area_ratio=0.2)
    blank = np.full((480, 640, 3), 130, np.uint8)
    assert not det.detect(blank).found
