# Scansionatore

Applicazione portable per scansionare documenti, fogli e libri in autonomia:
inquadri, l'app riconosce i bordi in tempo reale, scatta da sola quando la
pagina è ferma, la raddrizza e la pulisce. Esporta in PDF (anche multipagina) e
in immagini (PNG/JPEG/TIFF/WebP/BMP).

Stato: **Fasi 0–5** — nucleo pipeline, enhancement, sessione/export, modalità
libro, sorgenti con nome reale + rinomina, e sorgente **telefono via browser
(WebRTC)**. In arrivo: impacchettamento portable (Fase 8).
(Le funzioni reflex/gphoto2 e OCR/Ollama sono state escluse su richiesta.)

## Requisiti

- macOS (Apple Silicon), Python 3.14 (già presente via Homebrew)
- Le dipendenze sono nel `.venv` locale (cartella del progetto)

## Installazione (già fatta)

```bash
python3.14 -m venv .venv
./.venv/bin/pip install -r requirements.txt
```

## Avvio

```bash
./.venv/bin/python -m app.main
```

oppure doppio clic su **run.command**.

Alla prima apertura di una webcam, macOS chiede il permesso **Fotocamera**:
concedilo all'app da cui lanci (Terminale, o l'app impacchettata).

## Uso rapido

1. Scegli la **Sorgente** (webcam o "Sorgente di test") e premi **Collega**.
2. Inquadra un foglio: il bordo rilevato appare in verde.
3. Con **Scatto automatico** attivo, tieni fermo: parte il conto alla rovescia e
   scatta da solo. In alternativa premi **Scatta ora** (o la barra spaziatrice).
4. Le pagine compaiono nel pannello a destra (ruota/elimina).
5. **Salva PDF…** o **Salva immagini…** per esportare.

Attiva **Modalità libro** per dividere automaticamente la doppia pagina di un
libro aperto in due pagine.

## Collegare il telefono (Android/iPhone) via Wi-Fi

1. Metti Mac e telefono sulla **stessa rete Wi-Fi**.
2. Scegli la sorgente **"Telefono (browser)"** → **Collega**: compare una
   finestra con **QR code** e indirizzo `https://IP:8443/`.
3. Sul telefono inquadra il QR (o digita l'indirizzo nel browser).
4. Accetta l'**avviso di sicurezza** (certificato locale self-signed): su Chrome
   "Avanzate → Procedi", su Safari "Mostra dettagli → Visita sito".
5. Premi **"Avvia fotocamera"** e concedi il permesso.

Il video WebRTC serve solo per l'**anteprima** (mira e rilevamento bordi). Ogni
**scatto** (automatico a pagina ferma, o "Scatta ora" sul Mac, o "Scatta" sul
telefono) fa catturare al telefono una **foto ad alta risoluzione** che viene
inviata al Mac ed elaborata: così la scansione è nitida e adatta all'OCR, non un
fotogramma video compresso. Su Android usa `ImageCapture` (risoluzione massima
del sensore); su iPhone/Safari un fotogramma alla risoluzione della fotocamera.

> Nota: la fotocamera del browser richiede HTTPS, per questo il certificato
> locale. È normale che il telefono avvisi che "non è sicuro": è il tuo Mac.

## Risoluzione problemi

- **Avviso `Class AVF... implemented in both ... libavdevice`** all'avvio della
  sorgente telefono: OpenCV e PyAV includono ciascuno una copia di ffmpeg. È un
  avviso noto e in genere innocuo.
- **La webcam non parte**: concedi il permesso Fotocamera all'app da cui lanci e
  rilancia.

## Creare l'app portable (.app)

```bash
./packaging/build_macos.sh
```
Produce **dist/Scansionatore.app**: una cartella-bundle autosufficiente (nessuna
dipendenza di sistema). Puoi copiarla dove vuoi e avviarla con doppio clic.
La prima volta macOS potrebbe chiedere conferma per un'app non firmata
(clic destro → Apri) e i permessi Fotocamera / Rete locale.

Verifica rapida del bundle (auto-test headless):
```bash
SCANSIONATORE_SELFTEST=1 dist/Scansionatore.app/Contents/MacOS/Scansionatore
# stampa SELFTEST_OK se tutto e' a posto
```

## Test

```bash
QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q
```
