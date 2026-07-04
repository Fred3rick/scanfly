# Scansionatore

Applicazione portable per scansionare documenti, fogli e libri in autonomia:
inquadri, l'app riconosce i bordi in tempo reale, scatta da sola quando la
pagina è ferma, la raddrizza e la pulisce. Esporta in PDF (anche multipagina) e
in immagini (PNG/JPEG/TIFF/WebP/BMP).

Stato: **Fasi 0–3 (nucleo)** — sorgente webcam/UVC + sorgente di test.
In arrivo: modalità libro, sorgente telefono (browser/WebRTC), reflex (gphoto2),
OCR via Ollama, impacchettamento portable. Vedi il piano del progetto.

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

## Test

```bash
QT_QPA_PLATFORM=offscreen ./.venv/bin/python -m pytest -q
```
