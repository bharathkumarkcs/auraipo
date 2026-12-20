"""Tests for productivity timing recorder and summary script (T3 / P10.3)."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from eval.scoring.productivity_timer import main as timer_main
from eval.scoring.productivity_timer import record_timing, summarise_csv


@pytest.mark.unit
def test_record_and_summarise_synthetic_timings(tmp_path: Path) -> None:
    csv_path = tmp_path / "SYNTHETIC_timings.csv"
    record_timing(
        csv_path,
        recorded_date="2026-12-13",
        operator="analyst_a",
        ipo_name="SYNTHETIC_IPO",
        mode="manual",
        ai_mode="n/a",
        stage="total",
        elapsed_seconds=Decimal("3600"),
        fields_completed=120,
        citations_verified=110,
        exceptions_count=4,
        status="MEASURED",
        notes="SYNTHETIC baseline run",
    )
    record_timing(
        csv_path,
        recorded_date="2026-12-13",
        operator="analyst_a",
        ipo_name="SYNTHETIC_IPO",
        mode="tool",
        ai_mode="off",
        stage="total",
        elapsed_seconds=Decimal("600"),
        fields_completed=120,
        citations_verified=120,
        exceptions_count=4,
        status="MEASURED",
        notes="SYNTHETIC tool run",
    )

    summary = summarise_csv(csv_path)
    assert len(summary.rows) == 2
    pair = summary.paired_by_ipo["SYNTHETIC_IPO"]
    assert pair.manual_seconds == Decimal("3600")
    assert pair.tool_seconds == Decimal("600")
    assert pair.saved_seconds == Decimal("3000")
    assert pair.speedup_ratio == Decimal("6.00")


@pytest.mark.unit
def test_empty_or_unpaired_csv_reports_not_measured(tmp_path: Path) -> None:
    csv_path = tmp_path / "empty_timings.csv"
    csv_path.write_text(
        "recorded_date,operator,ipo_name,mode,ai_mode,stage,elapsed_seconds,"
        "fields_completed,citations_verified,exceptions_count,status,notes\n",
        encoding="utf-8",
    )
    summary = summarise_csv(csv_path)
    assert summary.rows == ()
    assert summary.paired_by_ipo == {}

    md_out = tmp_path / "summary.md"
    rc = timer_main(["summary", "--csv", str(csv_path), "--md-out", str(md_out)])
    assert rc == 0
    assert "not measured" in md_out.read_text(encoding="utf-8").lower()


@pytest.mark.unit
def test_record_rejects_negative_seconds_and_invalid_mode(tmp_path: Path) -> None:
    csv_path = tmp_path / "bad.csv"
    with pytest.raises(ValueError, match="mode"):
        record_timing(
            csv_path,
            recorded_date="2026-12-13",
            operator="op1",
            ipo_name="SYNTHETIC_IPO",
            mode="auto_guess",
            ai_mode="off",
            stage="total",
            elapsed_seconds=Decimal("10"),
        )
    with pytest.raises(ValueError, match="elapsed_seconds"):
        record_timing(
            csv_path,
            recorded_date="2026-12-13",
            operator="op1",
            ipo_name="SYNTHETIC_IPO",
            mode="manual",
            ai_mode="n/a",
            stage="total",
            elapsed_seconds=Decimal("-1"),
        )
