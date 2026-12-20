"""Local read-route & job-queue load benchmark plus cost projection (stdlib only, P10)."""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import socket
import statistics
import subprocess
import sys
import tempfile
import time
import tracemalloc
import urllib.error
import urllib.request
from decimal import Decimal
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "backend"


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _get_json(
    url: str, headers: dict[str, str] | None = None
) -> tuple[int, dict[str, Any] | None]:
    req = urllib.request.Request(url, headers=headers or {})
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            return int(resp.status), json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        return int(exc.code), None
    except urllib.error.URLError:
        return 0, None


def _run_read_load(
    base_url: str,
    total_requests: int,
    concurrency: int,
) -> dict[str, Any]:
    paths = [
        ("/healthz", {}),
        ("/readyz", {}),
        ("/metrics", {}),
        ("/alerts", {}),
        ("/api/v1/users", {}),
        ("/api/v1/deals", {"X-Acting-User": "u-maker"}),
    ]
    latencies_ms: list[Decimal] = []
    errors = 0

    def _hit(idx: int) -> tuple[bool, Decimal]:
        path, hdrs = paths[idx % len(paths)]
        t0 = time.perf_counter_ns()
        code, _ = _get_json(base_url + path, hdrs)
        dt_ms = (Decimal(time.perf_counter_ns() - t0) / Decimal(1000000)).quantize(
            Decimal("0.01")
        )
        return (code == 200), dt_ms

    t_start = time.perf_counter_ns()
    with concurrent.futures.ThreadPoolExecutor(max_workers=concurrency) as pool:
        for ok, dt_ms in pool.map(_hit, range(total_requests)):
            if not ok:
                errors += 1
            latencies_ms.append(dt_ms)
    elapsed_s = Decimal(time.perf_counter_ns() - t_start) / Decimal(1000000000)
    sorted_lat = sorted(latencies_ms)
    rps = (Decimal(total_requests) / elapsed_s).quantize(Decimal("0.1"))
    err_pct = ((Decimal(errors) * Decimal(100)) / Decimal(total_requests)).quantize(
        Decimal("0.01")
    )
    p95_idx = min(len(sorted_lat) - 1, int(len(sorted_lat) * 0.95))
    avg_ms = Decimal(str(statistics.mean(float(x) for x in sorted_lat))).quantize(
        Decimal("0.01")
    )
    return {
        "requests": total_requests,
        "concurrency": concurrency,
        "elapsed_s": str(elapsed_s.quantize(Decimal("0.01"))),
        "rps": str(rps),
        "errors": errors,
        "error_rate_pct": str(err_pct),
        "avg_ms": str(avg_ms),
        "p95_ms": str(sorted_lat[p95_idx]),
        "max_ms": str(sorted_lat[-1]),
    }


def _bench_job_queue(db_url: str, artifact_dir: str, count: int) -> dict[str, Any]:
    sys.path.insert(0, str(BACKEND))
    os.environ["DATABASE_URL"] = db_url
    os.environ["ARTIFACT_DIR"] = artifact_dir
    from app.db import create_session_factory, init_db
    from app.jobs import enqueue_event
    from app.worker import OutboxWorker

    sf = create_session_factory(db_url)
    init_db(sf)
    worker = OutboxWorker(sf)
    worker.register("ping", lambda _payload: {"ok": True})

    tracemalloc.start()
    t0 = time.perf_counter_ns()
    with sf() as db:
        for i in range(count):
            enqueue_event(
                db,
                deal_id=None,
                event_type="SYNTHETIC_BENCH_PING",
                handler="ping",
                payload={"i": i},
            )
        db.commit()
    processed = worker.run_once(limit=count + 5)
    elapsed_s = Decimal(time.perf_counter_ns() - t0) / Decimal(1000000000)
    _, peak_bytes = tracemalloc.get_traced_memory()
    tracemalloc.stop()
    bind = sf.kw.get("bind")
    if bind is not None:
        bind.dispose()

    jps = (Decimal(processed) / max(elapsed_s, Decimal("0.001"))).quantize(
        Decimal("0.1")
    )
    peak_mb = (Decimal(peak_bytes) / Decimal(1024 * 1024)).quantize(Decimal("0.01"))
    return {
        "jobs_enqueued": count,
        "jobs_processed": processed,
        "elapsed_s": str(elapsed_s.quantize(Decimal("0.01"))),
        "jobs_per_sec": str(jps),
        "peak_traced_mb": str(peak_mb),
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--requests", type=int, default=180)
    parser.add_argument("--concurrency", type=int, default=6)
    parser.add_argument("--jobs", type=int, default=40)
    parser.add_argument(
        "--out",
        default=str(ROOT / "docs" / "benchmarks" / "load_and_cost.md"),
    )
    args = parser.parse_args()

    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        db_url = f"sqlite:///{(tmp_path / 'bench_load.sqlite').as_posix()}"
        art_dir = str(tmp_path / "artifacts")
        env = os.environ.copy()
        env["DATABASE_URL"] = db_url
        env["ARTIFACT_DIR"] = art_dir
        env["HOST"] = "127.0.0.1"
        env["PORT"] = str(port)
        env["ALLOW_ACTING_USER_HEADER"] = "true"
        env["RATE_LIMIT_PER_MIN"] = "10000"

        proc = subprocess.Popen(
            [sys.executable, str(ROOT / "run.py")],
            cwd=str(ROOT),
            env=env,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            for _ in range(40):
                code, _ = _get_json(base_url + "/healthz")
                if code == 200:
                    break
                time.sleep(0.25)
            else:
                raise RuntimeError("Server did not become healthy in time")

            read_stats = _run_read_load(base_url, args.requests, args.concurrency)
            _, metrics_payload = _get_json(base_url + "/metrics")
            ai_metrics = (metrics_payload or {}).get("result", {}).get("ai", {})
        finally:
            proc.terminate()
            proc.wait(timeout=10)

        queue_stats = _bench_job_queue(
            f"sqlite:///{(tmp_path / 'bench_queue.sqlite').as_posix()}",
            art_dir,
            args.jobs,
        )

    calls_total = int(ai_metrics.get("calls_total", 0) or 0)
    cost_total_usd = Decimal(str(ai_metrics.get("cost_usd_total", "0") or "0"))
    per_deal_calls_synthetic = 25
    per_call_synthetic_usd = (
        cost_total_usd / Decimal(calls_total) if calls_total > 0 else Decimal("0.015")
    )
    est_deal_usd = (
        Decimal(per_deal_calls_synthetic) * per_call_synthetic_usd
    ).quantize(Decimal("0.0001"))

    report = "\n".join(
        [
            "# Local Load Benchmark and AI Cost Projection",
            "",
            "Measured locally against the FastAPI + SQLite runtime using `tools/bench_load.py` (Python standard library only; `RATE_LIMIT_PER_MIN=10000` for load sweep).",
            "",
            "## HTTP Read-Route Throughput",
            "",
            "| Metric | Value |",
            "|---|---|",
            "| Routes tested | `/healthz`, `/readyz`, `/metrics`, `/alerts`, `/api/v1/users`, `/api/v1/deals` |",
            f"| Total requests / concurrency | `{read_stats['requests']}` requests @ `{read_stats['concurrency']}` workers |",
            f"| Throughput (RPS) | `{read_stats['rps']} req/s` (`{read_stats['elapsed_s']}s` total) |",
            f"| Errors | `{read_stats['errors']}` (`{read_stats['error_rate_pct']}%`) |",
            f"| Latency avg / p95 / max | `{read_stats['avg_ms']} ms` / `{read_stats['p95_ms']} ms` / `{read_stats['max_ms']} ms` |",
            "",
            "## Outbox Job Queue Throughput & Memory",
            "",
            "| Metric | Value |",
            "|---|---|",
            f"| Enqueued / processed | `{queue_stats['jobs_enqueued']}` / `{queue_stats['jobs_processed']}` |",
            f"| Queue throughput | `{queue_stats['jobs_per_sec']} jobs/s` (`{queue_stats['elapsed_s']}s`) |",
            f"| Peak traced Python allocation | `{queue_stats['peak_traced_mb']} MB` |",
            "",
            "## Metered AI Calls & Cost Projection",
            "",
            f"- Live `/metrics` `result.ai.calls_total` observed during offline run (`LLM_MODE=off`): `{calls_total}`.",
            f"- Recorded `result.ai.cost_usd_total` observed from `/metrics`: `{cost_total_usd}` USD.",
            f"- Reference projection basis (`SYNTHETIC` estimate when primary cloud calls are enabled at `{per_call_synthetic_usd}` USD/call x `{per_deal_calls_synthetic}` calls per deal): `{est_deal_usd}` USD per full deal pass; actual provider tariffs remain `TO_BE_MAPPED` per bank contract.",
            "",
        ]
    )
    out_path = Path(args.out)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(report, encoding="utf-8")
    print(f"Wrote benchmark report to {out_path}")
    print("READ:", json.dumps(read_stats))
    print("QUEUE:", json.dumps(queue_stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
