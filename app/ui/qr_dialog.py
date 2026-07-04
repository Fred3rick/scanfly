"""Finestra con QR code e indirizzo per collegare il telefono."""
from __future__ import annotations

import io

import segno
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout


def _qr_pixmap(url: str, scale: int = 8) -> QPixmap:
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=scale, border=2)
    pix = QPixmap()
    pix.loadFromData(buf.getvalue(), "PNG")
    return pix


class PhoneQrDialog(QDialog):
    def __init__(self, parent, url: str):
        super().__init__(parent)
        self.setWindowTitle("Collega il telefono")
        layout = QVBoxLayout(self)

        info = QLabel(
            "Con il telefono sulla stessa rete Wi-Fi, inquadra il QR oppure apri "
            "l'indirizzo nel browser. Accetta l'avviso di sicurezza (certificato "
            "locale) e premi «Avvia fotocamera»."
        )
        info.setWordWrap(True)
        layout.addWidget(info)

        qr = QLabel()
        qr.setPixmap(_qr_pixmap(url))
        qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(qr)

        link = QLabel(f"<b>{url}</b>")
        link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(link)
