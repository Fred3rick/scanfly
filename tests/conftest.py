"""Configurazione test: Qt in modalita' headless (offscreen)."""
import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
