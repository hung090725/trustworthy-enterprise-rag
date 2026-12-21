"""Reliability primitives: Circuit Breaker for external AI/DB dependencies."""

from collections.abc import Callable
from dataclasses import dataclass
import threading
import time
from typing import TypeVar

T = TypeVar("T")


class CircuitOpenError(RuntimeError):
    """Raised immediately when a dependency circuit breaker is OPEN."""


@dataclass(frozen=True)
class CircuitBreakerSnapshot:
    name: str
    state: str
    failure_count: int
    failure_threshold: int
    recovery_timeout_seconds: float


class CircuitBreaker:
    """Thread-safe CLOSED -> OPEN -> HALF_OPEN circuit breaker."""

    def __init__(
        self,
        name: str,
        *,
        failure_threshold: int = 5,
        recovery_timeout_seconds: float = 30.0,
        clock_fn: Callable[[], float] = time.monotonic,
    ) -> None:
        if failure_threshold <= 0:
            raise ValueError("failure_threshold must be > 0.")
        self.name = name
        self.failure_threshold = failure_threshold
        self.recovery_timeout_seconds = recovery_timeout_seconds
        self._clock = clock_fn
        self._state = "CLOSED"
        self._failure_count = 0
        self._opened_at: float | None = None
        self._lock = threading.Lock()

    def _current_state_unlocked(self) -> str:
        if self._state == "OPEN" and self._opened_at is not None:
            if (self._clock() - self._opened_at) >= self.recovery_timeout_seconds:
                self._state = "HALF_OPEN"
        return self._state

    def allow_request(self) -> None:
        with self._lock:
            state = self._current_state_unlocked()
            if state == "OPEN":
                raise CircuitOpenError(f"Circuit breaker '{self.name}' is OPEN; dependency unavailable.")

    def record_success(self) -> None:
        with self._lock:
            self._state = "CLOSED"
            self._failure_count = 0
            self._opened_at = None

    def record_failure(self) -> None:
        with self._lock:
            self._failure_count += 1
            if self._failure_count >= self.failure_threshold:
                self._state = "OPEN"
                self._opened_at = self._clock()

    def call(self, fn: Callable[[], T]) -> T:
        """Execute fn guarded by the circuit breaker."""
        self.allow_request()
        try:
            result = fn()
        except Exception:
            self.record_failure()
            raise
        self.record_success()
        return result

    def snapshot(self) -> CircuitBreakerSnapshot:
        with self._lock:
            state = self._current_state_unlocked()
            return CircuitBreakerSnapshot(
                name=self.name,
                state=state,
                failure_count=self._failure_count,
                failure_threshold=self.failure_threshold,
                recovery_timeout_seconds=self.recovery_timeout_seconds,
            )

    def reset(self) -> None:
        with self._lock:
            self._state = "CLOSED"
            self._failure_count = 0
            self._opened_at = None


embedding_circuit_breaker = CircuitBreaker("embedding_provider", failure_threshold=5, recovery_timeout_seconds=30.0)
llm_circuit_breaker = CircuitBreaker("llm_provider", failure_threshold=5, recovery_timeout_seconds=30.0)
