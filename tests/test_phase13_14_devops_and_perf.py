"""Phase 13 (DevOps & Environment Isolation) and Phase 14 (Performance & Cost Optimization) tests."""

from pathlib import Path

import pytest

from app.core.config import _validate_settings
from app.rag.evidence_first import trim_evidence_to_token_budget
from app.retrieval.hybrid import EvidenceCandidate

_ROOT = Path(__file__).resolve().parent.parent


class TestPhase13DevOpsAndEnvironments:
    """Validates 4-environment separation, Docker security, and CI scanning configuration."""

    def test_staging_and_production_reject_disabled_auth(self) -> None:
        for env_name in ("staging", "production"):
            with pytest.raises(ValueError, match="AUTH_ENABLED must be true"):
                _validate_settings(500, 100, 1024, app_env=env_name, auth_enabled=False)

        with pytest.raises(ValueError, match="APP_ENV"):
            _validate_settings(500, 100, 1024, app_env="invalid_env")

        # Valid production settings pass
        _validate_settings(
            500,
            100,
            1024,
            app_env="production",
            auth_enabled=True,
            jwt_secret_key="x" * 32,
        )

    def test_dockerfile_dockerignore_and_ci_security_hygiene(self) -> None:
        dockerfile = (_ROOT / "Dockerfile").read_text(encoding="utf-8")
        assert "USER app" in dockerfile or "USER 10001:10001" in dockerfile
        assert "HEALTHCHECK" in dockerfile
        assert "--reload" not in dockerfile

        dockerignore = (_ROOT / ".dockerignore").read_text(encoding="utf-8")
        assert ".env" in dockerignore

        compose = (_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        assert "pgvector/pgvector:0.8.0-pg16" in compose
        assert "alembic" in compose
        assert "postgres_data:" in compose

        ci = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "pytest" in ci
        assert "pip-audit" in ci
        assert "|| true" not in ci
        assert "trivy-action" in ci
        assert 'exit-code: "1"' in ci
        assert (_ROOT / ".trivyignore").exists()

    def test_cors_allows_delete_preflight_when_configured(self, monkeypatch: pytest.MonkeyPatch) -> None:
        from fastapi.testclient import TestClient
        from main import create_app

        monkeypatch.setenv("ALLOWED_ORIGINS", "https://portal.abc.example")
        client = TestClient(create_app())
        pre = client.options(
            "/api/v1/ingestion/documents/00000000-0000-0000-0000-000000000001",
            headers={
                "Origin": "https://portal.abc.example",
                "Access-Control-Request-Method": "DELETE",
            },
        )
        assert pre.status_code == 200
        assert "DELETE" in pre.headers.get("access-control-allow-methods", "")


class TestPhase14PerformanceAndCost:
    """Validates token budget trimming and API+infra embedding cost modeling."""

    def test_embedding_cost_separates_api_and_infra_by_workload(self) -> None:
        from app.ai.embedding_service import EmbeddingService

        class _StubEmb:
            def embed(self, texts):
                return [[0.1] * 4 for _ in texts]

        # Gemini batch_ingestion vs online_query
        svc_online = EmbeddingService(_StubEmb(), model_name="gemini-embedding-001", expected_dimension=4, workload_type="online_query")
        svc_batch = EmbeddingService(_StubEmb(), model_name="gemini-embedding-001", expected_dimension=4, workload_type="batch_ingestion")
        r1 = svc_online.embed_with_metadata(["hello world test"])
        r2 = svc_batch.embed_with_metadata(["hello world test"])
        assert r1.api_cost_usd > r2.api_cost_usd
        assert r1.infra_cost_usd > 0
        assert r1.estimated_cost_usd == pytest.approx(r1.api_cost_usd + r1.infra_cost_usd)

        # Ollama local model has api_cost_usd == 0.0 but infra_cost_usd > 0
        svc_ollama = EmbeddingService(_StubEmb(), model_name="nomic-embed-text", expected_dimension=4)
        r_ol = svc_ollama.embed_with_metadata(["hello world test"])
        assert r_ol.api_cost_usd == 0.0
        assert r_ol.infra_cost_usd > 0.0
        assert r_ol.estimated_cost_usd > 0.0

    def test_trim_evidence_to_token_budget_bounds_context(self) -> None:
        chunks = [
            EvidenceCandidate(
                evidence_id=f"ev-{i}",
                tenant_id="t1",
                document_id="d1",
                source_file="doc.txt",
                chunk_index=i,
                content="Từ khóa nội dung chính sách doanh nghiệp " * 15,  # ~600 chars -> ~150 tokens
                start_position=0,
                end_position=600,
            )
            for i in range(6)
        ]
        bounded = trim_evidence_to_token_budget(chunks, max_context_tokens=350)
        assert 1 <= len(bounded) < len(chunks)
        assert bounded[0].evidence_id == "ev-0"
