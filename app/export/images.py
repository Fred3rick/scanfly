"""Export delle pagine in formati immagine (PNG/JPEG/TIFF/WebP/BMP) via Pillow."""
from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np
from PIL import Image

# Estensione -> formato Pillow
FORMATS = {
    "png": "PNG",
    "jpg": "JPEG",
    "jpeg": "JPEG",
    "tiff": "TIFF",
    "webp": "WEBP",
    "bmp": "BMP",
}


def _to_pil(bgr: np.ndarray) -> Image.Image:
    return Image.fromarray(cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB))


def save_image(bgr: np.ndarray, path: str | Path, quality: int = 95) -> Path:
    path = Path(path)
    ext = path.suffix.lstrip(".").lower()
    fmt = FORMATS.get(ext, "PNG")
    img = _to_pil(bgr)
    if fmt == "JPEG":
        img.save(path, fmt, quality=quality)
    else:
        img.save(path, fmt)
    return path


def save_pages(pages, folder: str | Path, ext: str = "png", base: str = "pagina", quality: int = 95) -> list[Path]:
    """Salva ogni pagina come file separato; ritorna i percorsi scritti."""
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    written = []
    width = max(2, len(str(len(pages))))
    for i, page in enumerate(pages, start=1):
        path = folder / f"{base}_{i:0{width}d}.{ext.lower()}"
        written.append(save_image(page.image, path, quality=quality))
    return written
