import numpy as np

from app.pipeline.geometry import four_point_transform, order_points, quad_target_size


def test_order_points_orders_corners():
    # Punti in ordine sparso -> devono uscire come TL, TR, BR, BL.
    pts = np.array([[100, 100], [10, 90], [90, 10], [5, 5]], dtype=np.float32)
    rect = order_points(pts)
    tl, tr, br, bl = rect
    assert tl.tolist() == [5, 5]
    assert br.tolist() == [100, 100]
    assert tr[0] > tl[0] and tr[1] <= bl[1]


def test_target_size():
    rect = np.array([[0, 0], [200, 0], [200, 100], [0, 100]], dtype=np.float32)
    w, h = quad_target_size(rect)
    assert w == 200 and h == 100


def test_four_point_transform_extracts_rectangle():
    # Immagine 400x400 con un rettangolo bianco inclinato; il warp deve
    # produrre un'immagine di dimensioni coerenti col quad.
    img = np.zeros((400, 400, 3), dtype=np.uint8)
    quad = np.array([[50, 60], [330, 40], [360, 300], [40, 320]], dtype=np.float32)
    warped = four_point_transform(img, quad)
    h, w = warped.shape[:2]
    assert 250 <= w <= 360
    assert 240 <= h <= 300
