"""Tests for Phase 5 (Strict LLM Structured Output) and Phase 6 (Extended Evaluation Metadata)."""

from pathlib import Path

import pytest

from app.ai.ollama_client import LLMProvider
from app.evaluation.engine import load_enterprise_dataset, run_full_evaluation
from app.evaluation.metrics import build_mock_corpus_candidates
from app.rag.evidence_first import parse_claim_drafts


def test_parse_claim_drafts_rejects_malformed_missing_unexpected_and_truncated() -> None:
    # Missing 'claims' key
    with pytest.raises(ValueError, match="schema validation"):
        parse_claim_drafts('{"items": []}')

    # Unexpected extra field on root
    with pytest.raises(ValueError, match="schema validation"):
        parse_claim_drafts('{"claims": [], "unexpected": true}')

    # Missing required 'quote' field on claim item
    with pytest.raises(ValueError, match="schema validation"):
        parse_claim_drafts('{"claims": [{"statement": "A", "evidence_id": "e1"}]}')

    # Unexpected extra field on claim item
    with pytest.raises(ValueError, match="schema validation"):
        parse_claim_drafts('{"claims": [{"statement": "A", "evidence_id": "e1", "quote": "q", "extra": 1}]}')

    # Truncated JSON
    with pytest.raises(ValueError):
        parse_claim_drafts('{"claims": [{"statement": "A"')


def test_full_evaluation_records_version_metadata_and_abstention_rates() -> None:
    class DeterministicLLM(LLMProvider):
        llm_model = "deterministic-eval-llm-v1"

        def generate(self, prompt: str, *, system: str = "", temperature: float = 0.1, json_mode: bool = False) -> str:
            return '{"claims": []}'

    root = Path(__file__).resolve().parent.parent
    cases = load_enterprise_dataset(root / "data" / "eval" / "enterprise_eval_dataset.json")
    candidates = build_mock_corpus_candidates(root / "data" / "mock_documents", tenant_id="tenant-abc-demo")
    report = run_full_evaluation(
        cases=cases[:4],
        candidates=candidates,
        llm=DeterministicLLM(),
        dataset_name="enterprise_eval_dataset.json",
    )
    assert report.model_version == "deterministic-eval-llm-v1"
    assert report.prompt_version == "evidence-first-v1"
    assert report.retrieval_config["top_k"] == 3
    assert report.experiment_timestamp != ""
    assert 0.0 <= report.answer.unsupported_claim_rate <= 1.0
    assert 0.0 <= report.answer.correct_abstention_rate <= 1.0
    assert 0.0 <= report.answer.false_abstention_rate <= 1.0
    assert 0.0 <= report.answer.unsupported_answer_rate <= 1.0
