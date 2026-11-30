#!/usr/bin/env bash
# Instala dependências e baixa o MovieLens. Uso: ./scripts/setup.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements-dev.txt
python -m scripts.download_data || echo "Download falhou: a API usará data/sample."
echo "Pronto! Rode ./scripts/run.sh"
