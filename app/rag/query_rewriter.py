"""Conversational Query Rewriting for multi-turn RAG without losing retrieval precision."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
import re

from app.ai.ollama_client import LLMProvider

_FOLLOWUP_PATTERNS: tuple[re.Pattern[str], ...] = (
    re.compile(r"^(?:còn|vậy|thế|nhưng|ngoài ra|thêm)\b", re.IGNORECASE),
    re.compile(r"\b(?:thì sao|như thế nào|bao nhiêu ngày|ở đâu|khi nào|ai chịu trách nhiệm)\s*\??$", re.IGNORECASE),
    re.compile(r"\b(?:nó|chúng|điều này|điều đó|cái đó|quy định đó|chính sách đó|mục trên)\b", re.IGNORECASE),
    re.compile(r"^(?:what about|how about|and|what if|it|they|that)\b", re.IGNORECASE),
)

_REWRITE_SYSTEM = (
    "Rewrite the follow-up user question into a single standalone search query in the same language "
    "using the conversation history. Preserve all entity names, company names, and constraints. "
    "Return ONLY the rewritten question text, no explanation."
)


@dataclass(frozen=True)
class ConversationTurn:
    role: str
    content: str


def needs_context_rewrite(question: str) -> bool:
    """Return True if the question looks like an ambiguous follow-up needing prior turn context."""
    clean = " ".join(question.strip().split())
    if not clean:
        return False
    if len(clean.split()) <= 6:
        return True
    return any(p.search(clean) for p in _FOLLOWUP_PATTERNS)


def _deterministic_rewrite(question: str, history: Sequence[ConversationTurn]) -> str:
    last_user = next((t.content.strip() for t in reversed(history) if t.role == "user" and t.content.strip()), "")
    if not last_user:
        return question.strip()
    topic = last_user.rstrip("?.,! ")
    if len(topic) > 120:
        topic = topic[:120].rsplit(" ", 1)[0]
    return f"{question.strip()} (Ngữ cảnh từ câu hỏi trước: {topic})"


def rewrite_conversational_query(
    question: str,
    history: Sequence[ConversationTurn],
    *,
    llm: LLMProvider | None = None,
) -> str:
    """Rewrite a follow-up question into a standalone query using recent conversation turns."""
    clean_q = " ".join(question.strip().split())
    if not clean_q or not history or not needs_context_rewrite(clean_q):
        return clean_q

    recent = list(history)[-6:]
    if llm is not None:
        dialogue = "\n".join(
            f"{'User' if t.role == 'user' else 'Assistant'}: {t.content.strip()[:280]}"
            for t in recent
            if t.content.strip()
        )
        prompt = f"Conversation history:\n{dialogue}\n\nFollow-up question: {clean_q}\nStandalone query:"
        try:
            rewritten = llm.generate(prompt, system=_REWRITE_SYSTEM, temperature=0.0, json_mode=False).strip()
            rewritten = rewritten.strip('"').strip("'").splitlines()[0].strip()
            if rewritten and len(rewritten) >= 4:
                return rewritten
        except Exception:
            pass
    return _deterministic_rewrite(clean_q, recent)
