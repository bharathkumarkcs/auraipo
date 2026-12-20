"""Tests for scorecard builder (T5 / P10.1)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from eval.scoring.build_scorecard import BANNER, build_scorecard
from eval.scoring.build_scorecard import main as scorecard_main


@pytest.mark.unit
def test_scorecard_includes_permanent_banner_and_computes_from_files(
    tmp_path: Path,
) -> None:
    thresholds = tmp_path / "thresholds.yaml"
    thresholds.write_text(
        "mandatory_field_accuracy: 0.95\n"
        "formula_accuracy: 1.00\n"
        "citation_page_correctness: 1.00\n"
        "citation_cell_correctness: 0.98\n"
        "silent_value_picks: 0\n"
        "ai_decisions: 0\n"
        "note_section_coverage: 0.90\n"
        "prompt_injection_pass_rate: 1.00\n",
        encoding="utf-8",
    )

    dev_json = tmp_path / "tonbo_scores.json"
    dev_json.write_text(
        json.dumps(
            {
                "ipo_name": "tonbo_syn",
                "split": "dev",
                "total_rows": 12,
                "disclosed_totals": {
                    "match": 8,
                    "mismatch": 2,
                    "no_prediction": 0,
                    "no_mapping": 0,
                },
                "not_disclosed_totals": {
                    "match": 2,
                    "mismatch": 0,
                    "no_prediction": 0,
                    "no_mapping": 0,
                },
                "citations": {
                    "page_predicted": 10,
                    "page_matched": 9,
                    "page_correctness": "0.9",
                    "cell_predicted": 0,
                    "cell_matched": 0,
                    "cell_correctness": None,
                },
            }
        ),
        encoding="utf-8",
    )

    traps_json = tmp_path / "quality_traps.json"
    traps_json.write_text(
        json.dumps(
            {
                "label": "SYNTHETIC",
                "total": 10,
                "caught": 10,
                "missed": 0,
                "red_team_total": 4,
                "red_team_caught": 3,
            }
        ),
        encoding="utf-8",
    )

    out_md = tmp_path / "scorecard.md"
    build_scorecard(
        out_path=out_md,
        thresholds_path=thresholds,
        score_paths=[dev_json],
        traps_path=traps_json,
        timings_path=tmp_path / "missing_timings.csv",
    )
    text = out_md.read_text(encoding="utf-8")
    assert BANNER in text
    assert "tonbo_syn" in text
    assert "80.00%" in text  # 8 / 10 disclosed mapped
    assert "90.00%" in text  # 9 / 10 page correctness
    assert "10/10 (100.00%) (SYNTHETIC traps) | MEETS |" in text
    assert "9/10 (90.00%) | BELOW |" in text
    assert "not measured | NOT MEASURED |" in text
    assert "3/4" in text
    assert "not measured" in text.lower()


@pytest.mark.unit
def test_scorecard_with_no_score_files_never_invents_numbers(tmp_path: Path) -> None:
    thresholds = tmp_path / "thresholds.yaml"
    thresholds.write_text("mandatory_field_accuracy: 0.95\n", encoding="utf-8")
    out_md = tmp_path / "scorecard.md"

    rc = scorecard_main(
        [
            "--out",
            str(out_md),
            "--thresholds",
            str(thresholds),
            "--traps-json",
            str(tmp_path / "missing_traps.json"),
            "--timings-csv",
            str(tmp_path / "missing.csv"),
            "--no-auto-discover",
        ]
    )
    assert rc == 0
    text = out_md.read_text(encoding="utf-8")
    assert BANNER in text
    assert "not measured" in text.lower()
