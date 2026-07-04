"""Impostazioni dell'app, persistite in JSON nella cartella utente."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def _config_dir() -> Path:
    d = Path.home() / ".config" / "scansionatore"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    # Sorgente
    source_kind: str = "webcam"  # 'webcam' | 'synthetic' (in futuro: 'phone', 'dslr')
    webcam_index: int = 0

    # Rilevamento / auto-scatto
    auto_capture: bool = True
    min_area_ratio: float = 0.15
    hold_seconds: float = 1.2
    move_thresh_ratio: float = 0.02

    # Qualita'
    blur_threshold: float = 60.0
    enhance_mode: str = "auto"  # vedi app.pipeline.enhance.MODES

    # OCR (Fase 7)
    ocr_enabled: bool = False
    ollama_url: str = "http://localhost:11434"
    ollama_model: str = "llama3.2-vision"

    # Export
    output_dir: str = field(default_factory=lambda: str(Path.home() / "Scansioni"))
    pdf_dpi: int = 200

    # --- persistenza ---
    @classmethod
    def path(cls) -> Path:
        return _config_dir() / "settings.json"

    @classmethod
    def load(cls) -> "Settings":
        p = cls.path()
        if not p.exists():
            return cls()
        try:
            data = json.loads(p.read_text())
        except (json.JSONDecodeError, OSError):
            return cls()
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

    def save(self) -> None:
        self.path().write_text(json.dumps(asdict(self), indent=2))
