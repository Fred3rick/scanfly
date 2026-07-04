"""Sorgente telefono via browser (WebRTC), senza installare app sul telefono.

L'app apre un piccolo server HTTPS sulla LAN. Sul telefono si apre l'indirizzo
(anche via QR code), si concede la fotocamera e il video arriva al Mac in WebRTC.
Il server gira in un thread dedicato con il suo event loop asyncio, mentre Qt
resta sul thread principale. `read()` espone l'ultimo frame ricevuto.
"""
from __future__ import annotations

import asyncio
import ssl
import threading
from pathlib import Path

import numpy as np
from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription

from app.net.tls import ensure_self_signed_cert, lan_ip
from app.sources.base import CameraSource

_PAGE = """<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<title>Scansionatore — Telefono</title>
<style>
  :root { color-scheme: dark; }
  body { margin:0; background:#111; color:#eee; font-family:-apple-system,system-ui,sans-serif;
         display:flex; flex-direction:column; height:100vh; }
  video { flex:1; width:100%; object-fit:contain; background:#000; }
  .bar { padding:14px; display:flex; gap:12px; align-items:center; justify-content:center; }
  button { font-size:18px; padding:12px 22px; border:0; border-radius:10px;
           background:#2d8cff; color:#fff; }
  #status { text-align:center; padding:8px; font-size:14px; color:#9ad; }
</style>
</head>
<body>
  <video id="v" autoplay playsinline muted></video>
  <div id="status">Premi «Avvia fotocamera» e inquadra il documento.</div>
  <div class="bar"><button id="start">Avvia fotocamera</button></div>
<script>
const status = (t) => document.getElementById('status').textContent = t;
document.getElementById('start').onclick = async () => {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({
      audio:false,
      video:{ facingMode:{ideal:'environment'}, width:{ideal:2560}, height:{ideal:1440} }
    });
    document.getElementById('v').srcObject = stream;
    const pc = new RTCPeerConnection();
    stream.getTracks().forEach(t => pc.addTrack(t, stream));
    pc.oniceconnectionstatechange = () => status('Connessione: ' + pc.iceConnectionState);
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    const resp = await fetch('/offer', {
      method:'POST', headers:{'Content-Type':'application/json'},
      body: JSON.stringify({sdp: pc.localDescription.sdp, type: pc.localDescription.type})
    });
    const answer = await resp.json();
    await pc.setRemoteDescription(answer);
    status('Collegato! Tieni il telefono fermo sul documento.');
  } catch (e) { status('Errore: ' + e.message); }
};
</script>
</body>
</html>"""


class PhoneSource(CameraSource):
    def __init__(self, host: str = "0.0.0.0", port: int = 8443, cert_dir: str | Path | None = None):
        self.name = "Telefono (browser)"
        self.host = host
        self.port = port
        self.cert_dir = Path(cert_dir) if cert_dir else Path.home() / ".config" / "scansionatore" / "certs"
        self.url: str | None = None

        self._latest: np.ndarray | None = None
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._runner: web.AppRunner | None = None
        self._pcs: set[RTCPeerConnection] = set()
        self._ready = threading.Event()
        self._error: str | None = None

    # ------------------------------------------------------------- lifecycle
    def open(self) -> None:
        cert, key = ensure_self_signed_cert(self.cert_dir)
        self._thread = threading.Thread(target=self._run, args=(cert, key), daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=15):
            raise RuntimeError("Avvio del server telefono non riuscito (timeout).")
        if self._error:
            raise RuntimeError(self._error)

    def _run(self, cert: Path, key: Path) -> None:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        self._loop = loop
        try:
            loop.run_until_complete(self._start(cert, key))
            self.url = f"https://{lan_ip()}:{self.port}/"
        except Exception as exc:  # noqa: BLE001
            self._error = str(exc)
            self._ready.set()
            return
        self._ready.set()
        loop.run_forever()
        loop.run_until_complete(self._cleanup())
        loop.close()

    async def _start(self, cert: Path, key: Path) -> None:
        app = web.Application()
        app.router.add_get("/", self._index)
        app.router.add_post("/offer", self._offer)
        ssl_ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER)
        ssl_ctx.load_cert_chain(str(cert), str(key))
        self._runner = web.AppRunner(app)
        await self._runner.setup()
        await web.TCPSite(self._runner, self.host, self.port, ssl_context=ssl_ctx).start()

    async def _index(self, _request: web.Request) -> web.Response:
        return web.Response(text=_PAGE, content_type="text/html")

    async def _offer(self, request: web.Request) -> web.Response:
        params = await request.json()
        offer = RTCSessionDescription(sdp=params["sdp"], type=params["type"])
        pc = RTCPeerConnection()
        self._pcs.add(pc)

        @pc.on("connectionstatechange")
        async def _on_state() -> None:
            if pc.connectionState in ("failed", "closed"):
                self._pcs.discard(pc)
                await pc.close()

        @pc.on("track")
        def _on_track(track) -> None:
            if track.kind == "video":
                asyncio.ensure_future(self._consume(track))

        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)
        return web.json_response({"sdp": pc.localDescription.sdp, "type": pc.localDescription.type})

    async def _consume(self, track) -> None:
        while True:
            try:
                frame = await track.recv()
            except Exception:  # noqa: BLE001 - traccia terminata
                break
            img = frame.to_ndarray(format="bgr24")
            with self._lock:
                self._latest = img

    async def _cleanup(self) -> None:
        for pc in list(self._pcs):
            await pc.close()
        self._pcs.clear()
        if self._runner is not None:
            await self._runner.cleanup()

    # --------------------------------------------------------------- reading
    def read(self) -> np.ndarray | None:
        with self._lock:
            return None if self._latest is None else self._latest.copy()

    def close(self) -> None:
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._loop = None

    def is_open(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
