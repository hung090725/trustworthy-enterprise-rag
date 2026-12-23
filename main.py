"""FastAPI application entry point for Document Ingestion & Chunking Module."""

from pathlib import Path
import logging
import os
import re
import time
import uuid

from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles

from app.api.admin_routes import router as admin_router
from app.api.auth_routes import router as auth_router
from app.api.routes import router as ingestion_router
from app.api.schemas import ErrorResponse, HealthResponse
from app.channels.routes import router as channels_router
from app.connectors.routes import router as connectors_router
from app.core.config import settings
from app.ecosystem.routes import router as ecosystem_router
from app.mcp.routes import router as mcp_router
from app.solutions.routes import router as solutions_router
from app.studio.routes import router as studio_router
from app.core.exceptions import DocumentIngestionError
from app.core.metrics import metrics_collector
from app.core.security import api_rate_limiter
from app.db.session import check_database_health
from app.rag.routes import router as rag_router
from app.rag.service import resolve_request_user
from app.core.security import AuthenticatedUser

logger = logging.getLogger(__name__)
_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")
_MAX_GLOBAL_REQUEST_BYTES = 10 * 1024 * 1024  # 10 MB hard ceiling


_RATE_LIMITED_PATHS: frozenset[str] = frozenset(
    {
        "/api/v1/rag/ask",
        "/api/v1/ingestion/upload",
        "/api/v1/ingestion/file",
        "/api/v1/ingestion/text",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/password-reset/request",
        "/api/v1/auth/password-reset/confirm",
    }
)


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Trustworthy Enterprise AI Knowledge Intelligence Platform — "
            "Evidence-first RAG, Multi-Tenant PostgreSQL RLS, and Quality Evaluation API."
        ),
    )

    allowed_origins = [
        o.strip() for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()
    ]
    if allowed_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=allowed_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "DELETE", "OPTIONS"],
            allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-API-Key", "Idempotency-Key", "traceparent"],
        )

    @application.middleware("http")
    async def add_security_and_correlation_headers(request: Request, call_next):
        content_len = request.headers.get("content-length")
        if content_len and content_len.isdigit() and int(content_len) > _MAX_GLOBAL_REQUEST_BYTES:
            return JSONResponse(
                status_code=413,
                content=ErrorResponse(
                    error_code="PAYLOAD_TOO_LARGE",
                    message="Request payload exceeds global size limit.",
                ).model_dump(),
            )

        if request.url.path in _RATE_LIMITED_PATHS:
            client_ip = request.client.host if request.client else "unknown"
            if not api_rate_limiter.allow(f"{client_ip}:{request.url.path}"):
                return JSONResponse(
                    status_code=429,
                    headers={"Retry-After": "60"},
                    content=ErrorResponse(
                        error_code="RATE_LIMIT_EXCEEDED",
                        message="Too many requests. Please retry after 60 seconds.",
                    ).model_dump(),
                )

        incoming_id = request.headers.get("X-Request-ID", "")
        request_id = incoming_id if _SAFE_REQUEST_ID_RE.match(incoming_id) else str(uuid.uuid4())
        incoming_corr = request.headers.get("X-Correlation-ID", "")
        correlation_id = incoming_corr if _SAFE_REQUEST_ID_RE.match(incoming_corr) else request_id
        request.state.request_id = request_id
        request.state.correlation_id = correlation_id

        t0 = time.perf_counter()
        response = await call_next(request)
        latency_ms = (time.perf_counter() - t0) * 1000.0
        metrics_collector.record_http(response.status_code, latency_ms)

        response.headers["X-Request-ID"] = request_id
        response.headers["X-Correlation-ID"] = correlation_id
        idem_key = request.headers.get("Idempotency-Key", "").strip()
        if idem_key and _SAFE_REQUEST_ID_RE.match(idem_key):
            response.headers["Idempotency-Key"] = idem_key
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(self), camera=(self)"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'"
        )
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @application.exception_handler(DocumentIngestionError)
    async def handle_ingestion_error(request: Request, exc: DocumentIngestionError) -> JSONResponse:
        metrics_collector.record_error_code(exc.error_code)
        body = ErrorResponse(
            error_code=exc.error_code,
            message=exc.message,
            type=f"https://trustworthy-rag.internal/errors/{exc.error_code.lower()}",
            title=exc.error_code,
            status=exc.status_code,
            instance=str(request.url.path),
        )
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        metrics_collector.record_error_code("VALIDATION_ERROR")
        sanitized_errors = [
            {"loc": list(err.get("loc", [])), "msg": err.get("msg", ""), "type": err.get("type", "")}
            for err in exc.errors()
        ]
        body = ErrorResponse(
            error_code="VALIDATION_ERROR",
            message="Invalid request payload or parameters.",
            detail=sanitized_errors,
            type="https://trustworthy-rag.internal/errors/validation_error",
            title="Validation Error",
            status=422,
            instance=str(request.url.path),
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @application.exception_handler(Exception)
    async def handle_unexpected_error(request: Request, exc: Exception) -> JSONResponse:
        metrics_collector.record_error_code("INTERNAL_SERVER_ERROR")
        request_id = getattr(request.state, "request_id", "unknown")
        logger.exception("Unhandled error [request_id=%s]: %s", request_id, type(exc).__name__)
        body = ErrorResponse(
            error_code="INTERNAL_SERVER_ERROR",
            message="An unexpected internal error occurred.",
            detail=f"request_id={request_id}",
            type="https://trustworthy-rag.internal/errors/internal_server_error",
            title="Internal Server Error",
            status=500,
            instance=str(request.url.path),
        )
        return JSONResponse(status_code=500, content=body.model_dump())

    @application.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check() -> HealthResponse:
        """Return service health and active module info."""
        return HealthResponse(
            status="ok",
            app_name=settings.app_name,
            version=settings.app_version,
            module="Document Ingestion & Chunking",
        )

    @application.get("/health/ready", tags=["Health"])
    def readiness_check() -> JSONResponse:
        """Return readiness status; staging/production strictly require reachable PostgreSQL + pgvector."""
        db_status = check_database_health()
        is_prod_like = settings.app_env in {"staging", "production"}
        db_ready = bool(db_status["configured"] and db_status["reachable"] and db_status["pgvector"])

        if is_prod_like:
            status_text = "ready" if db_ready else "not_ready"
            http_code = 200 if db_ready else 503
        elif not db_status["configured"]:
            status_text = "demo_ready"
            http_code = 200
        elif db_ready:
            status_text = "ready"
            http_code = 200
        else:
            status_text = "degraded"
            http_code = 503

        return JSONResponse(
            status_code=http_code,
            content={
                "status": status_text,
                "app_env": settings.app_env,
                "database": db_status,
                "auth_enabled": settings.auth_enabled,
            },
        )

    @application.get("/metrics", tags=["Observability"])
    def get_metrics(_user: AuthenticatedUser = Depends(resolve_request_user)) -> dict[str, object]:
        """Return in-process HTTP and RAG observability metrics."""
        return metrics_collector.snapshot()

    @application.get("/metrics/prometheus", tags=["Observability"], response_class=PlainTextResponse)
    def get_prometheus_metrics(_user: AuthenticatedUser = Depends(resolve_request_user)) -> PlainTextResponse:
        """Expose Prometheus-compatible text metrics matching all Grafana dashboard panels."""
        from app.observability.tracing import rag_tracer

        s = metrics_collector.snapshot()
        cost = s.get("cost_and_tokens", {})
        http_s = s.get("http", {})
        rag_s = s.get("rag", {})
        verified = int(rag_s.get("verified", 0))
        abstained = int(rag_s.get("insufficient_evidence", 0))
        avg_lat = float(http_s.get("avg_latency_ms", 0.0))
        lines = [
            f"rag_http_requests_total {http_s.get('total_requests', 0)}",
            f"rag_http_errors_total {http_s.get('error_responses', 0)}",
            f"rag_http_latency_ms_avg {avg_lat}",
            f"rag_embedding_calls_total {s['embedding']['calls_total']}",
            f"rag_llm_calls_total {s['llm']['calls_total']}",
            f"rag_verified_answers_total {verified}",
            f"rag_abstained_answers_total {abstained}",
            f"rag_answers_verified_total {verified}",
            f"rag_answers_abstained_total {abstained}",
            f"rag_semantic_cache_hit_ratio {float(rag_s.get('cache_hit_ratio', 0.0))}",
            f"rag_celery_queue_depth {int(s.get('celery_queue_depth', 0))}",
            f"rag_security_rls_blocks_total {int(s.get('security_rls_blocks_total', 0))}",
            f"rag_security_dlp_redactions_total {int(s.get('security_dlp_redactions_total', 0))}",
            f"rag_security_prompt_injection_blocks_total {int(s.get('security_prompt_injection_blocks_total', 0))}",
            f"rag_estimated_cost_usd_total {cost.get('estimated_cost_usd_total', 0.0)}",
        ]
        tracer_prom = rag_tracer.export_prometheus_metrics().strip()
        body = "\n".join(lines) + "\n" + (tracer_prom + "\n" if tracer_prom else "")
        return PlainTextResponse(body, media_type="text/plain; version=0.0.4")

    static_dir = Path(__file__).resolve().parent / "app" / "static"
    if static_dir.exists():
        application.mount("/static", StaticFiles(directory=str(static_dir)), name="static")

    @application.get("/", include_in_schema=False)
    def serve_demo_ui() -> FileResponse:
        """Serve the React + Tailwind + shadcn/ui production bundle when built, else fallback HTML."""
        shadcn_index = static_dir / "shadcn" / "index.html"
        if shadcn_index.exists():
            return FileResponse(shadcn_index)
        return FileResponse(static_dir / "index.html")

    @application.get("/legacy", include_in_schema=False)
    def serve_legacy_ui() -> FileResponse:
        """Serve the lightweight vanilla HTML fallback portal."""
        return FileResponse(static_dir / "index.html")

    application.include_router(auth_router)
    application.include_router(admin_router)
    application.include_router(ingestion_router)
    application.include_router(rag_router)
    application.include_router(connectors_router)
    application.include_router(channels_router)
    application.include_router(mcp_router)
    application.include_router(studio_router)
    application.include_router(solutions_router)
    application.include_router(ecosystem_router)
    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
