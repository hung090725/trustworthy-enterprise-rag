#!/usr/bin/env bash
# 1-Click Lite Mode Launcher (Linux/macOS) — Zero-Cloud Local Ollama Qwen 3.5 (8-16 GB RAM)
set -euo pipefail

MODEL="${1:-qwen3.5:4b}"
PORT="${2:-8000}"

echo "=== Trustworthy Enterprise RAG — Lite Mode 1-Click (${MODEL}) ==="
if command -v ollama >/dev/null 2>&1; then
  export OLLAMA_ORIGINS="*"
  ollama pull "${MODEL}"
else
  echo "[!] Ollama not installed yet. Install from https://ollama.com/download"
fi

export AI_PROVIDER="ollama"
export OLLAMA_LLM_MODEL="${MODEL}"
export AUTH_ENABLED="false"
export FF_PGVECTOR_ITERATIVE_SCAN="true"
export FF_VIETNAMESE_PII_REDACTION="true"

echo ">>> Starting platform at http://127.0.0.1:${PORT}"
exec python3 -m uvicorn main:app --host 127.0.0.1 --port "${PORT}"
