"""Evidence-first Answering and backend citation verification engine."""

from collections.abc import Sequence
from dataclasses import dataclass
import json
import re
import unicodedata

from app.ai.ollama_client import LLMProvider
from app.retrieval.hybrid import EvidenceCandidate

_SYSTEM_PROMPT = (
    "You are an enterprise knowledge assistant operating in STRICT EVIDENCE-FIRST mode. "
    "Answer ONLY using the provided evidence blocks. "
    "Return valid JSON with key 'claims', a list of objects each containing: "
    "'statement' (one atomic factual sentence), 'evidence_id' (exact ID from context), "
    "and 'quote' (exact verbatim substring copied from that evidence block). "
    "If the evidence does not answer the question, return {\"claims\": []}."
)


@dataclass(frozen=True)
class ClaimDraft:
    """Atomic claim proposed by the LLM prior to backend verification."""

    statement: str
    evidence_id: str
    quote: str


@dataclass(frozen=True)
class CitationVerification:
    """Backend verification outcome for a single atomic claim."""

    statement: str
    evidence_id: str
    quote: str
    verified: bool
    reason: str
    source_file: str | None = None
    chunk_index: int | None = None
    start_position: int | None = None
    end_position: int | None = None


@dataclass(frozen=True)
class EvidenceFirstResult:
    """Final verified response separating supported claims from rejected claims."""

    question: str
    status: str  # "verified" | "partially_verified" | "insufficient_evidence"
    answer: str
    verification_ratio: float
    verified_claims: tuple[CitationVerification, ...]
    rejected_claims: tuple[CitationVerification, ...]


def _normalize_for_match(text: str) -> str:
    return re.sub(r"\s+", " ", unicodedata.normalize("NFC", text)).strip()


def _find_quote_span(content: str, quote: str) -> tuple[int, int] | None:
    """Return (local_start, local_end) inside content if quote is verifiably present."""
    clean_quote = quote.strip()
    if not clean_quote:
        return None

    # 1. Exact NFC match
    norm_content = unicodedata.normalize("NFC", content)
    norm_quote = unicodedata.normalize("NFC", clean_quote)
    idx = norm_content.find(norm_quote)
    if idx != -1:
        return idx, idx + len(norm_quote)

    # 2. Whitespace-flexible regex match (handles line breaks inside a copied quote)
    tokens = [re.escape(tok) for tok in _normalize_for_match(clean_quote).split(" ") if tok]
    if not tokens:
        return None
    pattern = r"\s+".join(tokens)
    match = re.search(pattern, norm_content)
    if match:
        return match.start(), match.end()
    return None


def build_evidence_first_prompt(question: str, evidence: Sequence[EvidenceCandidate]) -> str:
    """Format authorized evidence blocks with immutable IDs for grounded JSON output."""
    blocks = []
    for item in evidence:
        blocks.append(
            f"[EVIDENCE_ID={item.evidence_id} | SOURCE={item.source_file} | CHUNK={item.chunk_index}]\n"
            f"{item.content}"
        )
    context_text = "\n\n".join(blocks)
    return (
        f"QUESTION:\n{question.strip()}\n\n"
        f"AUTHORIZED EVIDENCE:\n{context_text}\n\n"
        "Respond strictly with JSON: {\"claims\": [{\"statement\": \"...\", \"evidence_id\": \"...\", \"quote\": \"...\"}]}"
    )


def parse_claim_drafts(raw_llm_output: str) -> list[ClaimDraft]:
    """Parse structured JSON claims emitted by the LLM safely."""
    text = raw_llm_output.strip()
    if text.startswith("```"):
        text = re.sub(r"^```(?:json)?\s*", "", text)
        text = re.sub(r"\s*```$", "", text)

    data = json.loads(text)
    if not isinstance(data, dict):
        raise ValueError("LLM output must be a JSON object.")

    raw_claims = data.get("claims", [])
    if not isinstance(raw_claims, list):
        raise ValueError("'claims' must be a list.")

    drafts: list[ClaimDraft] = []
    for item in raw_claims:
        if not isinstance(item, dict):
            continue
        statement = str(item.get("statement", "")).strip()
        evidence_id = str(item.get("evidence_id", "")).strip()
        quote = str(item.get("quote", "")).strip()
        if statement:
            drafts.append(ClaimDraft(statement=statement, evidence_id=evidence_id, quote=quote))
    return drafts


def verify_claims_against_evidence(
    claims: Sequence[ClaimDraft],
    evidence: Sequence[EvidenceCandidate],
) -> tuple[list[CitationVerification], list[CitationVerification]]:
    """Independently verify every LLM claim against the authorized evidence chunks."""
    evidence_map = {item.evidence_id: item for item in evidence}
    verified: list[CitationVerification] = []
    rejected: list[CitationVerification] = []

    for claim in claims:
        source_chunk = evidence_map.get(claim.evidence_id)
        if source_chunk is None:
            rejected.append(
                CitationVerification(
                    statement=claim.statement,
                    evidence_id=claim.evidence_id,
                    quote=claim.quote,
                    verified=False,
                    reason="cited_evidence_not_in_authorized_context",
                )
            )
            continue

        span = _find_quote_span(source_chunk.content, claim.quote)
        if span is None:
            rejected.append(
                CitationVerification(
                    statement=claim.statement,
                    evidence_id=claim.evidence_id,
                    quote=claim.quote,
                    verified=False,
                    reason="quote_not_found_in_source_chunk",
                    source_file=source_chunk.source_file,
                    chunk_index=source_chunk.chunk_index,
                )
            )
            continue

        local_start, local_end = span
        verified.append(
            CitationVerification(
                statement=claim.statement,
                evidence_id=claim.evidence_id,
                quote=claim.quote,
                verified=True,
                reason="verified_exact_substring",
                source_file=source_chunk.source_file,
                chunk_index=source_chunk.chunk_index,
                start_position=source_chunk.start_position + local_start,
                end_position=source_chunk.start_position + local_end,
            )
        )

    return verified, rejected


def _compose_result(
    question: str,
    verified: list[CitationVerification],
    rejected: list[CitationVerification],
) -> EvidenceFirstResult:
    total = len(verified) + len(rejected)
    if not verified:
        return EvidenceFirstResult(
            question=question,
            status="insufficient_evidence",
            answer="Không đủ bằng chứng đã kiểm chứng trong phạm vi tài liệu được cấp quyền để trả lời câu hỏi này.",
            verification_ratio=0.0,
            verified_claims=(),
            rejected_claims=tuple(rejected),
        )

    answer_lines = [
        f"{item.statement} [{item.source_file}#chunk-{item.chunk_index}]"
        for item in verified
    ]
    ratio = round(len(verified) / total, 4) if total > 0 else 0.0
    status = "verified" if not rejected else "partially_verified"
    return EvidenceFirstResult(
        question=question,
        status=status,
        answer="\n".join(answer_lines),
        verification_ratio=ratio,
        verified_claims=tuple(verified),
        rejected_claims=tuple(rejected),
    )


def answer_with_evidence_verification(
    *,
    question: str,
    evidence: Sequence[EvidenceCandidate],
    llm: LLMProvider,
) -> EvidenceFirstResult:
    """Run full Evidence-first pipeline: abstain if empty, generate JSON claims, verify citations."""
    if not question.strip():
        raise ValueError("Question must not be empty.")
    if not evidence:
        return _compose_result(question, [], [])

    prompt = build_evidence_first_prompt(question, evidence)
    raw_output = llm.generate(prompt, system=_SYSTEM_PROMPT, temperature=0.1, json_mode=True)
    drafts = parse_claim_drafts(raw_output)
    verified, rejected = verify_claims_against_evidence(drafts, evidence)
    return _compose_result(question, verified, rejected)
