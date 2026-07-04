"""Finestra principale: collegamento telefono, anteprima, sessione ed export."""
from __future__ import annotations

from pathlib import Path
from typing import Callable

import cv2

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QIcon, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QMessageBox,
    QPushButton,
    QStackedWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from app.config.settings import Settings
from app.export import images as export_images
from app.export import pdf as export_pdf
from app.pipeline.scanner import ScanPipeline, reprocess
from app.session.document import ScanSession
from app.sources.base import CameraSource
from app.ui.capture_thread import CaptureWorker
from app.ui.connect_panel import ConnectPanel
from app.ui.imageutil import bgr_to_thumbnail
from app.ui.preview_widget import PreviewWidget
from app.ui.steps_widget import ProcessingStepsWidget

# Etichetta mostrata -> modalita' di enhancement interna
_ENHANCE_CHOICES = [
    ("Colore (auto)", "auto"),
    ("Scala di grigi", "grayscale"),
    ("Bianco e nero", "blackwhite"),
    ("Originale", "original"),
]


class MainWindow(QMainWindow):
    def __init__(self, source_factory: Callable[[], CameraSource] | None = None):
        super().__init__()
        self.setWindowTitle("Scanfly")
        self.resize(1080, 720)

        self.settings = Settings.load()
        self.session = ScanSession()
        self.pipeline: ScanPipeline | None = None
        self.worker: CaptureWorker | None = None
        # Factory della sorgente: di default il telefono; i test passano la sintetica.
        self._source_factory = source_factory or self._phone_source
        self._live = False        # True dal primo frame video ricevuto
        self._user_on_qr = False  # l'utente ha richiesto di rivedere il QR

        self._build_ui()
        self.statusBar().showMessage("Avvio del server per il telefono…")
        # La finestra appare subito; il server parte al giro successivo dell'event loop.
        QTimer.singleShot(0, self._start_worker)

    def _phone_source(self) -> CameraSource:
        # Import pigro: aiortc/av si caricano solo all'avvio vero.
        from app.sources.phone_webrtc import PhoneSource

        return PhoneSource(port=self.settings.phone_port)

    # ------------------------------------------------------------------ UI
    def _build_ui(self) -> None:
        self.preview = PreviewWidget()
        self.connect_panel = ConnectPanel()

        self.auto_check = QCheckBox("Scatto automatico")
        self.auto_check.setChecked(self.settings.auto_capture)
        self.auto_check.toggled.connect(self._on_auto_toggled)

        self.book_check = QCheckBox("Modalità libro")
        self.book_check.setToolTip("Divide automaticamente la doppia pagina del libro in due")
        self.book_check.setChecked(self.settings.book_mode)
        self.book_check.toggled.connect(self._on_book_toggled)

        self.capture_btn = QPushButton("Scatta ora")
        self.capture_btn.clicked.connect(self._manual_capture)
        self.capture_btn.setEnabled(False)

        self.enhance_combo = QComboBox()
        for label, mode in _ENHANCE_CHOICES:
            self.enhance_combo.addItem(label, mode)
        idx = next((i for i, (_, m) in enumerate(_ENHANCE_CHOICES) if m == self.settings.enhance_mode), 0)
        self.enhance_combo.setCurrentIndex(idx)
        self.enhance_combo.currentIndexChanged.connect(self._on_enhance_changed)

        self.qr_btn = QToolButton()
        self.qr_btn.setText("QR")
        self.qr_btn.setCheckable(True)
        self.qr_btn.setToolTip("Mostra di nuovo il QR per collegare il telefono")
        self.qr_btn.toggled.connect(self._on_qr_toggled)

        controls = QHBoxLayout()
        controls.addWidget(self.auto_check)
        controls.addWidget(self.book_check)
        controls.addWidget(self.capture_btn)
        controls.addSpacing(16)
        controls.addWidget(QLabel("Resa:"))
        controls.addWidget(self.enhance_combo)
        controls.addStretch(1)
        controls.addWidget(self.qr_btn)

        # Centro: pannello QR finche' il telefono non trasmette, poi anteprima live.
        self.stack = QStackedWidget()
        self.stack.addWidget(self.connect_panel)  # pagina 0
        self.stack.addWidget(self.preview)        # pagina 1

        # Timeline dei passaggi di elaborazione dello scatto.
        self.steps = ProcessingStepsWidget()

        central = QWidget()
        layout = QVBoxLayout(central)
        layout.addLayout(controls)
        layout.addWidget(self.stack, 1)
        layout.addWidget(self.steps)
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
        self.thumbs.itemDoubleClicked.connect(lambda _item: self._edit_borders())
        v.addWidget(self.thumbs, 1)

        row = QHBoxLayout()
        self.rotate_btn = QPushButton("Ruota")
        self.rotate_btn.clicked.connect(self._rotate_selected)
        self.delete_btn = QPushButton("Elimina")
        self.delete_btn.clicked.connect(self._delete_selected)
        row.addWidget(self.rotate_btn)
        row.addWidget(self.delete_btn)
        v.addLayout(row)

        self.edit_borders_btn = QPushButton("Modifica bordi…")
        self.edit_borders_btn.setToolTip(
            "Correggi a mano il ritaglio e il raddrizzamento della pagina selezionata (anche doppio clic)"
        )
        self.edit_borders_btn.clicked.connect(self._edit_borders)
        v.addWidget(self.edit_borders_btn)

        self.save_pdf_btn = QPushButton("Salva PDF…")
        self.save_pdf_btn.clicked.connect(self._save_pdf)
        self.save_img_btn = QPushButton("Salva immagini…")
        self.save_img_btn.clicked.connect(self._save_images)
        v.addWidget(self.save_pdf_btn)
        v.addWidget(self.save_img_btn)

        dock.setWidget(panel)
        self.addDockWidget(Qt.DockWidgetArea.RightDockWidgetArea, dock)

    # ---------------------------------------------------------------- worker
    def _start_worker(self) -> None:
        # Aggiorna le impostazioni dalla UI prima di costruire la pipeline.
        self.settings.enhance_mode = self.enhance_combo.currentData()
        self.settings.auto_capture = self.auto_check.isChecked()
        self.settings.book_mode = self.book_check.isChecked()

        source = self._source_factory()
        self.pipeline = ScanPipeline(self.settings)
        self.worker = CaptureWorker(source, self.pipeline)
        self.worker.frame_ready.connect(self._on_frame_ready)
        self.worker.pages_captured.connect(self._on_pages_captured)
        self.worker.processing_step.connect(self.steps.enqueue)
        self.worker.opened.connect(self._on_source_opened)
        self.worker.error.connect(self._on_error)
        self.worker.start()

    def _stop_worker(self) -> None:
        if self.worker is not None:
            self.worker.stop()
            self.worker = None
        self.pipeline = None
        self._live = False
        self.capture_btn.setEnabled(False)
        self.preview.clear()
        self.steps.reset()
        self.stack.setCurrentWidget(self.connect_panel)

    # --------------------------------------------------------------- segnali
    def _on_source_opened(self, source) -> None:
        self.capture_btn.setEnabled(True)
        url = getattr(source, "url", None)
        if url:
            self.connect_panel.set_url(url)
            self.statusBar().showMessage(f"Apri questo indirizzo sul telefono: {url}")
        else:
            self.statusBar().showMessage("Sorgente pronta.")

    def _on_frame_ready(self, frame, overlay) -> None:
        self.preview.set_frame(frame, overlay)
        if not self._live:
            self._live = True
            self.statusBar().showMessage("Telefono collegato. Inquadra un documento.")
        if not self._user_on_qr:
            self.stack.setCurrentWidget(self.preview)

    def _on_qr_toggled(self, checked: bool) -> None:
        self._user_on_qr = checked
        if checked:
            self.stack.setCurrentWidget(self.connect_panel)
        elif self._live:
            self.stack.setCurrentWidget(self.preview)

    def _on_pages_captured(self, result, is_auto: bool) -> None:
        if is_auto and not result.sharp:
            # Scatto automatico mosso: scarta e riprova.
            self.steps.finish(False, "Scatto mosso — scartato")
            self.statusBar().showMessage(f"Scatto mosso (nitidezza {result.sharpness:.0f}), riprovo…")
            if self.pipeline is not None:
                self.pipeline.reset()
            return

        is_book = len(result.images) > 1
        for half, image in enumerate(result.images):
            page = self.session.add(
                image,
                source=result.source,
                quad=result.quad,
                book_half=half if is_book else -1,
            )
            item = QListWidgetItem(QIcon(bgr_to_thumbnail(page.image)), f"Pagina {len(self.session)}")
            self.thumbs.addItem(item)
            self.thumbs.setCurrentItem(item)
        self.count_label.setText(f"Pagine: {len(self.session)}")
        QApplication.beep()
        added = f"{len(result.images)} pagine acquisite" if is_book else "Pagina acquisita"
        self.steps.finish(True, f"{added} — totale {len(self.session)}")
        msg = f"{added} (totale {len(self.session)})."
        if not result.sharp:
            msg += f" Nitidezza bassa: {result.sharpness:.0f}."
        self.statusBar().showMessage(msg)

    def _on_error(self, message: str) -> None:
        self._stop_worker()
        self.connect_panel.set_status("Server non avviato.")
        retry = QMessageBox.warning(
            self,
            "Errore sorgente",
            f"{message}\n\nRiprovare ad avviare il server?",
            QMessageBox.StandardButton.Retry | QMessageBox.StandardButton.Cancel,
            QMessageBox.StandardButton.Retry,
        )
        if retry == QMessageBox.StandardButton.Retry:
            self.connect_panel.set_status("Avvio del server…")
            self._start_worker()

    def _on_book_toggled(self, on: bool) -> None:
        self.settings.book_mode = on
        if self.worker is not None:
            self.worker.set_book(on)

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

    def _edit_borders(self) -> None:
        """Correzione manuale di ritaglio e raddrizzamento della pagina selezionata."""
        i = self._selected_index()
        if i < 0:
            return
        page = self.session.pages[i]
        if page.source is None:
            QMessageBox.information(
                self, "Modifica bordi", "Per questa pagina lo scatto originale non è disponibile."
            )
            return

        from app.pipeline.detector import DocumentDetector
        from app.ui.quad_editor import QuadEditorDialog

        detector = DocumentDetector(min_area_ratio=self.settings.min_area_ratio)

        def detect(img):
            detection = detector.detect(img)
            return detection.quad if detection.found else None

        book = page.book_half >= 0
        dialog = QuadEditorDialog(self, page.source, page.quad, detect=detect, book_mode=book)
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return

        quad = dialog.result_quad()
        images = reprocess(page.source, quad, self.settings.enhance_mode, book_mode=book)

        # In modalita' libro il quad vive sulla doppia pagina: aggiorna entrambe le meta'.
        if book:
            targets = [(j, p) for j, p in enumerate(self.session.pages) if p.source is page.source]
        else:
            targets = [(i, page)]
        for j, p in targets:
            new_image = images[p.book_half] if book and p.book_half < len(images) else images[0]
            for _ in range(p.rotation % 4):
                new_image = cv2.rotate(new_image, cv2.ROTATE_90_CLOCKWISE)
            p.image = new_image
            p.quad = quad
            self.thumbs.item(j).setIcon(QIcon(bgr_to_thumbnail(p.image)))
        updated = "entrambe le pagine della doppia" if book and len(targets) > 1 else f"pagina {i + 1}"
        self.statusBar().showMessage(f"Bordi aggiornati: {updated}.")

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
