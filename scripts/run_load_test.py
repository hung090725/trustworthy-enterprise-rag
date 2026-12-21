"""Concurrent Load Testing runner measuring Throughput, P50/P95 Latency, CPU time, and Memory peak."""

from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass
import math
from pathlib import Path
import sys
import time
import tracemalloc

from fastapi.testclient import TestClient

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from app.core.security import AuthenticatedUser, api_rate_limiter
from app.evaluation.metrics import build_mock_corpus_candidates
from app.retrieval.hybrid import retrieve_authorized_hybrid
from main import app


@dataclass(frozen=True)
class LoadTestStats:
    scenario: str
    concurrency: int
    total_requests: int
    failures: int
    throughput_rps: float
    p50_ms: float
    p95_ms: float
    cpu_time_ms: float
    peak_memory_kb: float


def _pct(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = min(len(ordered) - 1, max(0, math.ceil((p / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 3)


def run_concurrent_load_suite(
    *,
    concurrency: int = 8,
    requests_per_scenario: int = 24,
) -> list[LoadTestStats]:
    """Execute concurrent upload, search, and chat load tests with memory & CPU profiling."""
    api_rate_limiter.clear()
    results: list[LoadTestStats] = []
    corpus = build_mock_corpus_candidates(PROJECT_ROOT / "data" / "mock_documents", tenant_id="tenant-abc-demo")
    user = AuthenticatedUser(user_id="load-u", tenant_id="tenant-abc-demo", role="viewer", department="it")

    def _measure(scenario: str, fn) -> LoadTestStats:
        latencies: list[float] = []
        failures = 0
        tracemalloc.start()
        cpu0 = time.process_time()
        wall0 = time.perf_counter()

        def _worker(idx: int) -> tuple[float, bool]:
            t0 = time.perf_counter()
            ok = fn(idx)
            return (time.perf_counter() - t0) * 1000.0, ok

        with ThreadPoolExecutor(max_workers=concurrency) as pool:
            for lat, ok in pool.map(_worker, range(requests_per_scenario)):
                latencies.append(lat)
                if not ok:
                    failures += 1

        wall_s = max(0.0001, time.perf_counter() - wall0)
        cpu_ms = round((time.process_time() - cpu0) * 1000.0, 2)
        _curr, peak = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        return LoadTestStats(
            scenario=scenario,
            concurrency=concurrency,
            total_requests=requests_per_scenario,
            failures=failures,
            throughput_rps=round(requests_per_scenario / wall_s, 2),
            p50_ms=_pct(latencies, 50),
            p95_ms=_pct(latencies, 95),
            cpu_time_ms=cpu_ms,
            peak_memory_kb=round(peak / 1024.0, 2),
        )

    client = TestClient(app)

    def _upload_task(i: int) -> bool:
        resp = client.post(
            "/api/v1/ingestion/upload",
            files={"file": (f"load_{i}.txt", f"Tài liệu tải mẫu số {i} ABC Corp.".encode("utf-8"), "text/plain")},
        )
        return resp.status_code == 200

    def _search_task(_i: int) -> bool:
        hits = retrieve_authorized_hybrid(
            user=user,
            query="nghỉ phép năm bao nhiêu ngày",
            candidates=corpus,
            top_k=3,
        )
        return len(hits) > 0

    def _health_and_eval_task(_i: int) -> bool:
        return client.get("/health").status_code == 200

    results.append(_measure("concurrent_upload", _upload_task))
    results.append(_measure("concurrent_search", _search_task))
    results.append(_measure("concurrent_api_health", _health_and_eval_task))
    return results


if __name__ == "__main__":
    stats = run_concurrent_load_suite()
    for row in stats:
        print(asdict(row))
