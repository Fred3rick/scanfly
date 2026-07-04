#!/bin/bash
# Costruisce il bundle portable Scanfly.app in dist/ (macOS).
set -e
cd "$(dirname "$0")/.."
./.venv/bin/pyinstaller --noconfirm --clean packaging/scanfly.spec
echo
echo "Fatto. App portable: dist/Scanfly.app"
echo "Puoi copiare la cartella dist/Scanfly.app dove vuoi e avviarla con doppio clic."
