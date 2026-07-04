"""Pannello di collegamento del telefono: QR code, indirizzo e istruzioni.

E' la prima schermata dell'app: resta visibile finche' il telefono non inizia a
trasmettere il video, poi la finestra passa all'anteprima live.
"""
from __future__ import annotations

import io

import segno
from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


def _qr_pixmap(url: str, scale: int = 9) -> QPixmap:
    buf = io.BytesIO()
    segno.make(url, error="m").save(buf, kind="png", scale=scale, border=2)
    pix = QPixmap()
    pix.loadFromData(buf.getvalue(), "PNG")
    return pix


class ConnectPanel(QWidget):
    def __init__(self):
        super().__init__()
        layout = QVBoxLayout(self)
        layout.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.setSpacing(14)

        title = QLabel("Collega il telefono")
        title.setStyleSheet("font-size: 24px; font-weight: 600;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        self._qr = QLabel()
        self._qr.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self._qr)

        self._link = QLabel()
        self._link.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._link.setStyleSheet("font-size: 16px; font-weight: 600;")
        self._link.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        layout.addWidget(self._link)

        info = QLabel(
            "Con il telefono sulla stessa rete Wi-Fi, inquadra il QR oppure apri\n"
            "l'indirizzo nel browser. Accetta l'avviso di sicurezza (certificato\n"
            "locale) e premi «Avvia fotocamera»."
        )
        info.setAlignment(Qt.AlignmentFlag.AlignCenter)
        info.setStyleSheet("color: palette(placeholder-text);")
        layout.addWidget(info)

        self._status = QLabel("Avvio del server…")
        self._status.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._status.setStyleSheet("color: palette(placeholder-text); font-style: italic;")
        layout.addWidget(self._status)

    def set_url(self, url: str) -> None:
        self._qr.setPixmap(_qr_pixmap(url))
        self._link.setText(url)
        self._status.setText("In attesa del telefono…")

    def set_status(self, text: str) -> None:
        self._status.setText(text)
