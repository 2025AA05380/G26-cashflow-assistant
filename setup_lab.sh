#!/usr/bin/env bash
# Rebuild the environment in a fresh Prayogshala pod (the pod is wiped on stop).
# Run it from a NOTEBOOK cell (!bash setup_lab.sh) so the session heartbeat stays alive.
# Usage: bash setup_lab.sh [--with-llm]
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p logs
START=$(date +%s)

echo "== python deps =="
python -m pip install -q -r requirements.txt
python --version | tee logs/env.txt
pip freeze >> logs/env.txt

echo "== data =="
python data/seed.py
PYTHONPATH=src python -m cashflow.store.init_db   # idempotent (M3)

if [[ "${1:-}" == "--with-llm" ]]; then
  echo "== ollama (user-space install, no root needed) =="
  if ! command -v ollama >/dev/null 2>&1; then
    mkdir -p "$HOME/.local"
    # VERIFY IN DRY RUN: archive name/format can change between Ollama releases.
    curl -fsSL https://ollama.com/download/ollama-linux-amd64.tgz -o /tmp/ollama.tgz
    tar -C "$HOME/.local" -xzf /tmp/ollama.tgz
    export PATH="$HOME/.local/bin:$PATH"
  fi
  ollama --version | tee -a logs/env.txt
  echo "Start the server from the notebook (see notebooks/lab_launch.ipynb), then pull the model there."
fi

echo "== tests (rules mode, no LLM needed) =="
LLM_MODE=rules python -m pytest -q | tee logs/pytest_setup.txt
echo "setup took $(( $(date +%s) - START ))s" | tee -a logs/env.txt
