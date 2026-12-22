"""Hybrid GraphRAG: Tenant-isolated Entity-Relation Graph & Multi-hop Impact Traversal."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import re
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
    ) -> GraphEdgeRecord:
        rec = GraphEdgeRecord(
            source_type=source_type.strip().lower(),
            source_name=source_name.strip(),
            relation_type=relation_type.strip().lower(),
            target_type=target_type.strip().lower(),
            target_name=target_name.strip(),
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


knowledge_graph_store = KnowledgeGraphStore()
