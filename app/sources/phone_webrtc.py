"""Sorgente telefono via browser (WebRTC), senza installare app sul telefono.

Due canali di dati:
- **video WebRTC** -> anteprima live sul Mac (bassa latenza, per mirare).
- **foto ad alta risoluzione** -> per la scansione vera. Quando il Mac vuole
  scattare, invia il comando "capture" sul data channel; il telefono cattura una
  foto full-res (ImageCapture, o fotogramma canvas su iOS) e la POSTa su /photo.
  Il Mac la decodifica e la passa alla pipeline. C'e' anche un pulsante manuale
  sul telefono che invia una foto spontanea (elaborata come scatto manuale).

Il server gira in un thread dedicato con il suo event loop asyncio, mentre Qt
resta sul thread principale.
"""
from __future__ import annotations

import asyncio
import ssl
import threading
from pathlib import Path

import cv2
import numpy as np
from aiohttp import web
from aiortc import RTCPeerConnection, RTCSessionDescription

from app.config.settings import config_dir
from app.net.tls import ensure_self_signed_cert, lan_ip
from app.sources.base import CameraSource

_MAX_UPLOAD = 64 * 1024 * 1024  # 64 MB: una foto full-res sta comodamente qui

_PAGE = """<!doctype html>
<html lang="it">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1, maximum-scale=1">
<title>Scanfly — Telefono</title>
<style>
  :root { color-scheme: dark; }
  body { margin:0; background:#111; color:#eee; font-family:-apple-system,system-ui,sans-serif;
         display:flex; flex-direction:column; height:100vh; }
  video { flex:1; width:100%; object-fit:contain; background:#000; }
  .bar { padding:14px; display:flex; gap:12px; align-items:center; justify-content:center; }
  button { font-size:18px; padding:12px 22px; border:0; border-radius:10px;
           background:#2d8cff; color:#fff; }
  button.ghost { background:#333; }
  #status { text-align:center; padding:8px; font-size:14px; color:#9ad; }
</style>
</head>
<body>
  <video id="v" autoplay playsinline muted></video>
  <div id="status">Premi «Avvia fotocamera» e inquadra il documento.</div>
  <div class="bar">
    <button id="start">Avvia fotocamera</button>
    <button id="shot" class="ghost" disabled>Scatta</button>
  </div>
<script>
let stream, pc, control;
const status = (t) => document.getElementById('status').textContent = t;

async function captureStill() {
  const track = stream.getVideoTracks()[0];
  // 1) ImageCapture (Chrome/Android): massima risoluzione foto del sensore.
  if (window.ImageCapture) {
    try {
      const ic = new ImageCapture(track);
      let opts = {};
      try {
        const caps = await ic.getPhotoCapabilities();
        if (caps.imageWidth && caps.imageWidth.max)
          opts = { imageWidth: caps.imageWidth.max, imageHeight: caps.imageHeight.max };
      } catch (e) {}
      return await ic.takePhoto(opts);
    } catch (e) { /* passa al fallback */ }
  }
  // 2) Fallback (iOS/Safari): fotogramma del video alla risoluzione della traccia,
  //    catturato sul telefono (niente compressione WebRTC) -> molto piu' nitido.
  const v = document.getElementById('v');
  const c = document.createElement('canvas');
  c.width = v.videoWidth; c.height = v.videoHeight;
  c.getContext('2d').drawImage(v, 0, 0);
  return await new Promise(r => c.toBlob(r, 'image/jpeg', 0.95));
}

async function sendPhoto() {
  try {
    status('Scatto in alta risoluzione…');
    const blob = await captureStill();
    await fetch('/photo', { method:'POST',
      headers:{'Content-Type':'application/octet-stream'}, body: blob });
    status('Foto inviata al Mac. Continua a inquadrare.');
  } catch (e) { status('Errore scatto: ' + e.message); }
}

document.getElementById('start').onclick = async () => {
  try {
    stream = await navigator.mediaDevices.getUserMedia({
      audio:false,
      video:{ facingMode:{ideal:'environment'}, width:{ideal:3840}, height:{ideal:2160} }
    });
    document.getElementById('v').srcObject = stream;
    pc = new RTCPeerConnection();
    control = pc.createDataChannel('control');
    control.onmessage = (e) => { if (e.data === 'capture') sendPhoto(); };
    stream.getTracks().forEach(t => pc.addTrack(t, stream));
    pc.oniceconnectionstatechange = () => status('Connessione: ' + pc.iceConnectionState);
    const offer = await pc.createOffer();
    await pc.setLocalDescription(offer);
    const resp = await fetch('/offer', { method:'POST',
      headers:{'Content-Type':'application/json'},
      body: JSON.stringify({sdp: pc.localDescription.sdp, type: pc.localDescription.type}) });
    await pc.setRemoteDescription(await resp.json());
    document.getElementById('shot').disabled = false;
    status('Collegato! Il Mac scatta da solo a pagina ferma; oppure premi «Scatta».');
  } catch (e) { status('Errore: ' + e.message); }
};
document.getElementById('shot').onclick = sendPhoto;
</script>
</body>
</html>"""


class PhoneSource(CameraSource):
    def __init__(self, host: str = "0.0.0.0", port: int = 8443, cert_dir: str | Path | None = None):
        self.name = "Telefono (browser)"
        self.host = host
        self.port = port
        self.cert_dir = Path(cert_dir) if cert_dir else config_dir() / "certs"
        self.url: str | None = None

        self._latest: np.ndarray | None = None      # ultimo frame video (anteprima)
        self._lock = threading.Lock()

        # Scatto full-res su richiesta del Mac
        self._control_channels: set = set()
        self._awaiting = threading.Event()           # True mentre capture_still attende
        self._still_ready = threading.Event()
        self._still_holder: dict = {}

        # Scatti spontanei (pulsante sul telefono)
        self._pending: list[np.ndarray] = []
        self._pending_lock = threading.Lock()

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
        app = web.Application(client_max_size=_MAX_UPLOAD)
        app.router.add_get("/", self._index)
        app.router.add_post("/offer", self._offer)
        app.router.add_post("/photo", self._photo)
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

        @pc.on("datachannel")
        def _on_channel(channel) -> None:
            if channel.label == "control":
                self._control_channels.add(channel)

                @channel.on("close")
                def _on_close() -> None:
                    self._control_channels.discard(channel)

        @pc.on("track")
        def _on_track(track) -> None:
            if track.kind == "video":
                asyncio.ensure_future(self._consume(track))

        await pc.setRemoteDescription(offer)
        answer = await pc.createAnswer()
        await pc.setLocalDescription(answer)
        return web.json_response({"sdp": pc.localDescription.sdp, "type": pc.localDescription.type})

    async def _photo(self, request: web.Request) -> web.Response:
        data = await request.read()
        img = cv2.imdecode(np.frombuffer(data, np.uint8), cv2.IMREAD_COLOR)
        if img is None:
            return web.Response(status=400, text="decodifica foto fallita")
        if self._awaiting.is_set():
            self._still_holder["img"] = img          # risposta a una richiesta del Mac
            self._still_ready.set()
        else:
            with self._pending_lock:                 # scatto manuale dal telefono
                self._pending.append(img)
        return web.Response(text="ok")

    async def _consume(self, track) -> None:
        while True:
            try:
                frame = await track.recv()
            except Exception:  # noqa: BLE001 - traccia terminata
                break
            img = frame.to_ndarray(format="bgr24")
            with self._lock:
                self._latest = img

    def _trigger_capture(self) -> None:
        for ch in list(self._control_channels):
            try:
                if ch.readyState == "open":
                    ch.send("capture")
            except Exception:  # noqa: BLE001
                pass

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

    def capture_still(self) -> np.ndarray | None:
        """Chiede al telefono una foto full-res e la attende (fallback: frame video)."""
        if not self._control_channels or self._loop is None:
            return self.read()
        self._still_holder.clear()
        self._still_ready.clear()
        self._awaiting.set()
        self._loop.call_soon_threadsafe(self._trigger_capture)
        got = self._still_ready.wait(timeout=8)
        self._awaiting.clear()
        return self._still_holder.get("img") if got else self.read()

    def pop_pending_still(self) -> np.ndarray | None:
        with self._pending_lock:
            return self._pending.pop(0) if self._pending else None

    def close(self) -> None:
        if self._loop is not None and self._loop.is_running():
            self._loop.call_soon_threadsafe(self._loop.stop)
        if self._thread is not None:
            self._thread.join(timeout=5)
        self._loop = None

    def is_open(self) -> bool:
        return self._thread is not None and self._thread.is_alive()
