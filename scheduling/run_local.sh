#!/bin/bash
# Genera el episodio del día en este Mac (lo usa launchd; también puedes lanzarlo a mano).
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p logs
source .venv/bin/activate
python main.py >> "logs/$(date +%Y-%m).log" 2>&1
