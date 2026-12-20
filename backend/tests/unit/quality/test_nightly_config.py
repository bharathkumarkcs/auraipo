"""Tests for nightly Makefile target and GitHub Actions workflow (T4 / P10.4)."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

REPO_ROOT = Path(__file__).resolve().parents[4]


@pytest.mark.unit
def test_makefile_has_nightly_target_with_all_gates_and_scorer() -> None:
    makefile = (REPO_ROOT / "Makefile").read_text(encoding="utf-8")
    assert "nightly:" in makefile
    nightly_section = makefile.split("nightly:", 1)[1]
    for required in (
        "pytest -q",
        "ruff check app tests",
        "black --check app tests",
        "mypy .",
        "tools/licence_gate.py",
        "tools/no_float_lint.py",
        "eval/scoring/quality_traps.py",
        "eval/scoring/run_draft_stub.py",
        "eval/scoring/build_scorecard.py",
    ):
        assert required in nightly_section, f"Missing {required} in Makefile nightly target"
    assert "gold_holdout" not in nightly_section
    assert "--holdout" not in nightly_section


@pytest.mark.unit
def test_nightly_workflow_runs_all_gates_and_frozen_pack_scorer() -> None:
    wf_path = REPO_ROOT / ".github" / "workflows" / "nightly.yml"
    raw = wf_path.read_text(encoding="utf-8")
    parsed = yaml.safe_load(raw)
    assert isinstance(parsed, dict)
    on_section = parsed.get("on") or parsed.get(True)
    assert isinstance(on_section, dict)
    assert "schedule" in on_section
    assert "workflow_dispatch" in on_section

    for required in (
        "pytest -q",
        "ruff check app tests",
        "black --check app tests",
        "mypy .",
        "tools/licence_gate.py",
        "tools/no_float_lint.py",
        "eval/scoring/quality_traps.py",
        "eval/scoring/run_draft_stub.py",
        "eval/scoring/build_scorecard.py",
        "reports/scorecard.md",
        "reports/quality_traps.md",
    ):
        assert required in raw, f"Missing {required} in nightly.yml"
    assert "gold_holdout" not in raw
    assert "--holdout" not in raw
