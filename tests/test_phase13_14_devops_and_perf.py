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
        assert "USER app" in dockerfile
        assert "HEALTHCHECK" in dockerfile
        assert "--reload" not in dockerfile

        dockerignore = (_ROOT / ".dockerignore").read_text(encoding="utf-8")
        assert ".env" in dockerignore

        compose = (_ROOT / "docker-compose.yml").read_text(encoding="utf-8")
        assert "pgvector/pgvector:pg16" in compose
        assert "alembic" in compose
        assert "postgres_data:" in compose

        ci = (_ROOT / ".github" / "workflows" / "ci.yml").read_text(encoding="utf-8")
        assert "pytest" in ci
        assert "pip-audit" in ci
        assert "trivy-action" in ci


class TestPhase14PerformanceAndCost:
    """Validates token budget trimming preserves top-ranked chunks without exceeding budget."""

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
