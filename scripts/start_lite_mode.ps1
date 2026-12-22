# 1-Click Lite Mode Launcher (Windows PowerShell) — Zero-Cloud Local Ollama Qwen 3.5 (8-16 GB RAM)
param(
    [ValidateSet("qwen3.5:4b", "qwen3.5:9b")]
    [string]$Model = "qwen3.5:4b",
    [int]$Port = 8000
)

$ErrorActionPreference = "Stop"
Write-Host "=== Trustworthy Enterprise RAG — Lite Mode 1-Click ($Model) ===" -ForegroundColor Cyan

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    Write-Host "[!] Chua cai dat Ollama. Tai tai: https://ollama.com/download" -ForegroundColor Yellow
} else {
    Write-Host "[1/3] Kiem tra/tai model cuc bo $Model (Zero Cloud Egress)..." -ForegroundColor Green
    $env:OLLAMA_ORIGINS = "*"
    ollama pull $Model
}

$env:AI_PROVIDER = "ollama"
$env:OLLAMA_LLM_MODEL = $Model
$env:AUTH_ENABLED = "false"
$env:FF_PGVECTOR_ITERATIVE_SCAN = "true"
$env:FF_VIETNAMESE_PII_REDACTION = "true"

Write-Host "[2/3] Khoi chay nen tang tai http://127.0.0.1:$Port (Nhan Ctrl+C de dung)..." -ForegroundColor Green
python -m uvicorn main:app --host 127.0.0.1 --port $Port
