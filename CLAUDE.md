# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Cos'è

App desktop **portable** per scansionare documenti/fogli/libri in autonomia: rileva i bordi in tempo
reale, scatta da solo a pagina ferma, raddrizza (correzione prospettica), pulisce ed esporta in PDF
multipagina o immagini. macOS-first, pensata per essere portata a Windows (stack già compatibile).

Lingua: **UI e commenti in italiano, identificatori in inglese**. L'utente comunica in italiano.

## Comandi

Tutto gira dentro il venv locale `.venv` (Python 3.14).

```bash
# Avvio in sviluppo
./.venv/bin/python -m app.main

# Test (Qt in modalità headless è obbligatorio)
QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q
# Un singolo test:
QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest tests/test_pipeline.py::test_synthetic_autocapture_and_export

# Build dell'app portable -> dist/Scansionatore.app
./packaging/build_macos.sh

# Auto-test del bundle (verifica headless che tutte le dipendenze siano incluse)
SCANSIONATORE_SELFTEST=1 dist/Scansionatore.app/Contents/MacOS/Scansionatore   # stampa SELFTEST_OK
```

**Dipendenze**: installare sempre con `--only-binary=:all:` per usare i wheel precompilati per
Python 3.14 ed evitare compilazioni da sorgente:
`./.venv/bin/pip install --only-binary=:all: -r requirements.txt`

## Vincoli da non violare

- Usare **`opencv-python-headless`**, mai `opencv-python`: OpenCV con GUI caricherebbe una sua copia
  di Qt in conflitto con PySide6.
- **Non reintrodurre** il tethering reflex/gphoto2 (Fase 6) né l'OCR/Ollama (Fase 7): entrambi rimossi
  su richiesta dell'utente. Per le reflex/mirrorless si usa una scheda di acquisizione HDMI→USB, che
  appare come webcam e passa dal path `webcam.py`.
- Warning noto e **innocuo** all'avvio della sorgente telefono: doppia copia di ffmpeg (`libavdevice`)
  perché sia `cv2` sia `av`/aiortc ne includono una. Non è un bug da "risolvere".

## Architettura

Flusso: **sorgente → pipeline → sessione → export**, con l'interfaccia (PySide6) che orchestra tramite
un thread di acquisizione.

### Astrazione delle sorgenti (`app/sources/`)
`CameraSource` (`base.py`) è il contratto comune (`open/read/capture_still/close/is_open`). Aggiungere
una sorgente = implementare questa interfaccia. Implementazioni: `webcam.py` (OpenCV UVC — copre webcam,
capture card e Continuity Camera), `synthetic.py` (pagina finta animata, per test/demo senza hardware),
`phone_webrtc.py` (telefono via browser). `discovery.py` costruisce l'elenco mostrato all'utente con i
**nomi reali** dei dispositivi (via AVFoundation su macOS) e una `key` stabile usata per i soprannomi
persistiti in `Settings.source_names`.

### Pipeline (`app/pipeline/`)
`ScanPipeline` (`scanner.py`) è il punto di composizione, usato sia dalla UI sia dai test:
- `analyze(frame, now)` → `(DocumentDetection, StabilityState)` su ogni frame di anteprima.
- `capture(still, book_mode)` → `CaptureResult(images=[...])`: ri-rileva il bordo sullo scatto,
  raddrizza, controlla la nitidezza, migliora; in modalità libro divide in due pagine.

Moduli: `detector.py` (Canny + fallback Otsu → quadrilatero a 4 punti; scarta il quad che riempie
quasi tutto il frame, così una superficie vuota non fa scattare), `stability.py` (macchina a stati
dell'auto-scatto; il **cooldown** dopo uno scatto è anche ciò che abilita l'avanzamento al giro pagina
in modalità libro), `geometry.py` (warp prospettico), `blur.py` (varianza del Laplaciano), `enhance.py`
(modalità original/auto/grayscale/blackwhite), `book.py` (split della doppia pagina sul dorso).

### Threading e UI (`app/ui/`)
`CaptureWorker` (`capture_thread.py`, QThread) tiene tutta l'elaborazione **fuori dal thread Qt**:
legge i frame, esegue la pipeline ed emette segnali `frame_ready`, `pages_captured`, `opened`, `error`.
Gli array numpy passano tra i thread come `object`; la conversione a `QImage` avviene sul thread
principale (`imageutil.py`). `MainWindow` (`main_window.py`) crea worker+pipeline a ogni "Collega" e li
distrugge allo "Scollega". Se il segnale `pages_captured` cambia numero di argomenti, aggiornare in
parallelo `Signal(...)`, l'`emit(...)` e lo slot: sono un punto tipico di bug.

### Sorgente telefono (`phone_webrtc.py` + `app/net/tls.py`)
`PhoneSource` avvia un **event loop asyncio in un thread dedicato** (aiohttp + aiortc), serve una pagina
HTML (embedded) e riceve il video in WebRTC; `read()` espone l'ultimo frame decodificato per la pipeline.
`getUserMedia` richiede HTTPS anche in LAN → certificato self-signed generato da `tls.py`. La UI mostra
QR + URL (`qr_dialog.py`) quando il worker emette `opened` con una sorgente che ha `.url`.

### Config ed export
`Settings` (`app/config/settings.py`) è un dataclass persistito in `~/.config/scansionatore/settings.json`;
è **condiviso per riferimento** con la pipeline, quindi alcune modifiche (es. `enhance_mode`) hanno effetto
subito senza riconnettere. Export: `export/pdf.py` (PyMuPDF, PDF multipagina) ed `export/images.py`
(Pillow: PNG/JPEG/TIFF/WebP/BMP).

## Test senza hardware

I test e i drive headless usano `SyntheticSource` e `QT_QPA_PLATFORM=offscreen`. Il flusso completo
(rilevamento → stabilità → scatto → raddrizzamento → export) è coperto da `tests/test_pipeline.py`;
la sorgente telefono (server + TLS + pagina servita) da `tests/test_phone.py`. Il video WebRTC reale
richiede un telefono e non è coperto dai test automatici.
