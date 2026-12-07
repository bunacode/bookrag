#!/usr/bin/env bash
# Starts everything the question page needs: the Ollama server (unless one is already
# running) and the page itself on http://localhost:8765. Ctrl+C stops both.
#
#   scripts/serve.sh
#
# Set OLLAMA_MODELS first if your models live somewhere other than Ollama's default
# folder, e.g. OLLAMA_MODELS=/media/data/ollama/models scripts/serve.sh
set -euo pipefail
cd "$(dirname "$0")/.."

ollama_url=$(uv run python -c "from bookrag.config import load_settings; print(load_settings().ollama.url)")
if curl -sf "$ollama_url/api/version" > /dev/null; then
  echo "Ollama is already running at $ollama_url"
else
  echo "starting Ollama (log: data/ollama.log)"
  mkdir -p data
  ollama serve > data/ollama.log 2>&1 &
  ollama_pid=$!
  trap 'kill $ollama_pid 2>/dev/null' EXIT
  for _ in $(seq 30); do curl -sf "$ollama_url/api/version" > /dev/null && break; sleep 1; done
  curl -sf "$ollama_url/api/version" > /dev/null || { echo "Ollama did not start; see data/ollama.log"; exit 1; }
fi

uv run python scripts/ask_ui/server.py
