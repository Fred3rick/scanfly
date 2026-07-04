"""Export in PDF multipagina via PyMuPDF (fitz).

Ogni pagina del PDF ha le dimensioni fisiche derivate dai pixel dell'immagine e
dal DPI scelto. Se una pagina ha testo OCR (Fase 7) viene aggiunto un layer di
testo invisibile, cosi' il PDF risulta cercabile e copiabile.
"""
from __future__ import annotations

from pathlib import Path

import cv2
import fitz  # PyMuPDF


def save_pdf(pages, path: str | Path, dpi: int = 200, text_layer: bool = True, jpeg_quality: int = 92) -> Path:
    path = Path(path)
    doc = fitz.open()
    try:
        for page in pages:
            bgr = page.image
            h, w = bgr.shape[:2]
            pt_w = w / dpi * 72.0
            pt_h = h / dpi * 72.0
            pdf_page = doc.new_page(width=pt_w, height=pt_h)
            rect = fitz.Rect(0, 0, pt_w, pt_h)

            ok, buf = cv2.imencode(".jpg", bgr, [cv2.IMWRITE_JPEG_QUALITY, jpeg_quality])
            if not ok:
                raise RuntimeError("Codifica JPEG della pagina fallita.")
            pdf_page.insert_image(rect, stream=buf.tobytes())

            if text_layer and page.text:
                # render_mode=3 -> testo invisibile sopra l'immagine (layer cercabile).
                pdf_page.insert_textbox(rect, page.text, fontsize=6, render_mode=3)
    except Exception:
        doc.close()
        raise

    path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(str(path), deflate=True, garbage=3)
    doc.close()
    return path
