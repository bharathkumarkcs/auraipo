"""Tests for tools/gen_limitations.py."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "tools"))

import gen_limitations  # noqa: E402


@pytest.mark.unit
def test_gen_limitations_writes_not_measured_when_reports_missing(
    tmp_path: Path,
) -> None:
    (tmp_path / "docs").mkdir()
    doc = tmp_path / "docs" / "KNOWN_LIMITATIONS.md"
    doc.write_text(
        "# Known limitations\n\n"
        "<!-- BEGIN_MEASURED_RESULTS -->\nold\n<!-- END_MEASURED_RESULTS -->\n",
        encoding="utf-8",
    )
    changed = gen_limitations.update_limitations(tmp_path)
    assert changed is True
    text = doc.read_text(encoding="utf-8")
    assert (
        "| Mandatory fields found on the development document (Tonbo) | 95% | not measured |"
        in text
    )
    assert "| Processing time, upload to four outputs | none set | not measured |" in text


@pytest.mark.unit
def test_gen_limitations_reads_real_report_files_and_latency(tmp_path: Path) -> None:
    (tmp_path / "docs").mkdir()
    (tmp_path / "reports" / "bench").mkdir(parents=True)
    doc = tmp_path / "docs" / "KNOWN_LIMITATIONS.md"
    doc.write_text(
        "# Known limitations\n\n"
        "<!-- BEGIN_MEASURED_RESULTS -->\nold\n<!-- END_MEASURED_RESULTS -->\n",
        encoding="utf-8",
    )
    (tmp_path / "reports" / "latency.json").write_text(
        json.dumps(
            {
                "runs": [
                    {"measured_on": "synthetic", "stages": {"total": 0.5}},
                    {"measured_on": "tonbo_rhp.pdf", "stages": {"total": 4.2}},
                ]
            }
        ),
        encoding="utf-8",
    )
    gen_limitations.update_limitations(tmp_path)
    text = doc.read_text(encoding="utf-8")
    assert "0.5 seconds (`measured_on: synthetic`)" in text
    assert "4.2 seconds (`measured_on: tonbo_rhp.pdf`)" in text
    assert "not yet measured on a real offer document" not in text
