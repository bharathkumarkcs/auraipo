"""Check local AURA probes and alert rules with only the Python standard library."""

from __future__ import annotations

import argparse
import json
import sys
import urllib.error
import urllib.request
from typing import Any


def fetch_probe(base: str, path: str) -> tuple[int, dict[str, Any] | None, str]:
    try:
        with urllib.request.urlopen(base.rstrip("/") + path, timeout=5) as response:
            body = response.read()
            payload = json.loads(body)
            return int(response.status), payload.get("result"), "HTTP 200"
    except urllib.error.HTTPError as exc:
        return int(exc.code), None, f"HTTP {exc.code}"
    except (urllib.error.URLError, TimeoutError, ValueError) as exc:
        return 0, None, str(exc)


def evaluate_rule_checks(
    *,
    healthz: dict[str, Any] | None,
    readyz: dict[str, Any] | None,
    metrics: dict[str, Any] | None,
    alerts: dict[str, Any] | None,
    max_queue_depth: int = 50,
    max_error_rate_pct: int = 5,
    max_disk_used_pct: int = 80,
) -> list[tuple[str, str, str]]:
    """Evaluate service health, readiness, queue depth, quota, disk, chain, and error rate."""
    rows: list[tuple[str, str, str]] = []

    if healthz and healthz.get("healthy") is True:
        rows.append(("/healthz", "PASS", "healthy=true"))
    else:
        rows.append(("/healthz", "FAIL", "healthy is not true"))

    if readyz and readyz.get("ready") is True:
        rows.append(("/readyz", "PASS", "ready=true"))
    else:
        rows.append(("/readyz", "FAIL", "ready is not true"))

    if isinstance(metrics, dict):
        queue = metrics.get("queue", {})
        depth = int(queue.get("depth", 0)) if isinstance(queue, dict) else 0
        failed = int(queue.get("failed", 0)) if isinstance(queue, dict) else 0
        q_ok = failed == 0 and depth <= max_queue_depth
        rows.append(
            (
                "queue",
                "PASS" if q_ok else "FAIL",
                f"depth={depth} (max {max_queue_depth}), failed={failed}",
            )
        )

        http = metrics.get("http", {})
        total = int(http.get("requests_total", 0)) if isinstance(http, dict) else 0
        errors = int(http.get("errors_total", 0)) if isinstance(http, dict) else 0
        err_pct = (errors * 100) // total if total > 0 else 0
        err_ok = total < 20 or err_pct < max_error_rate_pct
        rows.append(
            (
                "error_rate",
                "PASS" if err_ok else "FAIL",
                f"{err_pct}% ({errors}/{total}, threshold <{max_error_rate_pct}%)",
            )
        )
    else:
        rows.append(("/metrics", "FAIL", "metrics payload unavailable"))

    if isinstance(alerts, dict):
        checks = alerts.get("checks", {})
        disk_info = checks.get("disk", {}) if isinstance(checks, dict) else {}
        used_pct = disk_info.get("used_pct") if isinstance(disk_info, dict) else None
        disk_ok = bool(disk_info.get("ok", True)) and (
            used_pct is None or int(used_pct) < max_disk_used_pct
        )
        rows.append(
            (
                "disk",
                "PASS" if disk_ok else "FAIL",
                (
                    f"used_pct={used_pct}%"
                    if used_pct is not None
                    else "disk status check"
                ),
            )
        )

        chain_info = checks.get("audit_chain", {}) if isinstance(checks, dict) else {}
        chain_ok = bool(chain_info.get("ok", True))
        broken = (
            chain_info.get("broken_deals", []) if isinstance(chain_info, dict) else []
        )
        rows.append(
            (
                "audit_chain",
                "PASS" if chain_ok else "FAIL",
                "all deal chains valid" if chain_ok else f"broken={broken}",
            )
        )

        quota_info = (
            checks.get("provider_quota", {}) if isinstance(checks, dict) else {}
        )
        quota_bad = isinstance(quota_info, dict) and (
            bool(quota_info.get("quota_out")) or bool(quota_info.get("breaker_open"))
        )
        rows.append(
            (
                "provider_quota",
                "FAIL" if quota_bad else "PASS",
                (
                    "quota_out/breaker_open"
                    if quota_bad
                    else str(quota_info.get("status", "ok"))
                ),
            )
        )

        if alerts.get("healthy") is False and alerts.get("alerts"):
            active_codes = [str(a.get("code", "ALERT")) for a in alerts["alerts"]]
            rows.append(("/alerts", "FAIL", f"active={','.join(active_codes)}"))
        else:
            rows.append(("/alerts", "PASS", "healthy=true (0 alerts)"))
    else:
        rows.append(("/alerts", "FAIL", "alerts payload unavailable"))

    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8080")
    parser.add_argument("--max-queue-depth", type=int, default=50)
    args = parser.parse_args()

    _, hz, _ = fetch_probe(args.base_url, "/healthz")
    _, rz, _ = fetch_probe(args.base_url, "/readyz")
    _, mt, _ = fetch_probe(args.base_url, "/metrics")
    _, al, _ = fetch_probe(args.base_url, "/alerts")

    rows = evaluate_rule_checks(
        healthz=hz,
        readyz=rz,
        metrics=mt,
        alerts=al,
        max_queue_depth=args.max_queue_depth,
    )
    failed = any(status == "FAIL" for _, status, _ in rows)
    print("Check           Result  Detail")
    for name, status, detail in rows:
        print(f"{name:<15} {status:<6}  {detail}")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
