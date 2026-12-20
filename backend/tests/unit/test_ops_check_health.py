"""Unit tests for P8 monitoring rules in ops/check_health.py using fake metrics and alerts."""

from __future__ import annotations

import importlib.util
from pathlib import Path
from typing import Any


def _load_check_health() -> Any:
    root = Path(__file__).resolve().parents[3]
    path = root / "ops" / "check_health.py"
    spec = importlib.util.spec_from_file_location("ops_check_health", path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _baseline() -> dict[str, Any]:
    return {
        "healthz": {"healthy": True},
        "readyz": {"ready": True},
        "metrics": {
            "queue": {"depth": 1, "failed": 0},
            "http": {"requests_total": 40, "errors_total": 0},
        },
        "alerts": {
            "healthy": True,
            "alerts": [],
            "checks": {
                "disk": {"ok": True, "used_pct": 25},
                "audit_chain": {"ok": True, "broken_deals": []},
                "provider_quota": {"status": "not_configured"},
            },
        },
    }


def test_p8_all_rules_pass_on_healthy_baseline() -> None:
    mod = _load_check_health()
    data = _baseline()
    rows = mod.evaluate_rule_checks(**data)
    assert all(status == "PASS" for _, status, _ in rows)


def test_p8_each_alert_rule_triggers_failure_independently() -> None:
    mod = _load_check_health()

    # 1. Queue depth exceeds limit
    q_bad = _baseline()
    q_bad["metrics"]["queue"]["depth"] = 75
    rows_q = dict((k, s) for k, s, _ in mod.evaluate_rule_checks(**q_bad, max_queue_depth=50))
    assert rows_q["queue"] == "FAIL"

    # 2. HTTP error rate >= 5%
    e_bad = _baseline()
    e_bad["metrics"]["http"] = {"requests_total": 100, "errors_total": 8}
    rows_e = dict((k, s) for k, s, _ in mod.evaluate_rule_checks(**e_bad))
    assert rows_e["error_rate"] == "FAIL"

    # 3. Disk >= 80%
    d_bad = _baseline()
    d_bad["alerts"]["checks"]["disk"] = {"ok": False, "used_pct": 88}
    rows_d = dict((k, s) for k, s, _ in mod.evaluate_rule_checks(**d_bad))
    assert rows_d["disk"] == "FAIL"

    # 4. Audit chain broken
    a_bad = _baseline()
    a_bad["alerts"]["checks"]["audit_chain"] = {"ok": False, "broken_deals": ["deal-1"]}
    a_bad["alerts"]["healthy"] = False
    a_bad["alerts"]["alerts"] = [{"code": "AUDIT_CHAIN_BROKEN"}]
    rows_a = dict((k, s) for k, s, _ in mod.evaluate_rule_checks(**a_bad))
    assert rows_a["audit_chain"] == "FAIL"
    assert rows_a["/alerts"] == "FAIL"

    # 5. Provider quota out / breaker open
    p_bad = _baseline()
    p_bad["alerts"]["checks"]["provider_quota"] = {
        "quota_out": True,
        "breaker_open": False,
    }
    p_bad["alerts"]["healthy"] = False
    p_bad["alerts"]["alerts"] = [{"code": "PROVIDER_QUOTA_OUT"}]
    rows_p = dict((k, s) for k, s, _ in mod.evaluate_rule_checks(**p_bad))
    assert rows_p["provider_quota"] == "FAIL"
