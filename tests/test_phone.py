import socket
import ssl
import urllib.request

from app.net.tls import ensure_self_signed_cert, lan_ip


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

        ctx = ssl.create_default_context()
        ctx.check_hostname = False
        ctx.verify_mode = ssl.CERT_NONE
        url = f"https://127.0.0.1:{src.port}/"
        with urllib.request.urlopen(url, context=ctx, timeout=5) as resp:
            html = resp.read().decode()
        assert resp.status == 200
        assert "Avvia fotocamera" in html
        assert "getUserMedia" in html
    finally:
        src.close()
    assert not src.is_open()
