"""FastAPI application entry point for Document Ingestion & Chunking Module."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from app.api.routes import router as ingestion_router
from app.api.schemas import ErrorResponse, HealthResponse
from app.core.config import settings
from app.core.exceptions import DocumentIngestionError


def create_app() -> FastAPI:
    """Create and configure the FastAPI application instance."""
    application = FastAPI(
        title=settings.app_name,
        version=settings.app_version,
        description=(
            "Week 1 Module (Document Ingestion & Chunking) of the "
            "Trustworthy Enterprise AI Knowledge Intelligence Platform."
        ),
    )

    @application.exception_handler(DocumentIngestionError)
    async def handle_ingestion_error(_request: Request, exc: DocumentIngestionError) -> JSONResponse:
        body = ErrorResponse(error_code=exc.error_code, message=exc.message)
        return JSONResponse(status_code=exc.status_code, content=body.model_dump())

    @application.exception_handler(RequestValidationError)
    async def handle_validation_error(_request: Request, exc: RequestValidationError) -> JSONResponse:
        sanitized_errors = [
            {"loc": list(err.get("loc", [])), "msg": err.get("msg", ""), "type": err.get("type", "")}
            for err in exc.errors()
        ]
        body = ErrorResponse(
            error_code="VALIDATION_ERROR",
            message="Invalid request payload or parameters.",
            detail=sanitized_errors,
        )
        return JSONResponse(status_code=422, content=body.model_dump())

    @application.get("/health", response_model=HealthResponse, tags=["Health"])
    def health_check() -> HealthResponse:
        """Return service health and active module info."""
        return HealthResponse(
            status="ok",
            app_name=settings.app_name,
            version=settings.app_version,
            module="Document Ingestion & Chunking",
        )

    application.include_router(ingestion_router)
    return application


app = create_app()

if __name__ == "__main__":
    import uvicorn

    uvicorn.run("main:app", host="127.0.0.1", port=8000, reload=True)
