"""Finestra principale: anteprima, controlli, sessione ed export."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import Settings
from app.export import images as export_images
from app.export import pdf as export_pdf
from app.pipeline.scanner import ScanPipeline
from app.session.document import ScanSession
from app.sources.synthetic import SyntheticSource
from app.sources.webcam import WebcamSource
from app.ui.capture_thread import CaptureWorker
from app.ui.imageutil import bgr_to_thumbnail
from app.ui.preview_widget import PreviewWidget

# Etichetta mostrata -> modalita' di enhancement interna
_ENHANCE_CHOICES = [
    ("Colore (auto)", "auto"),
    ("Scala di grigi", "grayscale"),
    ("Bianco e nero", "blackwhite"),
    ("Originale", "original"),
]
_SOURCE_CHOICES = [
    ("Sorgente di test", "synthetic", 0),
    ("Webcam 0", "webcam", 0),
    ("Webcam 1", "webcam", 1),
    ("Webcam 2", "webcam", 2),
]


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Scansionatore")
        self.resize(1080, 720)

        self.settings = Settings.load()
        self.session = ScanSession()
        self.pipeline: ScanPipeline | None = None
        self.worker: CaptureWorker | None = None

        self._build_ui()
        self.statusBar().showMessage("Pronto. Scegli una sorgente e premi Collega.")

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.preview = PreviewWidget()

        self.source_combo = QComboBox()
        for label, _kind, _idx in _SOURCE_CHOICES:
            self.source_combo.addItem(label)

        self.connect_btn = QPushButton("Collega")
        self.connect_btn.clicked.connect(self._toggle_connection)

        self.auto_check = QCheckBox("Scatto automatico")
        self.auto_check.setChecked(self.settings.auto_capture)
        self.auto_check.toggled.connect(self._on_auto_toggled)

        self.capture_btn = QPushButton("Scatta ora")
        self.capture_btn.clicked.connect(self._manual_capture)
        self.capture_btn.setEnabled(False)

        self.enhance_combo = QComboBox()
        for label, mode in _ENHANCE_CHOICES:
            self.enhance_combo.addItem(label, mode)
        idx = next((i for i, (_, m) in enumerate(_ENHANCE_CHOICES) if m == self.settings.enhance_mode), 0)
        self.enhance_combo.setCurrentIndex(idx)
        self.enhance_combo.currentIndexChanged.connect(self._on_enhance_changed)

        controls = QHBoxLayout()
        controls.addWidget(QLabel("Sorgente:"))
        controls.addWidget(self.source_combo)
        controls.addWidget(self.connect_btn)
        controls.addSpacing(16)
        controls.addWidget(self.auto_check)
        controls.addWidget(self.capture_btn)
        controls.addSpacing(16)
        controls.addWidget(QLabel("Resa:"))
        controls.addWidget(self.enhance_combo)
        controls.addStretch(1)

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(controls)
        layout.addWidget(self.preview, 1)
        self.setCentralWidget(central)

        self._build_side_panel()

        # Scorciatoia: barra spaziatrice = scatta ora.
        QShortcut(QKeySequence(Qt.Key.Key_Space), self, activated=self._manual_capture)

    def _build_side_panel(self) -> None:
        dock = QDockWidget("Pagine", self)
        dock.setAllowedAreas(Qt.DockWidgetArea.RightDockWidgetArea | Qt.DockWidgetArea.LeftDockWidgetArea)

        panel = QWidget()
        v = QVBoxLayout(panel)

        self.count_label = QLabel("Pagine: 0")
        v.addWidget(self.count_label)

        self.thumbs = QListWidget()
        self.thumbs.setIconSize(QSize(120, 160))
        v.addWidget(self.thumbs, 1)

        row = QHBoxLayout()
        self.rotate_btn = QPushButton("Ruota")
        self.rotate_btn.clicked.connect(self._rotate_selected)
        self.delete_btn = QPushButton("Elimina")
        self.delete_btn.clicked.connect(self._delete_selected)
        row.addWidget(self.rotate_btn)
        row.addWidget(self.delete_btn)
        v.addLayout(row)

        self.save_pdf_btn = QPushButton("Salva PDF…")
        self.save_pdf_btn.clicked.connect(self._save_pdf)
        self.save_img_btn = QPushButton("Salva immagini…")
        self.save_img_btn.clicked.connect(self._save_images)
        v.addWidget(self.save_pdf_btn)
        v.addWidget(self.save_img_btn)

        dock.setWidget(panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)

    # -------------------------------------------------------------- sorgente
    def _current_source(self):
        label, kind, idx = _SOURCE_CHOICES[self.source_combo.currentIndex()]
        if kind == "synthetic":
            return SyntheticSource()
        return WebcamSource(index=idx, width=1920, height=1080)

    def _toggle_connection(self) -> None:
        if self.worker is not None:
            self._disconnect_source()
        else:
            self._connect_source()

    def _connect_source(self) -> None:
        # Aggiorna le impostazioni dalla UI prima di costruire la pipeline.
        self.settings.enhance_mode = self.enhance_combo.currentData()
        self.settings.auto_capture = self.auto_check.isChecked()

        source = self._current_source()
        self.pipeline = ScanPipeline(self.settings)
        self.worker = CaptureWorker(source, self.pipeline)
        self.worker.frame_ready.connect(self._on_frame_ready)
        self.worker.page_captured.connect(self._on_page_captured)
        self.worker.error.connect(self._on_error)
        self.worker.start()

        self.connect_btn.setText("Scollega")
        self.capture_btn.setEnabled(True)
        self.source_combo.setEnabled(False)
        self.statusBar().showMessage("Collegato. Inquadra un documento.")

    def _disconnect_source(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.pipeline = None
        self.preview.clear()
        self.connect_btn.setText("Collega")
        self.capture_btn.setEnabled(False)
        self.source_combo.setEnabled(True)
        self.statusBar().showMessage("Scollegato.")

    # --------------------------------------------------------------- segnali
    def _on_frame_ready(self, frame, overlay) -> None:
        self.preview.set_frame(frame, overlay)

    def _on_page_captured(self, image, sharp: bool, score: float, is_auto: bool) -> None:
        if is_auto and not sharp:
            # Scatto automatico mosso: scarta e riprova.
            self.statusBar().showMessage(f"Scatto mosso (nitidezza {score:.0f}), riprovo…")
            if self.pipeline is not None:
                self.pipeline.reset()
            return

        page = self.session.add(image)
        item = QListWidgetItem(QIcon(bgr_to_thumbnail(page.image)), f"Pagina {len(self.session)}")
        self.thumbs.addItem(item)
        self.thumbs.setCurrentItem(item)
        self.count_label.setText(f"Pagine: {len(self.session)}")
        QApplication.beep()
        msg = f"Pagina {len(self.session)} acquisita."
        if not sharp:
            msg += f" (nitidezza bassa: {score:.0f})"
        self.statusBar().showMessage(msg)

    def _on_error(self, message: str) -> None:
        QMessageBox.warning(self, "Errore sorgente", message)
        self._disconnect_source()

    def _on_auto_toggled(self, on: bool) -> None:
        self.settings.auto_capture = on
        if self.worker is not None:
            self.worker.set_auto(on)

    def _on_enhance_changed(self) -> None:
        self.settings.enhance_mode = self.enhance_combo.currentData()

    def _manual_capture(self) -> None:
        if self.worker is not None:
            self.worker.request_manual()

    # ------------------------------------------------------------- sessione
    def _selected_index(self) -> int:
        return self.thumbs.currentRow()

    def _rotate_selected(self) -> None:
        i = self._selected_index()
        if i < 0:
            return
        self.session.rotate(i, clockwise=True)
        self.thumbs.item(i).setIcon(QIcon(bgr_to_thumbnail(self.session.pages[i].image)))

    def _delete_selected(self) -> None:
        i = self._selected_index()
        if i < 0:
            return
        self.session.remove(i)
        self.thumbs.takeItem(i)
        for j in range(self.thumbs.count()):
            self.thumbs.item(j).setText(f"Pagina {j + 1}")
        self.count_label.setText(f"Pagine: {len(self.session)}")

    # --------------------------------------------------------------- export
    def _ensure_pages(self) -> bool:
        if len(self.session) == 0:
            QMessageBox.information(self, "Nessuna pagina", "Non ci sono pagine da salvare.")
            return False
        return True

    def _save_pdf(self) -> None:
        if not self._ensure_pages():
            return
        default = str(Path(self.settings.output_dir) / "scansione.pdf")
        path, _ = QFileDialog.getSaveFileName(self, "Salva PDF", default, "PDF (*.pdf)")
        if not path:
            return
        try:
            export_pdf.save_pdf(self.session.pages, path, dpi=self.settings.pdf_dpi)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Errore", f"Salvataggio PDF fallito:\n{exc}")
            return
        self.statusBar().showMessage(f"PDF salvato: {path}")

    def _save_images(self) -> None:
        if not self._ensure_pages():
            return
        default = str(Path(self.settings.output_dir) / "pagina.png")
        path, _ = QFileDialog.getSaveFileName(
            self,
            "Salva immagini (scegli formato e cartella)",
            default,
            "PNG (*.png);;JPEG (*.jpg);;TIFF (*.tiff);;WebP (*.webp);;BMP (*.bmp)",
        )
        if not path:
            return
        p = Path(path)
        ext = p.suffix.lstrip(".").lower() or "png"
        try:
            written = export_images.save_pages(self.session.pages, p.parent, ext=ext, base=p.stem)
        except Exception as exc:  # noqa: BLE001
            QMessageBox.critical(self, "Errore", f"Salvataggio immagini fallito:\n{exc}")
            return
        self.statusBar().showMessage(f"Salvate {len(written)} immagini in {p.parent}")

    # ---------------------------------------------------------------- chiusura
    def closeEvent(self, event) -> None:
        if self.worker is not None:
            self.worker.stop()
        try:
            self.settings.save()
        except OSError:
            pass
        super().closeEvent(event)
