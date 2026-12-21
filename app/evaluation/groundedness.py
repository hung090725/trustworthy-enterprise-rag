"""Multi-dimensional Groundedness & Answer Quality metrics (no single LLM-as-a-judge reliance)."""

from dataclasses import dataclass
import re
import unicodedata

from app.rag.evidence_first import EvidenceFirstResult

_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)


def _content_tokens(text: str) -> set[str]:
    norm = unicodedata.normalize("NFC", text).lower()
    return {tok for tok in _TOKEN_RE.findall(norm) if len(tok) >= 2}


@dataclass(frozen=True)
class GroundednessScores:
    """Five independent quantitative quality signals for an EvidenceFirstResult."""

    citation_correctness: float
    citation_completeness: float
    faithfulness: float
    answer_relevance: float
    answer_correctness: float


def evaluate_groundedness(
    result: EvidenceFirstResult,
    *,
    expected_answer_keywords: tuple[str, ...] = (),
) -> GroundednessScores:
    """Compute 5 deterministic groundedness/relevance metrics without relying on a single judge score."""
    total_claims = len(result.verified_claims) + len(result.rejected_claims)

    if total_claims == 0:
        # Clean abstention is faithful and complete when no claims are emitted.
        if result.status == "insufficient_evidence":
            return GroundednessScores(
                citation_correctness=1.0,
                citation_completeness=1.0,
                faithfulness=1.0,
                answer_relevance=0.0 if expected_answer_keywords else 1.0,
                answer_correctness=0.0 if expected_answer_keywords else 1.0,
            )
        return GroundednessScores(0.0, 0.0, 0.0, 0.0, 0.0)

    # 1. Citation correctness: proportion of emitted claims whose citation & verbatim quote verified.
    cit_correctness = len(result.verified_claims) / total_claims

    # 2. Citation completeness: proportion of verified claims with non-empty source_location & quote.
    complete_count = sum(
        1
        for c in result.verified_claims
        if c.quote.strip() and (c.source_file is not None) and (c.start_position is not None)
    )
    cit_completeness = (complete_count / total_claims) if total_claims > 0 else 0.0

    # 3. Faithfulness: ratio of supported (non-hallucinated) claims.
    faithfulness = cit_correctness

    # 4. Answer relevance: lexical coverage between question and verified answer statements.
    q_tokens = _content_tokens(result.question)
    a_tokens = _content_tokens(" ".join(c.statement for c in result.verified_claims))
    relevance = (len(q_tokens & a_tokens) / len(q_tokens)) if q_tokens else 0.0

    # 5. Answer correctness: combines faithfulness + keyword/reference alignment if provided.
    if expected_answer_keywords:
        ans_lower = unicodedata.normalize("NFC", result.answer).lower()
        kw_hits = sum(1 for kw in expected_answer_keywords if kw.lower() in ans_lower)
        kw_score = kw_hits / len(expected_answer_keywords)
        correctness = round(0.5 * faithfulness + 0.5 * kw_score, 4)
    else:
        correctness = round(0.7 * faithfulness + 0.3 * min(1.0, relevance), 4)

    return GroundednessScores(
        citation_correctness=round(cit_correctness, 4),
        citation_completeness=round(cit_completeness, 4),
        faithfulness=round(faithfulness, 4),
        answer_relevance=round(min(1.0, relevance), 4),
        answer_correctness=correctness,
    )
