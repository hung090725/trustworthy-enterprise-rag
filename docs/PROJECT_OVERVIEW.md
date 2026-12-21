# Project Overview

**Tên dự án:** Trustworthy Enterprise Knowledge AI Platform (*Nền tảng AI tri thức doanh nghiệp có kiểm chứng, bảo mật và đánh giá chất lượng*)  
**Kiến trúc:** Modular Monolith (`Python 3.11+`, `FastAPI`, `SQLAlchemy 2.x`, `Alembic`, `PostgreSQL 16 + pgvector 768d`, `Gemini API` / `Ollama`).

## Mục tiêu & Giá trị Cốt lõi
1. **Cô lập đa tenant & Bảo mật nhiều lớp:** RBAC + Document ACL + PostgreSQL `FORCE ROW LEVEL SECURITY` trên 22 bảng dưới role `rag_app_user` (`NOBYPASSRLS`).
2. **Evidence-First Answering:** Truy xuất kết hợp `pgvector` + PostgreSQL FTS + RRF, sau đó buộc LLM trích xuất claim nguyên tử gắn `evidence_id` và `quote` nguyên văn; backend kiểm chứng từng claim trước khi trả lời và chủ động từ chối (`insufficient_evidence`) khi thiếu bằng chứng.
3. **Đo lường định lượng:** 29 chỉ số Retrieval, Answer, Performance và Security (`app/evaluation/engine.py`) cùng Regression Gate tự động.
