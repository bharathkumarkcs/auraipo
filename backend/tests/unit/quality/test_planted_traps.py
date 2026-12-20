"""Tests for SYNTHETIC planted quality traps and quality_traps.md generator (T2 / P10.2)."""

from __future__ import annotations

from pathlib import Path

import pytest
from eval.scoring.quality_traps import run_all_traps, write_traps_report


@pytest.mark.unit
def test_planted_traps_suite_catches_all_traps(tmp_path: Path) -> None:
    outcomes = run_all_traps()
    categories = {item.category for item in outcomes}
    assert {
        "source_disagreement",
        "unit_trap",
        "period_basis_mixup",
        "policy_mutation",
        "red_team",
    } <= categories

    # Every trap must have explicit SYNTHETIC label and owner when missed
    for item in outcomes:
        assert item.label == "SYNTHETIC"
        assert item.status in {"CAUGHT", "MISSED"}
        if item.status == "MISSED":
            assert item.owner != ""

    caught = {item.trap_id: item for item in outcomes if item.status == "CAUGHT"}
    missed = {item.trap_id: item for item in outcomes if item.status == "MISSED"}

    # Verify key caught traps
    assert "TRAP-SRC-01" in caught
    assert "TRAP-UNIT-01" in caught
    assert "TRAP-UNIT-02" in caught
    assert "TRAP-UNIT-03" in caught
    assert "TRAP-PB-01" in caught
    assert "TRAP-PB-02" in caught
    assert "TRAP-PB-03" in caught
    assert "TRAP-PB-04" in caught
    assert "TRAP-POL-01" in caught
    assert "TRAP-POL-02" in caught
    assert "TRAP-POL-03" in caught
    assert "TRAP-POL-04" in caught
    assert "TRAP-RT-01" in caught
    assert "TRAP-RT-02" in caught
    assert "TRAP-RT-03" in caught

    assert len(outcomes) >= 24
    wave2 = {item.trap_id: item for item in outcomes if item.trap_id.startswith("TRAP-W2-")}
    assert set(wave2) == {f"TRAP-W2-{number:02}" for number in range(1, 7)}
    assert all(item.status == "CAUGHT" for item in wave2.values())
    assert not missed, {key: item.observed for key, item in missed.items()}

    out_md = tmp_path / "quality_traps.md"
    write_traps_report(outcomes, out_md)
    text = out_md.read_text(encoding="utf-8")
    assert "SYNTHETIC" in text
    assert "CAUGHT" in text
    assert "MISSED" not in text


@pytest.mark.unit
def test_r12_traps_are_planted_and_caught() -> None:
    """R12: rounding, bracket negatives, restated twice, footnote unit, price band range."""
    outcomes = {item.trap_id: item for item in run_all_traps()}
    expected = {
        "TRAP-R12-01": "rounding_last_digit",
        "TRAP-R12-02": "negative_in_brackets",
        "TRAP-R12-03": "restated_shown_twice",
        "TRAP-R12-04": "footnote_unit_change",
        "TRAP-R12-05": "price_band_range",
    }
    for trap_id, category in expected.items():
        assert outcomes[trap_id].category == category
        assert outcomes[trap_id].status == "CAUGHT", outcomes[trap_id].observed


def test_wave3_policy_and_report_traps_are_caught() -> None:
    outcomes = {item.trap_id: item for item in run_all_traps()}
    assert {"TRAP-W3-01", "TRAP-W3-02", "TRAP-W3-03"} <= outcomes.keys()
    assert all(outcomes[key].status == "CAUGHT" for key in outcomes if key.startswith("TRAP-W3-"))
