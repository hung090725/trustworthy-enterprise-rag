"""Hybrid GraphRAG: Tenant-isolated Entity-Relation Graph & Multi-hop Impact Traversal."""

from __future__ import annotations

from collections import Counter, deque
from collections.abc import Sequence
from dataclasses import dataclass
import re
import secrets
import threading

_DEPT_RE = re.compile(r"\b(?:khối|phòng|bộ phận|team|department)\s+(IT|HR|Sales|Finance|Legal|Nhân sự|Kỹ thuật|Kinh doanh|Tài chính|Pháp chế)\b", re.IGNORECASE)
_POLICY_RE = re.compile(r"\b(?:quy định|chính sách|quy chế|tiêu chuẩn)\s+([^.,;\n]{4,60})", re.IGNORECASE)
_PROCESS_RE = re.compile(r"\b(?:quy trình|thủ tục|runbook)\s+([^.,;\n]{4,60})", re.IGNORECASE)


@dataclass(frozen=True)
class GraphEdgeRecord:
    source_type: str
    source_name: str
    relation_type: str
    target_type: str
    target_name: str
    acl_principals: tuple[str, ...] = ()


class KnowledgeGraphStore:
    """Thread-safe multi-hop Knowledge Graph scoped strictly by tenant_id."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._adj: dict[str, dict[str, list[GraphEdgeRecord]]] = {}

    @staticmethod
    def _norm(name: str) -> str:
        return " ".join(name.strip().lower().split())

    def add_relation(
        self,
        *,
        tenant_id: str,
        source_type: str,
        source_name: str,
        relation_type: str,
        target_type: str,
        target_name: str,
        acl_principals: Sequence[str] = (),
    ) -> GraphEdgeRecord:
        rec = GraphEdgeRecord(
            source_type=source_type.strip().lower(),
            source_name=source_name.strip(),
            relation_type=relation_type.strip().lower(),
            target_type=target_type.strip().lower(),
            target_name=target_name.strip(),
            acl_principals=tuple(sorted({str(p).strip() for p in acl_principals if str(p).strip()})),
        )
        key = self._norm(rec.source_name)
        with self._lock:
            t_map = self._adj.setdefault(tenant_id, {})
            bucket = t_map.setdefault(key, [])
            if rec not in bucket:
                bucket.append(rec)
        return rec

    def extract_and_index_from_text(self, *, tenant_id: str, source_file: str, text: str) -> int:
        """Extract Policy -> Department -> Process relations from enterprise text."""
        depts = sorted({m.group(1).strip() for m in _DEPT_RE.finditer(text)})
        policies = sorted({m.group(0).strip() for m in _POLICY_RE.finditer(text)})
        processes = sorted({m.group(0).strip() for m in _PROCESS_RE.finditer(text)})

        added = 0
        root_policies = policies or [source_file]
        for pol in root_policies:
            for d in depts:
                self.add_relation(
                    tenant_id=tenant_id,
                    source_type="policy",
                    source_name=pol,
                    relation_type="applies_to",
                    target_type="department",
                    target_name=d,
                )
                added += 1
                for proc in processes:
                    self.add_relation(
                        tenant_id=tenant_id,
                        source_type="department",
                        source_name=d,
                        relation_type="governs",
                        target_type="process",
                        target_name=proc,
                    )
                    added += 1
            if not depts:
                for proc in processes:
                    self.add_relation(
                        tenant_id=tenant_id,
                        source_type="policy",
                        source_name=pol,
                        relation_type="impacts",
                        target_type="process",
                        target_name=proc,
                    )
                    added += 1
        return added

    def traverse_impact(
        self,
        *,
        tenant_id: str,
        start_query: str,
        max_hops: int = 3,
    ) -> dict[str, object]:
        """Run multi-hop BFS traversal to answer impact/dependency questions inside tenant."""
        with self._lock:
            t_map = dict(self._adj.get(tenant_id, {}))

        q_norm = self._norm(start_query)
        seeds = [
            key for key in t_map
            if key in q_norm or any(tok in key for tok in q_norm.split() if len(tok) >= 3)
        ]
        if not seeds:
            return {"tenant_id": tenant_id, "matched_seeds": [], "multi_hop_paths": [], "impacted_entities": []}

        visited: set[str] = set()
        paths: list[str] = []
        impacted: list[dict[str, str]] = []
        queue: deque[tuple[str, int, list[str]]] = deque((s, 0, [s]) for s in seeds)

        while queue:
            node_key, depth, trail = queue.popleft()
            if depth >= max_hops or node_key in visited:
                continue
            visited.add(node_key)
            for edge in t_map.get(node_key, []):
                dst_key = self._norm(edge.target_name)
                step_trail = [*trail, f"-[{edge.relation_type}]->", edge.target_name]
                paths.append(" ".join(step_trail))
                impacted.append({"type": edge.target_type, "name": edge.target_name, "relation": edge.relation_type})
                if dst_key not in visited:
                    queue.append((dst_key, depth + 1, step_trail))

        return {
            "tenant_id": tenant_id,
            "matched_seeds": seeds,
            "multi_hop_paths": paths,
            "impacted_entities": impacted,
        }

    def extract_and_index_with_llm(
        self,
        *,
        llm,
        tenant_id: str,
        source_file: str,
        text: str,
    ) -> list[GraphEdgeRecord]:
        """Extract structured Policy->Department->Process triples using LLM JSON, with regex fallback."""
        import json

        prompt = (
            "Extract enterprise policy-department-process relations as JSON list under key 'edges'. "
            "Each item: {source_type, source_name, relation_type, target_type, target_name}.\n"
            f"Document ({source_file}):\n{text[:3000]}"
        )
        added: list[GraphEdgeRecord] = []
        try:
            raw = llm.generate(prompt, temperature=0.0, json_mode=True)
            data = json.loads(raw)
            for item in data.get("edges", []):
                if all(item.get(k) for k in ("source_type", "source_name", "relation_type", "target_type", "target_name")):
                    added.append(
                        self.add_relation(
                            tenant_id=tenant_id,
                            source_type=str(item["source_type"]),
                            source_name=str(item["source_name"]),
                            relation_type=str(item["relation_type"]),
                            target_type=str(item["target_type"]),
                            target_name=str(item["target_name"]),
                        )
                    )
        except Exception:
            pass
        if not added:
            self.extract_and_index_from_text(tenant_id=tenant_id, source_file=source_file, text=text)
        return added

    @staticmethod
    def persist_edges_to_db(session, *, tenant_id: str, edges: list[GraphEdgeRecord]) -> int:
        """Persist extracted Knowledge Graph entities and edges to PostgreSQL under FORCE RLS."""
        import uuid
        from sqlalchemy import select
        from app.db.models import KnowledgeEdge, KnowledgeEntity
        from app.db.session import set_tenant_context

        tid = uuid.UUID(tenant_id)
        bind = session.get_bind()
        if bind is not None and bind.dialect.name == "postgresql":
            set_tenant_context(session, tenant_id)

        def _get_or_create(etype: str, name: str) -> KnowledgeEntity:
            row = session.execute(
                select(KnowledgeEntity).where(
                    KnowledgeEntity.tenant_id == tid,
                    KnowledgeEntity.entity_type == etype,
                    KnowledgeEntity.canonical_name == name,
                )
            ).scalar_one_or_none()
            if row is None:
                row = KnowledgeEntity(tenant_id=tid, entity_type=etype, canonical_name=name)
                session.add(row)
                session.flush()
            return row

        saved = 0
        for edge in edges:
            src = _get_or_create(edge.source_type, edge.source_name)
            dst = _get_or_create(edge.target_type, edge.target_name)
            session.add(
                KnowledgeEdge(
                    tenant_id=tid,
                    source_entity_id=src.id,
                    relation_type=edge.relation_type,
                    target_entity_id=dst.id,
                )
            )
            saved += 1
        session.commit()
        return saved

    def traverse_dual_level_authorized(
        self,
        *,
        tenant_id: str,
        start_query: str,
        user_principals: Sequence[str],
        mode: str = "hybrid",
        max_hops: int = 3,
    ) -> dict[str, object]:
        """LightRAG Dual-Level (Local + Global) traversal with OWASP AISVS per-hop ACL re-verification."""
        caller_set = {str(p).strip() for p in user_principals if str(p).strip()}
        if not tenant_id.strip() or not caller_set:
            return {
                "tenant_id": tenant_id,
                "mode": mode,
                "local_entities": [],
                "global_paths": [],
                "blocked_hops": 0,
            }
        bounded_hops = max(1, min(int(max_hops), 3))
        with self._lock:
            t_map = dict(self._adj.get(tenant_id, {}))

        q_norm = self._norm(start_query)
        seeds = [
            key for key in t_map
            if key in q_norm or any(tok in key for tok in q_norm.split() if len(tok) >= 3)
        ]
        visited: set[str] = set()
        local_entities: list[dict[str, str]] = []
        global_paths: list[str] = []
        blocked_hops = 0
        queue: deque[tuple[str, int, list[str]]] = deque((s, 0, [s]) for s in seeds)

        while queue:
            node_key, depth, trail = queue.popleft()
            if depth >= bounded_hops or node_key in visited:
                continue
            visited.add(node_key)
            for edge in t_map.get(node_key, []):
                # Re-verify ACL principals on EVERY graph hop (OWASP AISVS)
                if edge.acl_principals and not (set(edge.acl_principals) & caller_set):
                    blocked_hops += 1
                    continue
                step_trail = [*trail, f"-[{edge.relation_type}]->", edge.target_name]
                if depth == 0 and mode in {"local", "hybrid"}:
                    local_entities.append(
                        {"type": edge.target_type, "name": edge.target_name, "relation": edge.relation_type}
                    )
                if mode in {"global", "hybrid"}:
                    global_paths.append(" ".join(step_trail))
                dst_key = self._norm(edge.target_name)
                if dst_key not in visited and mode in {"global", "hybrid"}:
                    queue.append((dst_key, depth + 1, step_trail))

        return {
            "tenant_id": tenant_id,
            "mode": mode,
            "local_entities": local_entities,
            "global_paths": global_paths,
            "blocked_hops": blocked_hops,
        }


def build_postgres_recursive_cte_graph_sql(*, max_hops: int = 3) -> str:
    """PostgreSQL WITH RECURSIVE multi-hop KG traversal (depth <= 3) enforcing tenant_id & ACL on every hop."""
    depth_cap = max(1, min(int(max_hops), 3))
    return f"""
    WITH RECURSIVE kg_walk AS (
        SELECT
            e.id AS edge_id,
            e.source_entity_id,
            e.target_entity_id,
            e.relation_type,
            1 AS depth,
            ARRAY[e.source_entity_id, e.target_entity_id] AS visited_nodes
        FROM kg_edges e
        WHERE e.tenant_id = :tenant_id
          AND e.source_entity_id = ANY(:seed_entity_ids)
          AND (e.acl_principals IS NULL OR e.acl_principals && CAST(:acl_principals AS text[]))
        UNION ALL
        SELECT
            nxt.id,
            nxt.source_entity_id,
            nxt.target_entity_id,
            nxt.relation_type,
            w.depth + 1,
            w.visited_nodes || nxt.target_entity_id
        FROM kg_edges nxt
        JOIN kg_walk w ON nxt.source_entity_id = w.target_entity_id
        WHERE w.depth < {depth_cap}
          AND nxt.tenant_id = :tenant_id
          AND NOT (nxt.target_entity_id = ANY(w.visited_nodes))
          AND (nxt.acl_principals IS NULL OR nxt.acl_principals && CAST(:acl_principals AS text[]))
    )
    SELECT edge_id, source_entity_id, target_entity_id, relation_type, depth
    FROM kg_walk
    ORDER BY depth ASC;
    """.strip()


def detect_adversarial_hub_vectors(
    retrieved_chunk_id_batches: Sequence[Sequence[str]],
    *,
    hub_ratio_threshold: float = 0.50,
    min_queries: int = 10,
) -> dict[str, object]:
    """Detect Black-Hole Adversarial Hub Vectors dominating retrieval results across unrelated queries."""
    total_queries = len(retrieved_chunk_id_batches)
    if total_queries < min_queries:
        return {"queries_analyzed": total_queries, "suspicious_hubs": [], "hub_attack_detected": False}
    doc_freq: Counter[str] = Counter()
    for batch in retrieved_chunk_id_batches:
        for cid in set(batch):
            doc_freq[cid] += 1
    suspicious = [
        {"chunk_id": cid, "appearance_count": cnt, "appearance_ratio": round(cnt / total_queries, 4)}
        for cid, cnt in doc_freq.most_common(10)
        if (cnt / total_queries) >= hub_ratio_threshold
    ]
    return {
        "queries_analyzed": total_queries,
        "suspicious_hubs": suspicious,
        "hub_attack_detected": len(suspicious) > 0,
    }


class TenantCanaryRegistry:
    """Plants secret per-tenant canary tokens to detect any cross-tenant retrieval leakage immediately."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._canaries: dict[str, str] = {}

    def plant_canary(self, tenant_id: str) -> str:
        token = f"CANARY-{tenant_id[:8]}-{secrets.token_hex(6)}"
        with self._lock:
            self._canaries[tenant_id] = token
        return token

    def scan_response_for_cross_tenant_leak(self, *, active_tenant_id: str, retrieved_texts: Sequence[str]) -> list[str]:
        """Return list of leaked foreign tenant_ids if another tenant's canary appears in retrieved text."""
        joined = "\n".join(retrieved_texts)
        leaked_from: list[str] = []
        with self._lock:
            items = list(self._canaries.items())
        for owner_tenant, token in items:
            if owner_tenant != active_tenant_id and token in joined:
                leaked_from.append(owner_tenant)
        return leaked_from


tenant_canary_registry = TenantCanaryRegistry()
knowledge_graph_store = KnowledgeGraphStore()
