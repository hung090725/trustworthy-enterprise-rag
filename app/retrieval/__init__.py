"""Hybrid retrieval (pgvector + lexical/trigram RRF) with tenant and RBAC enforcement."""

from app.retrieval.hybrid import (
    EvidenceCandidate,
    RetrievedEvidence,
    build_pgvector_hybrid_sql,
    cosine_similarity,
    fuse_rankings_rrf,
    lexical_overlap_score,
    retrieve_authorized_hybrid,
)
from app.retrieval.reranker import LexicalPhraseReranker

__all__ = [
    "EvidenceCandidate",
    "LexicalPhraseReranker",
    "RetrievedEvidence",
    "build_pgvector_hybrid_sql",
    "cosine_similarity",
    "fuse_rankings_rrf",
    "lexical_overlap_score",
    "retrieve_authorized_hybrid",
]
