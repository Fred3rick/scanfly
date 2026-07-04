import cv2
import numpy as np

from app.pipeline.book import find_gutter_x, split_two_pages


def _open_book(w=600, h=400, gutter=300):
    img = np.full((h, w, 3), 245, np.uint8)  # due pagine chiare
    cv2.rectangle(img, (gutter - 8, 0), (gutter + 8, h), (25, 25, 25), -1)  # dorso scuro
    return img


def test_gutter_detected_near_center():
    x = find_gutter_x(_open_book(gutter=305))
    assert 285 <= x <= 325


def test_split_returns_two_pages():
    parts = split_two_pages(_open_book())
    assert len(parts) == 2
    left, right = parts
    assert left.shape[0] == right.shape[0]  # stessa altezza
    assert left.shape[1] > 50 and right.shape[1] > 50


def test_narrow_image_not_split():
    narrow = np.full((100, 120, 3), 200, np.uint8)
    assert len(split_two_pages(narrow)) == 1
