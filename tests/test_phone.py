import socket
import ssl
import time
import urllib.request

import cv2
import numpy as np

from app.net.tls import ensure_self_signed_cert, lan_ip


def _ssl_ctx():
    ctx = ssl.create_default_context()
    ctx.check_hostname = False
    ctx.verify_mode = ssl.CERT_NONE
    return ctx


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()
    return port


def test_cert_and_lan_ip(tmp_path):
    cert, key = ensure_self_signed_cert(tmp_path)
    assert cert.exists() and key.exists()
    assert cert.read_text().startswith("-----BEGIN CERTIFICATE-----")
    ip = lan_ip()
    assert ip.count(".") == 3


def test_phone_server_serves_page(tmp_path):
    from app.sources.phone_webrtc import PhoneSource

    src = PhoneSource(port=_free_port(), cert_dir=tmp_path)
    src.open()
    try:
        assert src.url and src.url.startswith("https://")
        assert src.read() is None  # nessun telefono ancora collegato

        url = f"https://127.0.0.1:{src.port}/"
        with urllib.request.urlopen(url, context=_ssl_ctx(), timeout=5) as resp:
            html = resp.read().decode()
        assert resp.status == 200
        assert "Avvia fotocamera" in html
        assert "getUserMedia" in html
        assert "ImageCapture" in html  # scatto full-res lato telefono
    finally:
        src.close()
    assert not src.is_open()


def test_photo_upload_becomes_pending_still(tmp_path):
    from app.sources.phone_webrtc import PhoneSource

    src = PhoneSource(port=_free_port(), cert_dir=tmp_path)
    src.open()
    try:
        img = np.full((120, 200, 3), 128, np.uint8)
        _ok, buf = cv2.imencode(".jpg", img)
        req = urllib.request.Request(
            f"https://127.0.0.1:{src.port}/photo",
            data=buf.tobytes(),
            headers={"Content-Type": "application/octet-stream"},
            method="POST",
        )
        with urllib.request.urlopen(req, context=_ssl_ctx(), timeout=5) as resp:
            assert resp.status == 200

        pending = None
        for _ in range(40):
            pending = src.pop_pending_still()
            if pending is not None:
                break
            time.sleep(0.05)
        assert pending is not None, "la foto caricata non e' finita in coda"
        assert pending.shape == (120, 200, 3)
        assert src.pop_pending_still() is None  # consumata una sola volta
    finally:
        src.close()
