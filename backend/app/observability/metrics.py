"""In-process observability metrics registry (Spec Annex I.4, Section 13)."""

from __future__ import annotations

import threading
import time
from collections import defaultdict
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, sessionmaker

from app.models.jobs import OutboxEvent


class MetricsRegistry:
    """Thread-safe metrics collector for HTTP latency, jobs, OCR, AI, and gates."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._started_at = time.monotonic()
        self._http_requests: dict[tuple[str, str, int], int] = defaultdict(int)
        self._http_errors_total = 0
        self._http_duration_count = 0
        self._http_duration_sum_ms = 0
        self._http_duration_max_ms = 0

        self._job_duration_sum_ms: dict[str, int] = defaultdict(int)
        self._job_duration_count: dict[str, int] = defaultdict(int)

        self._ocr_pages_total = 0
        self._ocr_duration_ms_total = 0

        self._ai_calls_total = 0
        self._ai_failovers_total = 0
        self._ai_cache_hits = 0
        self._ai_cache_misses = 0
        self._ai_latency_ms_sum = 0

        self._gate_states: dict[str, int] = defaultdict(int)

    def record_http_request(
        self, method: str, path: str, status_code: int, duration_ms: int
    ) -> None:
        """Record an HTTP request outcome and latency in milliseconds."""
        elapsed = max(0, duration_ms)
        with self._lock:
            self._http_requests[(method.upper(), path, status_code)] += 1
            if status_code >= 500:
                self._http_errors_total += 1
            self._http_duration_count += 1
            self._http_duration_sum_ms += elapsed
            if elapsed > self._http_duration_max_ms:
                self._http_duration_max_ms = elapsed

    def record_job_stage(self, stage: str, duration_ms: int) -> None:
        """Record duration in milliseconds for a background job stage."""
        with self._lock:
            self._job_duration_count[stage] += 1
            self._job_duration_sum_ms[stage] += max(0, duration_ms)

    def record_ocr_pages(self, pages: int, duration_ms: int) -> None:
        """Record OCR page count and elapsed milliseconds."""
        with self._lock:
            self._ocr_pages_total += max(0, pages)
            self._ocr_duration_ms_total += max(0, duration_ms)

    def record_ai_call(
        self,
        *,
        latency_ms: int = 0,
        cache_hit: bool = False,
        failover: bool = False,
    ) -> None:
        """Record an AI call, cache status, latency, and optional failover."""
        with self._lock:
            self._ai_calls_total += 1
            self._ai_latency_ms_sum += max(0, latency_ms)
            if cache_hit:
                self._ai_cache_hits += 1
            else:
                self._ai_cache_misses += 1
            if failover:
                self._ai_failovers_total += 1

    def set_gate_state_counts(self, counts: dict[str, int]) -> None:
        """Update observed readiness gate state counts."""
        with self._lock:
            self._gate_states = defaultdict(int, counts)

    @staticmethod
    def _query_queue_counts(
        session_factory: sessionmaker[Session] | None,
    ) -> dict[str, int]:
        counts = {"PENDING": 0, "PROCESSING": 0, "DONE": 0, "FAILED": 0}
        if session_factory is None:
            return counts
        try:
            with session_factory() as session:
                rows = session.execute(
                    select(OutboxEvent.status, func.count(OutboxEvent.id)).group_by(
                        OutboxEvent.status
                    )
                ).all()
                for status, cnt in rows:
                    counts[str(status)] = int(cnt)
        except SQLAlchemyError:
            pass
        return counts

    def snapshot(self, session_factory: sessionmaker[Session] | None = None) -> dict[str, Any]:
        """Return a structured snapshot of all tracked observability metrics."""
        queue = self._query_queue_counts(session_factory)
        with self._lock:
            uptime_sec = int(max(0, time.monotonic() - self._started_at))
            req_total = sum(self._http_requests.values())
            avg_ms = (
                self._http_duration_sum_ms // self._http_duration_count
                if self._http_duration_count
                else 0
            )
            by_route = [
                {"method": m, "path": p, "status_code": s, "count": c}
                for (m, p, s), c in sorted(self._http_requests.items())
            ]
            job_stages = {
                stage: {
                    "count": self._job_duration_count[stage],
                    "duration_ms_sum": self._job_duration_sum_ms[stage],
                }
                for stage in sorted(self._job_duration_count)
            }
            ocr_ppm = (
                (self._ocr_pages_total * 60_000) // self._ocr_duration_ms_total
                if self._ocr_duration_ms_total > 0
                else 0
            )
            ai_total_cache = self._ai_cache_hits + self._ai_cache_misses
            cache_hit_pct = (
                (self._ai_cache_hits * 100) // ai_total_cache if ai_total_cache > 0 else 0
            )
            return {
                "uptime_seconds": uptime_sec,
                "http": {
                    "requests_total": req_total,
                    "errors_total": self._http_errors_total,
                    "latency_ms": {
                        "count": self._http_duration_count,
                        "sum": self._http_duration_sum_ms,
                        "avg": avg_ms,
                        "max": self._http_duration_max_ms,
                    },
                    "by_route": by_route,
                },
                "queue": {
                    "pending": queue.get("PENDING", 0),
                    "processing": queue.get("PROCESSING", 0),
                    "done": queue.get("DONE", 0),
                    "failed": queue.get("FAILED", 0),
                    "depth": queue.get("PENDING", 0) + queue.get("PROCESSING", 0),
                },
                "jobs": {"by_stage": job_stages},
                "ocr": {
                    "pages_total": self._ocr_pages_total,
                    "duration_ms_total": self._ocr_duration_ms_total,
                    "pages_per_minute": ocr_ppm,
                },
                "ai": {
                    "calls_total": self._ai_calls_total,
                    "failovers_total": self._ai_failovers_total,
                    "cache_hits_total": self._ai_cache_hits,
                    "cache_misses_total": self._ai_cache_misses,
                    "cache_hit_pct": cache_hit_pct,
                    "latency_ms_sum": self._ai_latency_ms_sum,
                },
                "gates": {"counts": dict(sorted(self._gate_states.items()))},
            }

    def render_prometheus(self, session_factory: sessionmaker[Session] | None = None) -> str:
        """Render metrics in Prometheus text exposition format (version 0.0.4)."""
        snap = self.snapshot(session_factory)
        lines: list[str] = [
            "# HELP aura_uptime_seconds Process uptime in seconds.",
            "# TYPE aura_uptime_seconds gauge",
            f"aura_uptime_seconds {snap['uptime_seconds']}",
            "# HELP aura_http_requests_total Total HTTP requests handled.",
            "# TYPE aura_http_requests_total counter",
        ]
        for row in snap["http"]["by_route"]:
            lines.append(
                f'aura_http_requests_total{{method="{row["method"]}",'
                f'path="{row["path"]}",status="{row["status_code"]}"}} {row["count"]}'
            )
        lines.extend(
            [
                "# HELP aura_http_errors_total Total HTTP 5xx responses.",
                "# TYPE aura_http_errors_total counter",
                f"aura_http_errors_total {snap['http']['errors_total']}",
                "# HELP aura_http_request_duration_ms_sum Sum of HTTP request durations in ms.",
                "# TYPE aura_http_request_duration_ms_sum counter",
                f"aura_http_request_duration_ms_sum {snap['http']['latency_ms']['sum']}",
                "# HELP aura_http_request_duration_ms_count Count of timed HTTP requests.",
                "# TYPE aura_http_request_duration_ms_count counter",
                f"aura_http_request_duration_ms_count {snap['http']['latency_ms']['count']}",
                "# HELP aura_queue_depth Current outbox queue depth by status.",
                "# TYPE aura_queue_depth gauge",
                f'aura_queue_depth{{status="PENDING"}} {snap["queue"]["pending"]}',
                f'aura_queue_depth{{status="PROCESSING"}} {snap["queue"]["processing"]}',
                f'aura_queue_depth{{status="DONE"}} {snap["queue"]["done"]}',
                f'aura_queue_depth{{status="FAILED"}} {snap["queue"]["failed"]}',
                "# HELP aura_ocr_pages_total Total pages processed by OCR.",
                "# TYPE aura_ocr_pages_total counter",
                f"aura_ocr_pages_total {snap['ocr']['pages_total']}",
                "# HELP aura_ai_calls_total Total AI model calls.",
                "# TYPE aura_ai_calls_total counter",
                f"aura_ai_calls_total {snap['ai']['calls_total']}",
                "# HELP aura_ai_failovers_total Total AI failover transitions.",
                "# TYPE aura_ai_failovers_total counter",
                f"aura_ai_failovers_total {snap['ai']['failovers_total']}",
            ]
        )
        for stage, vals in snap["jobs"]["by_stage"].items():
            lines.append(
                f'aura_job_stage_duration_ms_sum{{stage="{stage}"}} {vals["duration_ms_sum"]}'
            )
        for state, cnt in snap["gates"]["counts"].items():
            lines.append(f'aura_gate_state_count{{state="{state}"}} {cnt}')
        return "\n".join(lines) + "\n"
