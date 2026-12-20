"""Evidence-first Answering & Citation Verification package."""

from app.rag.evidence_first import (
    CitationVerification,
    ClaimDraft,
    EvidenceFirstResult,
    answer_with_evidence_verification,
    build_evidence_first_prompt,
    verify_claims_against_evidence,
)

__all__ = [
    "CitationVerification",
    "ClaimDraft",
    "EvidenceFirstResult",
    "answer_with_evidence_verification",
    "build_evidence_first_prompt",
    "verify_claims_against_evidence",
]
