# Developer Guide

## 1. Thiết lập Môi trường Phát triển
```powershell
Copy-Item .env.example .env
pip install -r requirements.txt
python -m pytest -q
```
- **Lưu ý quy tắc:** Không commit `.env`; không sửa các file hồ sơ lịch sử Tuần 1–2 (`reports/week_01/`, `reports/week_02/`, `docs/week1_*`, `docs/week2/`).

## 2. Quy trình Database & Kiểm thử Chuẩn
- Kiểm tra SQL migration offline: `python -m alembic upgrade head --sql`
- Áp dụng migration lên PostgreSQL: `python -m alembic upgrade head`
- Kiểm tra cô lập RLS thực tế: `python scripts/verify_rls_isolation.py`
- Kiểm tra Hygiene + Regression Gate: `python scripts/verify_production_readiness.py`
- Mở rộng Provider mới: implement `EmbeddingProvider` hoặc `LLMProvider` trong `app/ai/ollama_client.py` và đăng ký qua `app/ai/factory.py`.
