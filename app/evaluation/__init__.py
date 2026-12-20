"""Quantitative evaluation metrics and golden-dataset runner for Trustworthy RAG."""

from app.evaluation.metrics import (
    CaseEvaluationResult,
    EvaluationReport,
    GoldenQACase,
    abstention_accuracy,
    build_mock_corpus_candidates,
    citation_precision,
    evaluate_retrieval_and_abstention,
    load_golden_dataset,
    recall_at_k,
    reciprocal_rank,
)

__all__ = [
    "CaseEvaluationResult",
    "EvaluationReport",
    "GoldenQACase",
    "abstention_accuracy",
    "build_mock_corpus_candidates",
    "citation_precision",
    "evaluate_retrieval_and_abstention",
    "load_golden_dataset",
    "recall_at_k",
    "reciprocal_rank",
]
