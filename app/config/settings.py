"""Impostazioni dell'app, persistite in JSON nella cartella utente."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field
from pathlib import Path


def config_dir() -> Path:
    """Cartella di configurazione dell'app (settings, certificati)."""
    d = Path.home() / ".config" / "scanfly"
    d.mkdir(parents=True, exist_ok=True)
    return d


@dataclass
class Settings:
    # Sorgente telefono
    phone_port: int = 8443  # porta del server a cui si collega il telefono

    # Rilevamento / auto-scatto
    auto_capture: bool = True
    min_area_ratio: float = 0.15
    hold_seconds: float = 1.2
    move_thresh_ratio: float = 0.02

    # Qualita'
    blur_threshold: float = 60.0
    enhance_mode: str = "auto"  # vedi app.pipeline.enhance.MODES
    book_mode: bool = False     # divide la doppia pagina del libro in due

    # Export
    output_dir: str = field(default_factory=lambda: str(Path.home() / "Scansioni"))
    pdf_dpi: int = 200

    # --- persistenza ---
    @classmethod
    def path(cls) -> Path:
        return config_dir() / "settings.json"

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
