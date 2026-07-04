# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Cos'è

**Scanfly**: app desktop **portable** single-purpose. Il telefono (via browser/WebRTC, QR code) scatta
**foto ad alta risoluzione** di documenti/fogli/libri e le manda al Mac, che rileva i bordi, raddrizza
(correzione prospettica), pulisce, mostra i passaggi in una **timeline animata** ed esporta in PDF
multipagina o immagini. macOS-first, pensata per essere portata a Windows (stack già compatibile).

È lo spin-off in-place del precedente "Scansionatore" multi-sorgente (webcam/capture card/selezione
dispositivi rimossi; la versione multi-sorgente resta nella cronologia git).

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

# Build dell'app portable -> dist/Scanfly.app
./packaging/build_macos.sh

# Auto-test del bundle (verifica headless che tutte le dipendenze siano incluse)
SCANFLY_SELFTEST=1 dist/Scanfly.app/Contents/MacOS/Scanfly   # stampa SELFTEST_OK
```

**Dipendenze**: installare sempre con `--only-binary=:all:` per usare i wheel precompilati per
Python 3.14 ed evitare compilazioni da sorgente:
`./.venv/bin/pip install --only-binary=:all: -r requirements.txt`

## Vincoli da non violare

- Usare **`opencv-python-headless`**, mai `opencv-python`: OpenCV con GUI caricherebbe una sua copia
  di Qt in conflitto con PySide6.
- **Non reintrodurre** le sorgenti rimosse: webcam/capture card (`webcam.py`, `discovery.py`),
  tethering reflex/gphoto2, OCR/Ollama. Scanfly è solo-telefono per scelta; l'unica altra sorgente è
  `SyntheticSource`, che serve **esclusivamente** a test e selftest (mai selezionabile dall'utente).
- La **pipeline resta indipendente da Qt/UI**: gli eventi di avanzamento passano per il callback
  `on_step` (vedi sotto), mai per segnali o import di PySide6 dentro `app/pipeline/`.
- Warning noto e **innocuo** all'avvio: doppia copia di ffmpeg (`libavdevice`) perché sia `cv2` sia
  `av`/aiortc ne includono una. Non è un bug da "risolvere".

## Architettura

Flusso: **telefono → pipeline → sessione → export**, con l'interfaccia (PySide6) che orchestra tramite
un thread di acquisizione. All'avvio la finestra parte subito e il server per il telefono viene avviato
al giro successivo dell'event loop (`QTimer.singleShot(0, ...)`).

### Sorgenti (`app/sources/`)
`CameraSource` (`base.py`) è il contratto comune (`open/read/capture_still/pop_pending_still/close/is_open`).
Implementazioni: `phone_webrtc.py` (il telefono, l'unica sorgente reale) e `synthetic.py` (pagina finta
animata, **solo** per test/selftest — resta in `app/sources/` perché il selftest gira anche dentro il
bundle, dove `tests/` non esiste). `MainWindow` riceve una `source_factory` opzionale: di default crea
`PhoneSource`, i test passano `SyntheticSource` (così lo smoke test non apre la porta 8443).

### Pipeline (`app/pipeline/`)
`ScanPipeline` (`scanner.py`) è il punto di composizione, usato sia dalla UI sia dai test:
- `analyze(frame, now)` → `(DocumentDetection, StabilityState)` su ogni frame di anteprima.
- `capture(still, book_mode, on_step=None)` → `CaptureResult(images=[...])`: ri-rileva il bordo sullo
  scatto, raddrizza, controlla la nitidezza, migliora; in modalità libro divide in due pagine.

**Correzione manuale dei bordi**: `CaptureResult` porta anche `source` (scatto originale) e `quad`;
le `Page` della sessione li conservano (insieme a `book_half` e `rotation`) così l'utente può
correggere a mano il quadrilatero a posteriori. La rielaborazione passa per la funzione module-level
`reprocess(source, quad, enhance_mode, book_mode)` in `scanner.py` (UI-free, non dipende da
worker/pipeline attivi); `four_point_transform` ordina gli angoli da solo (`order_points`), quindi il
quad può arrivare in qualsiasi ordine.

**Eventi di avanzamento** (`events.py`): `capture()` emette una sequenza ordinata di `StepEvent`
(`received → edges → warp → sharpness → [split] → enhance → done`) sul callback `on_step`, con
miniature ≤240px (`make_thumbnail`) e metadati (es. punteggio nitidezza). Il callback è avvolto in
try/except: un errore nell'osservatore non deve rompere la pipeline. Lo step `request` è emesso dal
worker (non dalla pipeline) prima di chiedere la foto al telefono.

Moduli: `detector.py` (Canny + fallback Otsu → quadrilatero a 4 punti; scarta il quad che riempie
quasi tutto il frame), `stability.py` (macchina a stati dell'auto-scatto; il **cooldown** dopo uno
scatto abilita anche l'avanzamento al giro pagina in modalità libro), `geometry.py` (warp prospettico),
`blur.py` (varianza del Laplaciano), `enhance.py` (original/auto/grayscale/blackwhite), `book.py`
(split della doppia pagina sul dorso).

### Threading e UI (`app/ui/`)
`CaptureWorker` (`capture_thread.py`, QThread) tiene tutta l'elaborazione **fuori dal thread Qt**:
legge i frame, esegue la pipeline ed emette `frame_ready`, `pages_captured` (`(CaptureResult,
is_auto)`), `processing_step` (un solo argomento `object` = `StepEvent`), `opened`, `error`. Gli array
numpy passano tra i thread come `object`; la conversione a `QImage` avviene sul thread principale
(`imageutil.py`). Se un segnale cambia numero di argomenti, aggiornare in parallelo `Signal(...)`,
l'`emit(...)` e lo slot: sono un punto tipico di bug.

`MainWindow` (`main_window.py`): centro a `QStackedWidget` — pagina 0 `ConnectPanel`
(`connect_panel.py`, QR + URL + istruzioni), pagina 1 `PreviewWidget`; si passa all'anteprima al primo
`frame_ready` (il pulsante "QR" in toolbar torna al pannello). In caso di `error` (es. porta occupata)
un dialog offre "Riprova" che ricrea worker+pipeline.

**Editor dei bordi** (`quad_editor.py`, `QuadEditorDialog`): aperto da "Modifica bordi…"/doppio clic
sulla miniatura; canvas con 4 maniglie trascinabili sul quad (lente d'ingrandimento dal full-res
durante il drag, frecce = 1 px, Shift = 10 px, Tab cambia angolo), anteprima raddrizzata laterale,
"Rileva di nuovo" e "Intero foglio". All'Applica `MainWindow._edit_borders` chiama `reprocess` e
ri-applica la `rotation` salvata della pagina; in modalità libro aggiorna entrambe le metà (pagine
sorelle = stesso `source` per identità).

**Timeline di elaborazione** (`steps_widget.py`, `ProcessingStepsWidget`): striscia di `StepCard` sotto
l'anteprima, pilotata dagli `StepEvent`. Regola chiave: **il widget accoda e anima, mai rallentare il
worker** — gli eventi finiscono in una deque e un `QTimer` sul main thread ne consuma uno ogni ~350ms;
l'esito finale arriva da `MainWindow` via `finish(success, message)` (accodato anch'esso, così appare
dopo gli step). Le card `request` e `split` sono nascoste finché il relativo evento non arriva.
Attenzione: nel widget si usa `isHidden()` e mai `isVisible()` (quest'ultimo è sempre False nei test
offscreen a finestra non mostrata).

### Sorgente telefono (`phone_webrtc.py` + `app/net/tls.py`)
`PhoneSource` avvia un **event loop asyncio in un thread dedicato** (aiohttp + aiortc), serve una pagina
HTML (embedded) ed espone `.url`; `MainWindow` la mostra come QR nel `ConnectPanel`. `getUserMedia`
richiede HTTPS anche in LAN → certificato self-signed da `tls.py` (in `~/.config/scanfly/certs`).

**Due percorsi da tenere distinti** (è il concetto chiave di questa sorgente):
- **Anteprima** = video WebRTC → `read()` espone l'ultimo frame decodificato (bassa risoluzione), usato
  solo per mirare e per il rilevamento bordi in tempo reale.
- **Scansione** = una **foto full-res** presa dal telefono, NON il frame video. `capture_still()` invia
  "capture" sul data channel di controllo (Mac→telefono); il telefono cattura (`ImageCapture.takePhoto` su
  Android, fotogramma canvas su iOS/Safari) e fa `POST /photo`; il Mac decodifica con cv2 e la passa alla
  pipeline. Il pulsante "Scatta" sul telefono invia una foto spontanea che va in coda: il worker la raccoglie
  con `pop_pending_still()` (metodo di `CameraSource`) e la elabora come scatto manuale. L'Application aiohttp
  alza `client_max_size` perché le foto full-res pesano parecchi MB.

### Config ed export
`Settings` (`app/config/settings.py`) è un dataclass persistito in `~/.config/scanfly/settings.json`;
è **condiviso per riferimento** con la pipeline, quindi alcune modifiche (es. `enhance_mode`) hanno effetto
subito senza riavviare il worker. `config_dir()` è l'unico punto di verità per la cartella di
configurazione (la usa anche `PhoneSource` per i certificati). Export: `export/pdf.py` (PyMuPDF, PDF
multipagina) ed `export/images.py` (Pillow: PNG/JPEG/TIFF/WebP/BMP).

## Test senza hardware

I test e i drive headless usano `SyntheticSource` e `QT_QPA_PLATFORM=offscreen`. Il flusso completo
(rilevamento → stabilità → scatto → raddrizzamento → export) è coperto da `tests/test_pipeline.py`
(incluso lo smoke della finestra con factory sintetica); gli eventi di step da `tests/test_steps.py`
(pipeline) e `tests/test_steps_widget.py` (widget); la correzione manuale dei bordi (`reprocess` +
`QuadEditorDialog`) da `tests/test_editor.py`; la sorgente telefono (server + TLS + pagina servita
+ upload `/photo`) da `tests/test_phone.py`. Il video WebRTC reale richiede un telefono e non è coperto
dai test automatici.
