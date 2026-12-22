"""Hybrid retrieval combining vector similarity and lexical matching with RRF + RBAC."""

from collections.abc import Sequence
from dataclasses import dataclass
import math
import re
import unicodedata

from app.core.security import AuthenticatedUser, can_access_document

_TOKEN_RE = re.compile(r"\w+", flags=re.UNICODE)
_STOPWORDS: frozenset[str] = frozenset(
    {
        "của",
        "và",
        "là",
        "các",
        "cho",
        "tại",
        "trong",
        "khi",
        "có",
        "được",
        "về",
        "bao",
        "nhiêu",
        "nào",
        "gì",
        "thế",
        "mấy",
        "hay",
        "hoặc",
        "với",
        "từ",
        "đến",
        "này",
        "đó",
        "những",
        "một",
        "the",
        "and",
        "for",
        "with",
        "that",
        "this",
    }
)


@dataclass(frozen=True)
class EvidenceCandidate:
    """Authorized-checkable chunk candidate prior to ranking."""

    evidence_id: str
    tenant_id: str
    document_id: str
    source_file: str
    chunk_index: int
    content: str
    start_position: int
    end_position: int
    classification: str = "internal"
    department: str | None = None
    embedding: tuple[float, ...] | None = None
    grants: tuple[tuple[str, str, str], ...] = ()
    document_version_id: str | None = None


@dataclass(frozen=True)
class RetrievedEvidence:
    """Ranked evidence chunk returned after tenant/RBAC filtering and RRF fusion."""

    candidate: EvidenceCandidate
    vector_score: float
    lexical_score: float
    rrf_score: float
    rank: int


def strip_vietnamese_accents(text: str) -> str:
    """Fold Vietnamese diacritics (including đ/Đ) to ASCII-friendly lowercase for accent-tolerant search."""
    replaced = text.replace("đ", "d").replace("Đ", "D")
    nfd = unicodedata.normalize("NFD", replaced)
    stripped = "".join(ch for ch in nfd if unicodedata.category(ch) != "Mn")
    return unicodedata.normalize("NFC", stripped).lower()


_CJK_RUN_RE = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff]+")


def _tokenize_vi(text: str, *, fold_accents: bool = False) -> set[str]:
    """Tokenize Vietnamese/English words plus CJK bigrams for Japanese/multilingual specs (JA-EN-VI)."""
    normalized = strip_vietnamese_accents(text) if fold_accents else unicodedata.normalize("NFC", text).lower()
    tokens = {
        tok
        for tok in _TOKEN_RE.findall(normalized)
        if len(tok) >= 2 and tok not in _STOPWORDS
    }
    # Add overlapping CJK 2-grams so Japanese compound terms (e.g. 画面仕様書, ログイン画面) match reliably
    for run in _CJK_RUN_RE.findall(normalized):
        if len(run) == 1:
            tokens.add(run)
        else:
            for i in range(len(run) - 1):
                tokens.add(run[i : i + 2])
    return tokens


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Compute cosine similarity in [-1.0, 1.0], returning 0.0 for zero vectors."""
    if len(vec_a) != len(vec_b):
        raise ValueError(f"Vector dimension mismatch: {len(vec_a)} != {len(vec_b)}")
    if not vec_a:
        return 0.0

    dot = sum(a * b for a, b in zip(vec_a, vec_b))
    norm_a = math.sqrt(sum(a * a for a in vec_a))
    norm_b = math.sqrt(sum(b * b for b in vec_b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


def lexical_overlap_score(query: str, content: str) -> float:
    """Compute normalized token overlap score in [0.0, 1.0] (exact Vietnamese NFC + accent-folded fallback)."""
    exact_q = _tokenize_vi(query, fold_accents=False)
    folded_q = _tokenize_vi(query, fold_accents=True)
    if not exact_q and not folded_q:
        return 0.0

    exact_c = _tokenize_vi(content, fold_accents=False)
    folded_c = _tokenize_vi(content, fold_accents=True)
    if not exact_c and not folded_c:
        return 0.0

    exact_score = (len(exact_q & exact_c) / len(exact_q)) if exact_q else 0.0
    # Only apply full accent-folding boost when the query itself is unaccented (exact_q == folded_q).
    if exact_q == folded_q:
        folded_score = (len(folded_q & folded_c) / len(folded_q)) if folded_q else 0.0
        return max(exact_score, round(folded_score * 0.85, 6))
    return exact_score


def fuse_rankings_rrf(
    vector_ranked_ids: Sequence[str],
    lexical_ranked_ids: Sequence[str],
    *,
    rrf_k: int = 60,
    dense_weight: float = 0.70,
    lexical_weight: float = 0.30,
) -> dict[str, float]:
    """Fuse vector and lexical ranked lists using Weighted Reciprocal Rank Fusion (RRF).

    Prioritizes dense semantic similarity (default 0.70 vs 0.30) to prevent weak BM25/FTS scores
    from dragging down Recall@5 on complex Vietnamese legal and enterprise documents.
    """
    if rrf_k <= 0:
        raise ValueError("rrf_k must be > 0.")

    # When only one modality has hits, preserve full 1.0 weight for clean scoring
    eff_dense = dense_weight if lexical_ranked_ids else 1.0
    eff_lex = lexical_weight if vector_ranked_ids else 1.0

    scores: dict[str, float] = {}
    for rank_idx, doc_id in enumerate(vector_ranked_ids, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + (eff_dense / (rrf_k + rank_idx))
    for rank_idx, doc_id in enumerate(lexical_ranked_ids, start=1):
        scores[doc_id] = scores.get(doc_id, 0.0) + (eff_lex / (rrf_k + rank_idx))
    return scores


def retrieve_authorized_hybrid(
    *,
    user: AuthenticatedUser,
    query: str,
    candidates: Sequence[EvidenceCandidate],
    query_embedding: Sequence[float] | None = None,
    top_k: int = 5,
    min_lexical_score: float = 0.0,
    min_vector_score: float = 0.0,
    rrf_k: int = 60,
    classification_filter: str | None = None,
    department_filter: str | None = None,
    source_file_filter: str | None = None,
) -> list[RetrievedEvidence]:
    """Filter strictly by tenant/RBAC + metadata BEFORE scoring and fuse vector + lexical ranks."""
    if top_k <= 0:
        raise ValueError("top_k must be > 0.")
    if not query.strip():
        return []

    norm_cls = classification_filter.strip().lower() if classification_filter else None
    norm_dept = department_filter.strip().lower() if department_filter else None
    norm_src = source_file_filter.strip() if source_file_filter else None

    # Security rule: enforce tenant isolation, RBAC, and metadata filters BEFORE any scoring or top-k selection.
    authorized = [
        item
        for item in candidates
        if can_access_document(
            user,
            document_tenant_id=item.tenant_id,
            document_classification=item.classification,
            document_department=item.department,
            grants=item.grants,
            required_permission="read",
        )
        and (norm_cls is None or item.classification.lower() == norm_cls)
        and (norm_dept is None or (item.department or "").lower() == norm_dept)
        and (norm_src is None or item.source_file == norm_src)
    ]
    if not authorized:
        return []

    scored_map: dict[str, tuple[EvidenceCandidate, float, float]] = {}
    for item in authorized:
        lex_score = lexical_overlap_score(query, item.content)
        vec_score = (
            cosine_similarity(query_embedding, item.embedding)
            if (query_embedding is not None and item.embedding is not None)
            else 0.0
        )
        scored_map[item.evidence_id] = (item, vec_score, lex_score)

    vector_ranked = [
        eid
        for eid, (_cand, vec_score, _lex) in sorted(
            scored_map.items(),
            key=lambda kv: (-kv[1][1], kv[0]),
        )
        if query_embedding is not None and vec_score > min_vector_score
    ]
    lexical_ranked = [
        eid
        for eid, (_cand, _vec, lex_score) in sorted(
            scored_map.items(),
            key=lambda kv: (-kv[1][2], kv[0]),
        )
        if lex_score > min_lexical_score
    ]

    if not vector_ranked and not lexical_ranked:
        return []

    rrf_scores = fuse_rankings_rrf(vector_ranked, lexical_ranked, rrf_k=rrf_k)
    ordered = sorted(
        rrf_scores.items(),
        key=lambda kv: (-kv[1], -scored_map[kv[0]][1], -scored_map[kv[0]][2], kv[0]),
    )[:top_k]

    results: list[RetrievedEvidence] = []
    for rank_idx, (eid, rrf_score) in enumerate(ordered, start=1):
        cand, vec_score, lex_score = scored_map[eid]
        results.append(
            RetrievedEvidence(
                candidate=cand,
                vector_score=round(vec_score, 6),
                lexical_score=round(lex_score, 6),
                rrf_score=round(rrf_score, 6),
                rank=rank_idx,
            )
        )
    return results


def resolve_server_acl_principals(
    user: AuthenticatedUser,
    *,
    extra_groups: Sequence[str] = (),
) -> tuple[str, ...]:
    """Compute server-side Early-Binding ACL principals (Fail-Closed per OWASP AISVS).

    Never trusts client-supplied ACL filters. Rejects empty tenant or empty principal sets.
    """
    from app.core.exceptions import AuthorizationError

    tid = (user.tenant_id or "").strip()
    uid = (user.user_id or "").strip()
    if not tid or not uid:
        raise AuthorizationError("Fail-Closed ACL violation: missing authenticated tenant_id or user_id.")
    principals: list[str] = [f"user:{uid}", f"tenant:{tid}"]
    if user.role:
        principals.append(f"role:{user.role.strip().lower()}")
    if user.department:
        principals.append(f"dept:{user.department.strip().lower()}")
    for tag in getattr(user, "project_tags", ()) or ():
        clean = str(tag).strip().lower()
        if clean:
            principals.append(f"project:{clean}")
    for grp in extra_groups:
        clean = str(grp).strip()
        if clean:
            principals.append(clean if ":" in clean else f"group:{clean}")
    return tuple(sorted(set(principals)))


def build_pgvector_hybrid_sql(
    *,
    use_halfvec: bool = False,
    embedding_dim: int = 768,
    use_early_binding_acl: bool = False,
) -> str:
    """Return parameterized PostgreSQL + pgvector (float32 or halfvec) + FTS (tsvector/GIN) + pg_trgm hybrid search SQL.

    When `use_early_binding_acl=True`, injects `dc.acl_principals && CAST(:acl_principals AS text[])`
    (backed by GIN index from migration 0013) BEFORE index ranking in both Vector and FTS branches
    to prevent existence leakage and late-binding starvation.
    """
    vec_col = f"CAST(dc.embedding AS halfvec({embedding_dim}))" if use_halfvec else "dc.embedding"
    vec_param = f"CAST(:query_embedding AS halfvec({embedding_dim}))" if use_halfvec else "CAST(:query_embedding AS vector)"
    acl_clause = (
        "\n          AND dc.acl_principals && CAST(:acl_principals AS text[])"
        if use_early_binding_acl
        else ""
    )
    return f"""
    WITH vector_hits AS (
        SELECT
            dc.id AS chunk_id,
            dc.document_id,
            d.source_file,
            dc.chunk_index,
            dc.content,
            dc.start_position,
            dc.end_position,
            (1 - ({vec_col} <=> {vec_param})) AS vector_score,
            ROW_NUMBER() OVER (ORDER BY {vec_col} <=> {vec_param} ASC) AS v_rank
        FROM document_chunks dc
        JOIN documents d ON d.id = dc.document_id
        WHERE dc.tenant_id = :tenant_id
          AND d.tenant_id = :tenant_id
          AND d.deleted_at IS NULL
          AND dc.embedding IS NOT NULL
          AND d.id = ANY(:allowed_document_ids){acl_clause}
          AND (CAST(:classification_filter AS text) IS NULL OR d.classification = CAST(:classification_filter AS text))
          AND (CAST(:department_filter AS text) IS NULL OR d.department = CAST(:department_filter AS text))
        ORDER BY {vec_col} <=> {vec_param} ASC
        LIMIT :candidate_limit
    ),
    fts_hits AS (
        SELECT
            dc.id AS chunk_id,
            dc.document_id,
            d.source_file,
            dc.chunk_index,
            dc.content,
            dc.start_position,
            dc.end_position,
            GREATEST(
                ts_rank_cd(to_tsvector('simple', coalesce(dc.content, '')), plainto_tsquery('simple', :query_text)),
                similarity(dc.content, :query_text)
            ) AS lexical_score,
            ROW_NUMBER() OVER (
                ORDER BY GREATEST(
                    ts_rank_cd(to_tsvector('simple', coalesce(dc.content, '')), plainto_tsquery('simple', :query_text)),
                    similarity(dc.content, :query_text)
                ) DESC
            ) AS l_rank
        FROM document_chunks dc
        JOIN documents d ON d.id = dc.document_id
        WHERE dc.tenant_id = :tenant_id
          AND d.tenant_id = :tenant_id
          AND d.deleted_at IS NULL
          AND d.id = ANY(:allowed_document_ids){acl_clause}
          AND (CAST(:classification_filter AS text) IS NULL OR d.classification = CAST(:classification_filter AS text))
          AND (CAST(:department_filter AS text) IS NULL OR d.department = CAST(:department_filter AS text))
          AND (
              to_tsvector('simple', coalesce(dc.content, '')) @@ plainto_tsquery('simple', :query_text)
              OR similarity(dc.content, :query_text) > 0
          )
        ORDER BY lexical_score DESC
        LIMIT :candidate_limit
    )
    SELECT
        COALESCE(v.chunk_id, l.chunk_id) AS chunk_id,
        COALESCE(v.document_id, l.document_id) AS document_id,
        COALESCE(v.source_file, l.source_file) AS source_file,
        COALESCE(v.chunk_index, l.chunk_index) AS chunk_index,
        COALESCE(v.content, l.content) AS content,
        COALESCE(v.start_position, l.start_position) AS start_position,
        COALESCE(v.end_position, l.end_position) AS end_position,
        COALESCE(v.vector_score, 0.0) AS vector_score,
        COALESCE(l.lexical_score, 0.0) AS lexical_score,
        COALESCE(0.70 / (:rrf_k + v.v_rank), 0.0)
          + COALESCE(0.30 / (:rrf_k + l.l_rank), 0.0) AS rrf_score
    FROM vector_hits v
    FULL OUTER JOIN fts_hits l ON v.chunk_id = l.chunk_id
    ORDER BY rrf_score DESC
    LIMIT :top_k;
    """.strip()
