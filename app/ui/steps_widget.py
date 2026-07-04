"""Timeline animata dei passaggi di elaborazione di uno scatto.

Mostra una striscia di card (una per step della pipeline) che si accendono in
sequenza quando arriva una foto: foto ricevuta -> bordi -> raddrizzamento ->
nitidezza -> miglioramento -> aggiunta alla sessione, con le miniature
intermedie prodotte dalla pipeline.

La pipeline finisce in meno di un secondo, quindi gli eventi NON pilotano
direttamente la UI: vengono accodati e un QTimer sul thread principale ne
"recita" uno alla volta con una durata minima per step. Il worker non viene mai
rallentato.
"""
from __future__ import annotations

from collections import deque

from PySide6.QtCore import QEasingCurve, QPropertyAnimation, Qt, QTimer
from PySide6.QtWidgets import (
    QFrame,
    QGraphicsOpacityEffect,
    QHBoxLayout,
    QLabel,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.pipeline import events
from app.ui.imageutil import bgr_to_thumbnail

# Ordine e etichette delle card. `request` e `split` sono nascoste finche' il
# relativo evento non arriva (scatto dal telefono / modalita' libro).
_STEPS = [
    (events.STEP_REQUEST, "Richiesta al telefono"),
    (events.STEP_RECEIVED, "Foto ricevuta"),
    (events.STEP_EDGES, "Rilevamento bordi"),
    (events.STEP_WARP, "Raddrizzamento"),
    (events.STEP_SHARPNESS, "Controllo nitidezza"),
    (events.STEP_SPLIT, "Divisione pagine"),
    (events.STEP_ENHANCE, "Miglioramento"),
    (events.STEP_DONE, "Aggiunta alla sessione"),
]
_HIDDEN_BY_DEFAULT = {events.STEP_REQUEST, events.STEP_SPLIT}

# Evento sentinella accodato da MainWindow quando conosce l'esito finale.
_FINISH = "finish"

_MIN_STEP_MS = 350       # durata minima di uno step sullo schermo
_IDLE_AFTER_MS = 2500    # attesa prima di tornare allo stato di riposo

_COLORS = {
    "pending": "#8a8a8e",
    "active": "#2d8cff",   # stesso blu della pagina servita al telefono
    "ok": "#28b45a",
    "warn": "#e6980f",
    "failed": "#d84a3c",
}
_ICONS = {"pending": "○", "active": "●", "ok": "✓", "warn": "!", "failed": "✕"}


class StepCard(QFrame):
    """Una card della timeline: indicatore di stato, etichetta, dettaglio, miniatura."""

    def __init__(self, label: str):
        super().__init__()
        self.state = "pending"
        self.detail = ""
        self.setFixedWidth(132)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)

        v = QVBoxLayout(self)
        v.setContentsMargins(8, 6, 8, 6)
        v.setSpacing(2)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._icon = QLabel(_ICONS["pending"])
        self._icon.setFixedWidth(14)
        top.addWidget(self._icon)
        self._label = QLabel(label)
        self._label.setWordWrap(True)
        self._label.setStyleSheet("font-size: 11px; font-weight: 600;")
        top.addWidget(self._label, 1)
        v.addLayout(top)

        self._detail = QLabel("")
        self._detail.setStyleSheet("font-size: 10px; color: palette(placeholder-text);")
        self._detail.setWordWrap(True)
        v.addWidget(self._detail)

        v.addStretch(1)
        self._thumb = QLabel()
        self._thumb.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._thumb.setFixedHeight(56)
        self._thumb.hide()
        v.addWidget(self._thumb)

        # Pulsazione dell'indicatore quando la card e' attiva.
        self._pulse_fx = QGraphicsOpacityEffect(self._icon)
        self._icon.setGraphicsEffect(self._pulse_fx)
        self._pulse_fx.setOpacity(1.0)
        self._pulse = QPropertyAnimation(self._pulse_fx, b"opacity", self)
        self._pulse.setDuration(900)
        self._pulse.setKeyValueAt(0.0, 1.0)
        self._pulse.setKeyValueAt(0.5, 0.25)
        self._pulse.setKeyValueAt(1.0, 1.0)
        self._pulse.setLoopCount(-1)
        self._pulse.setEasingCurve(QEasingCurve.Type.InOutSine)

        self.set_state("pending")

    def set_state(self, state: str, detail: str = "", thumbnail=None) -> None:
        self.state = state
        self.detail = detail
        color = _COLORS[state]
        self._icon.setText(_ICONS[state])
        self._icon.setStyleSheet(f"color: {color}; font-size: 13px; font-weight: 700;")
        self._detail.setText(detail)
        border = color if state != "pending" else "palette(mid)"
        self.setStyleSheet(
            f"StepCard {{ background: palette(base); border: 1px solid {border}; border-radius: 8px; }}"
        )
        if state == "active":
            self._pulse.start()
        else:
            self._pulse.stop()
            self._pulse_fx.setOpacity(1.0)
        if thumbnail is not None:
            self._thumb.setPixmap(bgr_to_thumbnail(thumbnail, max_side=96).scaledToHeight(
                56, Qt.TransformationMode.SmoothTransformation
            ))
            self._thumb.show()
        elif state == "pending":
            self._thumb.hide()
            self._thumb.clear()


class ProcessingStepsWidget(QWidget):
    """Striscia orizzontale di StepCard pilotata dagli StepEvent della pipeline."""

    def __init__(self):
        super().__init__()
        self.setFixedHeight(120)

        h = QHBoxLayout(self)
        h.setContentsMargins(0, 4, 0, 0)
        h.setSpacing(6)
        self._cards: dict[str, StepCard] = {}
        self._order: list[str] = []
        for step, label in _STEPS:
            card = StepCard(label)
            self._cards[step] = card
            self._order.append(step)
            h.addWidget(card)
        h.addStretch(1)

        self._queue: deque = deque()
        self._timer = QTimer(self)
        self._timer.setInterval(_MIN_STEP_MS)
        self._timer.timeout.connect(self._advance)
        self._generation = 0  # invalida il ritorno a riposo se riparte una sequenza

        self.reset()

    # ------------------------------------------------------------------ API
    def enqueue(self, event) -> None:
        """Slot per `CaptureWorker.processing_step`: accoda senza bloccare."""
        self._queue.append(event)
        if not self._timer.isActive():
            self._advance()  # primo evento subito, i successivi a ritmo del timer
            self._timer.start()

    def finish(self, success: bool, message: str) -> None:
        """Esito finale (deciso da MainWindow, che conosce scarto/mosso).

        Viene accodato come gli altri eventi, cosi' compare dopo che la
        timeline ha recitato tutti gli step.
        """
        self.enqueue(events.StepEvent(_FINISH, ok=success, info={"message": message}))

    def reset(self) -> None:
        """Torna allo stato di riposo: card in grigio, quelle opzionali nascoste."""
        self._queue.clear()
        self._timer.stop()
        for step in self._order:
            card = self._cards[step]
            card.set_state("pending")
            card.setVisible(step not in _HIDDEN_BY_DEFAULT)

    # ------------------------------------------------------------- interno
    def _advance(self) -> None:
        if not self._queue:
            self._timer.stop()
            return
        self._apply(self._queue.popleft())

    def _visible_after(self, step: str) -> str | None:
        # isHidden() e non isVisible(): quest'ultimo e' False anche per le card
        # mostrate se la finestra non e' ancora visibile (es. test offscreen).
        i = self._order.index(step)
        for nxt in self._order[i + 1:]:
            if not self._cards[nxt].isHidden():
                return nxt
        return None

    def _restart_sequence(self) -> None:
        self._generation += 1
        for step in self._order:
            card = self._cards[step]
            card.set_state("pending")
            card.setVisible(step not in _HIDDEN_BY_DEFAULT)

    def _apply(self, event) -> None:
        step = event.step

        if step == _FINISH:
            self._apply_finish(event)
            return

        if step == events.STEP_REQUEST:
            # Nuova sequenza avviata dal Mac: si aspetta la foto dal telefono.
            self._restart_sequence()
            card = self._cards[step]
            card.show()
            card.set_state("active", "In attesa della foto dal telefono…")
            return

        if step == events.STEP_RECEIVED and self._cards[events.STEP_REQUEST].isHidden():
            # Foto spontanea dal pulsante del telefono: sequenza senza richiesta.
            self._restart_sequence()

        if step not in self._cards:
            return

        # Gli step precedenti ancora accesi come "attivi/pending" risultano completati.
        for prev in self._order[: self._order.index(step)]:
            prev_card = self._cards[prev]
            if not prev_card.isHidden() and prev_card.state in ("pending", "active"):
                prev_card.set_state("ok")

        card = self._cards[step]
        if step == events.STEP_SPLIT:
            card.show()

        state, detail = self._describe(event)
        card.set_state(state, detail, event.thumbnail)

        nxt = self._visible_after(step)
        if nxt is not None and step != events.STEP_DONE:
            self._cards[nxt].set_state("active")

    def _describe(self, event) -> tuple[str, str]:
        """Stato visivo e riga di dettaglio in italiano per un evento."""
        if event.step == events.STEP_EDGES:
            if event.ok:
                return "ok", "bordo trovato"
            return "warn", "bordo non trovato: uso l'intera foto"
        if event.step == events.STEP_WARP:
            return ("ok", "prospettiva corretta") if event.ok else ("warn", "senza ritaglio")
        if event.step == events.STEP_SHARPNESS:
            score = event.info.get("sharpness", 0.0)
            thr = event.info.get("threshold", 0.0)
            if event.ok:
                return "ok", f"nitidezza {score:.0f} ≥ {thr:.0f}"
            return "warn", f"nitidezza {score:.0f} < {thr:.0f}"
        if event.step == events.STEP_SPLIT:
            return "ok", f"{event.info.get('pages', 2)} pagine"
        if event.step == events.STEP_ENHANCE:
            return "ok", ""
        if event.step == events.STEP_DONE:
            return "active", ""  # l'esito vero arriva con finish()
        return ("ok" if event.ok else "warn"), ""

    def _apply_finish(self, event) -> None:
        message = event.info.get("message", "")
        done = self._cards[events.STEP_DONE]
        if event.ok:
            done.set_state("ok", message)
        else:
            # Scarto per mosso: evidenzia il controllo nitidezza come fallito.
            sharp_card = self._cards[events.STEP_SHARPNESS]
            sharp_card.set_state("failed", sharp_card.detail)
            done.set_state("failed", message)

        gen = self._generation
        QTimer.singleShot(_IDLE_AFTER_MS, lambda: self._idle_if_current(gen))

    def _idle_if_current(self, generation: int) -> None:
        # Non azzerare se nel frattempo e' partita una nuova sequenza.
        if generation == self._generation and not self._queue:
            self.reset()
