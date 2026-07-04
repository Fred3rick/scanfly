# Scanfly

Applicazione desktop **portable** che trasforma il telefono nello scanner del
Mac: il telefono (via browser, nessuna app da installare) scatta **foto ad
alta risoluzione** di documenti, fogli e libri; il Mac riconosce i bordi,
raddrizza, pulisce e mostra **in tempo reale i passaggi di elaborazione** in
una timeline animata. Esporta in PDF (anche multipagina) o in immagini
(PNG/JPEG/TIFF/WebP/BMP).

macOS-first, pensata per essere portata a Windows (stack già compatibile).

> È lo spin-off in-place del precedente "Scansionatore" multi-sorgente
> (webcam/capture card/OCR): quella versione resta nella cronologia git.

## Indice

- [Caratteristiche](#caratteristiche)
- [Requisiti](#requisiti)
- [Installazione](#installazione)
- [Avvio](#avvio)
- [Come si usa](#come-si-usa)
- [Perché le scansioni sono nitide](#perché-le-scansioni-sono-nitide)
- [Test](#test)
- [Creare l'app portable (.app)](#creare-lapp-portable-app)
- [Risoluzione problemi](#risoluzione-problemi)
- [Architettura](#architettura)

## Caratteristiche

- **Collegamento via QR code**: nessuna app da installare sul telefono, basta
  il browser.
- **Rilevamento bordi in tempo reale** e scatto automatico a pagina ferma.
- **Foto full-res** dal telefono per ogni scatto (non un fotogramma video
  compresso).
- **Timeline animata** dei passaggi di elaborazione (bordi → raddrizzamento →
  nitidezza → miglioramento).
- **Correzione manuale dei bordi** con editor dedicato (trascinamento angoli,
  lente d'ingrandimento, rilevamento automatico o "intero foglio").
- **Modalità libro**: divide automaticamente la doppia pagina in due immagini.
- **Export** in PDF multipagina o immagini (PNG/JPEG/TIFF/WebP/BMP).

## Requisiti

- macOS (Apple Silicon), Python 3.14 (già presente via Homebrew)
- Le dipendenze sono nel `.venv` locale (cartella del progetto)
- Un telefono (Android o iPhone) sulla stessa rete Wi-Fi del Mac

## Installazione

```bash
python3.14 -m venv .venv
./.venv/bin/pip install --only-binary=:all: -r requirements.txt
```

`--only-binary=:all:` forza l'uso dei wheel precompilati per Python 3.14,
evitando compilazioni da sorgente.

## Avvio

```bash
./.venv/bin/python -m app.main
```

oppure doppio clic su **run.command**.

## Come si usa

1. Avvia l'app: compare subito un **QR code** con l'indirizzo `https://IP:8443/`.
2. Sul telefono (stessa rete Wi-Fi) inquadra il QR o digita l'indirizzo nel
   browser.
3. Accetta l'**avviso di sicurezza** (certificato locale self-signed): su Chrome
   "Avanzate → Procedi", su Safari "Mostra dettagli → Visita sito".
4. Premi **"Avvia fotocamera"** e concedi il permesso: sul Mac appare
   l'anteprima live.
5. Inquadra un foglio: il bordo rilevato appare in verde. Con **Scatto
   automatico** attivo, tieni fermo e l'app scatta da sola; in alternativa
   premi **Scatta ora** sul Mac (o la barra spaziatrice), oppure **Scatta** sul
   telefono.
6. Sotto l'anteprima, la **timeline di elaborazione** mostra i passaggi in
   diretta: foto ricevuta → rilevamento bordi → raddrizzamento → controllo
   nitidezza → miglioramento → aggiunta alla sessione, con le miniature
   intermedie. Uno scatto automatico mosso viene scartato (step in rosso).
7. Le pagine compaiono nel pannello a destra (ruota/elimina).
8. Se il ritaglio automatico non convince, **Modifica bordi…** (o doppio clic
   sulla miniatura) apre l'editor manuale: trascini i 4 angoli del
   quadrilatero (lente d'ingrandimento per la precisione; frecce = 1 px,
   Shift+frecce = 10 px), vedi l'anteprima raddrizzata e applichi. "Rileva di
   nuovo" rilancia il rilevamento automatico, "Intero foglio" usa tutta la
   foto. In modalità libro la correzione aggiorna entrambe le metà della
   doppia pagina.
9. **Salva PDF…** o **Salva immagini…** per esportare.

Attiva **Modalità libro** per dividere automaticamente la doppia pagina di un
libro aperto in due pagine. Il pulsante **QR** in alto a destra rimostra il
pannello di collegamento.

## Perché le scansioni sono nitide

Il video WebRTC serve solo per l'**anteprima** (mira e rilevamento bordi). Ogni
**scatto** fa catturare al telefono una **foto ad alta risoluzione** che viene
inviata al Mac ed elaborata: non un fotogramma video compresso. Su Android usa
`ImageCapture` (risoluzione massima del sensore); su iPhone/Safari un
fotogramma alla risoluzione della fotocamera.

> Nota: la fotocamera del browser richiede HTTPS, per questo il certificato
> locale. È normale che il telefono avvisi che "non è sicuro": è il tuo Mac.

## Test

```bash
QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q
```

I test girano senza hardware grazie a una sorgente sintetica (pagina finta
animata) e a Qt in modalità headless; coprono pipeline, eventi di step,
editor dei bordi e sorgente telefono (server + TLS + upload foto).

## Creare l'app portable (.app)

```bash
./packaging/build_macos.sh
```

Produce **dist/Scanfly.app**: una cartella-bundle autosufficiente (nessuna
dipendenza di sistema). Puoi copiarla dove vuoi e avviarla con doppio clic. La
prima volta macOS potrebbe chiedere conferma per un'app non firmata (clic
destro → Apri) e il permesso Rete locale.

Verifica rapida del bundle (auto-test headless):

```bash
SCANFLY_SELFTEST=1 dist/Scanfly.app/Contents/MacOS/Scanfly
# stampa SELFTEST_OK se tutto e' a posto
```

## Risoluzione problemi

- **Avviso `Class AVF... implemented in both ... libavdevice`** all'avvio:
  OpenCV e PyAV includono ciascuno una copia di ffmpeg. È un avviso noto e in
  genere innocuo.
- **Porta occupata all'avvio**: l'app propone "Riprova"; chiudi l'altra istanza
  o cambia `phone_port` in `~/.config/scanfly/settings.json`.

## Architettura

Flusso: **telefono → pipeline → sessione → export**, con l'interfaccia
(PySide6) che orchestra tramite un thread di acquisizione dedicato, tenendo
tutta l'elaborazione fuori dal thread Qt. Per i dettagli su moduli, contratti
ed eventi di avanzamento vedi [`CLAUDE.md`](CLAUDE.md).
