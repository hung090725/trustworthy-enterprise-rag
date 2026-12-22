# Air-Gapped ODC Deployment Bundle (Harbor + Offline Model Weights + Tiktoken Cache)

Tài liệu chuẩn bị gói triển khai **mạng kín 100% (Air-Gapped)** cho các dự án ODC Tài chính / Nhật Bản của FPT Software.

## 1. Danh sách Container Images cần đồng bộ vào Harbor nội bộ (`harbor.fpt-odc.internal/ai/`)
1. `trustworthy-rag:0.5.0` (built from hardened `Dockerfile`, UID `10001`, `readOnlyRootFilesystem: true`, signed via Cosign + CycloneDX 1.6 SBOM).
2. `pgvector/pgvector:0.8.0-pg17` (hoặc CloudNativePG operand image có sẵn `pgvector >= 0.8.0`, `halfvec`, `pg_trgm`).
3. `valkey/valkey:8.0-alpine` (Semantic Cache, Rate Limiter, Celery Broker).
4. `edoburu/pgbouncer:1.22.1` (`pool_mode = transaction`).
5. `minio/minio:RELEASE.2025-01-20T14-49-07Z` (Object Storage + WORM S3 Object Lock cho Audit Chain & pgBackRest).
6. `clamav/clamav:1.4` (Daemon `clamd` quét Fail-Closed mọi tệp tải lên).

## 2. Kho Trọng số Mô hình Đóng gói Ngoại tuyến (OSPO 100% Commercial-Safe)
- **Tầng 1 Parser**: IBM Docling (`MIT` + `Apache-2.0` / `CDLA-Permissive-2.0` weights).
- **Tầng 2 OCR**: `PaddleOCR-VL-1.6` + `PP-DocLayoutV3` (`Apache-2.0`), fallback `VietOCR ONNX` (`MIT`).
- **Embedding**: `BAAI/bge-m3` (`MIT`, 1024d `halfvec`) hoặc `Qwen/Qwen3-Embedding-0.6B` (`Apache-2.0`).
- **Reranker**: `BAAI/bge-reranker-v2-m3` (`MIT`).
- **Local LLM (Ollama / vLLM)**: `qwen3.5:4b` (3.3–4.0 GB RAM) / `qwen3.5:9b` (6.6–7.6 GB RAM) hoặc `gpt-oss-120b` MXFP4 trên 1x NVIDIA H100 80 GB.

## 3. Bộ đệm Ngoại tuyến `tiktoken` (Không kết nối Internet khi đếm token)
- Trong `Dockerfile`, biến môi trường `TIKTOKEN_CACHE_DIR=/app/.tiktoken_cache` đã được cấu hình sẵn.
- Trước khi đóng gói tar/OCI sang mạng ODC, nạp sẵn các tệp BPE (`cl100k_base.tiktoken`, `o200k_base.tiktoken`) vào `/app/.tiktoken_cache`.
