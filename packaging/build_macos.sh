#!/bin/bash
# Costruisce il bundle portable Scansionatore.app in dist/ (macOS).
set -e
cd "$(dirname "$0")/.."
./.venv/bin/pyinstaller --noconfirm --clean packaging/scansionatore.spec
echo
echo "Fatto. App portable: dist/Scansionatore.app"
echo "Puoi copiare la cartella dist/Scansionatore.app dove vuoi e avviarla con doppio clic."
