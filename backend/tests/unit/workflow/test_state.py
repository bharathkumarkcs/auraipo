"""P7.1 SYNTHETIC deal workflow tests."""

from datetime import UTC, datetime

import pytest
from app.errors import AppError
from app.workflow.state import DealWorkflow, diff_versions

NOW = datetime(2026, 12, 12, tzinfo=UTC)


def test_maker_checker_approver_and_history() -> None:
    flow = DealWorkflow("SYNTHETIC-deal")
    steps = [
        ("upload", "MAKER", "maker", True),
        ("parse_done", "SYSTEM", "worker", True),
        ("extraction_done", "SYSTEM", "worker", True),
        ("open_exceptions", "SYSTEM", "worker", True),
        ("review_complete", "MAKER", "maker", True),
        ("run_calculations", "SYSTEM", "worker", True),
        ("run_policy", "SYSTEM", "worker", True),
        ("build_note", "SYSTEM", "worker", True),
        ("submit_maker", "MAKER", "maker", True),
    ]
    for action, role, user, ready in steps:
        flow.transition(action, role, user, NOW, preconditions_met=ready)
    with pytest.raises(AppError):
        flow.transition("sign_checker", "CHECKER", "maker", NOW)
    flow.transition("sign_checker", "CHECKER", "checker", NOW)
    with pytest.raises(AppError):
        flow.transition("approve", "AI", "ai", NOW)
    flow.transition("approve", "APPROVER", "approver", NOW)
    assert flow.state == "IC_READY"
    assert len(flow.history) == 11
    assert all(record.before != record.after for record in flow.history)


def test_version_diff_and_stale_reset() -> None:
    flow = DealWorkflow("SYNTHETIC-deal")
    first = flow.version({"value": "50.88", "metric": "100"}, "initial", NOW)
    second = flow.version({"value": "52.9", "metric": "101"}, "source corrected", NOW)
    assert first.version == "v1.0" and second.version == "v1.1"
    assert diff_versions(first, second) == {
        "metric": ("100", "101"),
        "value": ("50.88", "52.9"),
    }
    flow.state = "CALCULATED"
    flow.transition("value_changed", "MAKER", "maker", NOW, reason="source corrected")
    assert flow.state == "REVIEW_REQUIRED"
    assert flow.stale is True
