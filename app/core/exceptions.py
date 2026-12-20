"""Custom domain exceptions for the Document Ingestion & Chunking module."""


class DocumentIngestionError(Exception):
    """Base exception for all document ingestion errors."""

    error_code: str = "INGESTION_ERROR"
    status_code: int = 400

    def __init__(self, message: str, error_code: str | None = None, status_code: int | None = None) -> None:
        super().__init__(message)
        self.message = message
        if error_code is not None:
            self.error_code = error_code
        if status_code is not None:
            self.status_code = status_code


class DocumentNotFoundError(DocumentIngestionError):
    """Raised when the target document file does not exist."""

    error_code = "DOCUMENT_NOT_FOUND"
    status_code = 404


class EmptyDocumentError(DocumentIngestionError):
    """Raised when a document is empty or contains only whitespace."""

    error_code = "EMPTY_DOCUMENT"
    status_code = 400


class UnsupportedFormatError(DocumentIngestionError):
    """Raised when a document file extension is not supported."""

    error_code = "UNSUPPORTED_FORMAT"
    status_code = 415


class DocumentReadError(DocumentIngestionError):
    """Raised when reading or decoding a document fails."""

    error_code = "DOCUMENT_READ_ERROR"
    status_code = 400


class PayloadTooLargeError(DocumentReadError):
    """Raised when an uploaded file or inline payload exceeds the maximum allowed size."""

    error_code = "PAYLOAD_TOO_LARGE"
    status_code = 413


class InvalidChunkConfigError(DocumentIngestionError):
    """Raised when chunk_size or chunk_overlap configuration is invalid."""

    error_code = "INVALID_CHUNK_CONFIG"
    status_code = 422


class AccessDeniedPathError(DocumentIngestionError):
    """Raised when a requested file path escapes the allowed directory."""

    error_code = "ACCESS_DENIED_PATH"
    status_code = 403


class AuthenticationError(DocumentIngestionError):
    """Raised when authentication credentials or JWT tokens are missing or invalid."""

    error_code = "AUTHENTICATION_FAILED"
    status_code = 401


class AuthorizationError(DocumentIngestionError):
    """Raised when an authenticated principal lacks permission for a resource or tenant."""

    error_code = "FORBIDDEN"
    status_code = 403


class LLMUnavailableError(DocumentIngestionError):
    """Raised when the local LLM/embedding service (Ollama) cannot be reached."""

    error_code = "LLM_UNAVAILABLE"
    status_code = 503


class LLMOutputError(DocumentIngestionError):
    """Raised when the LLM returns output that cannot be parsed into structured claims."""

    error_code = "LLM_OUTPUT_INVALID"
    status_code = 502
