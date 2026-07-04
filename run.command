#!/bin/bash
# Avviatore per macOS: doppio clic per lanciare lo Scansionatore.
cd "$(dirname "$0")" || exit 1
exec ./.venv/bin/python -m app.main
