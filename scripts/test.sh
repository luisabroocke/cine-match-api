#!/usr/bin/env bash
# Roda os testes unitários e de integração. Uso: ./scripts/test.sh
set -euo pipefail
cd "$(dirname "$0")/.."
[ -d .venv ] && source .venv/bin/activate
exec pytest -v
