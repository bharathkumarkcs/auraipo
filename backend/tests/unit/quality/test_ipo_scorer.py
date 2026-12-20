"""Tests for generic multi-IPO scorer (T1 / P10.1)."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest
from eval.scoring.ipo_scorer import main as scorer_main
from eval.scoring.ipo_scorer import score_ipo, write_score_outputs


def _write_key_map(path: Path, mapped: dict[str, str], unmapped: list[str]) -> None:
    lines = ["mapped:"]
    for gold_key, dict_key in mapped.items():
        lines.append(f"  {gold_key}:")
        lines.append(f"    dictionary_key: {dict_key}")
        lines.append("    confidence: EXACT")
    lines.append("unmapped:")
    for gold_key in unmapped:
        lines.append(f"  {gold_key}: no Annex A key")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _write_sample_gold(path: Path) -> None:
    rows = [
        "id,key,value,unit,period,basis,pdf_page_index0,pdf_page_1based,"
        "printed_page,quote,type,note,status",
        "SYN-1,fin.revenue,100.50,INR million,FY2026,Restated Consolidated,"
        '93,94,89,"Rev 100.50",money,,DRAFT_UNVERIFIED',
        "SYN-2,fin.pat,50.00,INR million,FY2026,Restated Consolidated,"
        '93,94,89,"PAT 50.00",money,,DRAFT_UNVERIFIED',
        "SYN-3,fin.ebitda,75.00,INR million,FY2026,Restated Consolidated,"
        '93,94,89,"EBITDA 75.00",money,,DRAFT_UNVERIFIED',
        'SYN-4,issue.face_value,2,INR per share,,,88,89,84,"FV 2",money,,DRAFT_UNVERIFIED',
        "SYN-5,bs.cash_and_bank,12.00,INR million,FY2026,Restated Consolidated,"
        '91,92,87,"Cash 12.00",money,,DRAFT_UNVERIFIED',
        "SYN-6,issue.price_floor,NOT_DISCLOSED ([●]),,,,143,144,139,"
        '"Price Band",not_disclosed,,DRAFT_UNVERIFIED',
        "SYN-7,issue.price_cap,not_disclosed,,,,143,144,139,"
        '"Price Band",not_disclosed,,DRAFT_UNVERIFIED',
    ]
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")


def _write_sample_predictions(path: Path) -> None:
    payload = {
        "predictions": {
            "SYN-1": {
                "value": "100.5",
                "unit": "INR million",
                "period": "FY2026",
                "basis": "Restated Consolidated",
                "page": "93",
                "cell": "R1C2",
            },
            "SYN-2": {
                "value": "99.99",
                "unit": "INR million",
                "period": "FY2026",
                "basis": "Restated Consolidated",
                "page": "93",
            },
            "SYN-3": {
                "value": "75.00",
                "unit": "INR million",
                "period": "FY2025",
                "basis": "Restated Consolidated",
                "page": "93",
            },
            "SYN-4": {
                "value": "2",
                "unit": "INR per share",
                "period": "",
                "basis": "",
                "page": "7",
            },
            "SYN-5": {
                "value": "12.00",
                "unit": "INR million",
                "period": "FY2026",
                "basis": "Restated Consolidated",
                "page": "91",
            },
            "SYN-6": {
                "value": "NOT_DISCLOSED",
                "unit": "",
                "period": "",
                "basis": "",
                "page": "143",
                "status": "NOT_DISCLOSED",
            },
            "SYN-7": {
                "value": "500",
                "unit": "INR per share",
                "period": "",
                "basis": "",
                "page": "143",
                "status": "FOUND",
            },
        }
    }
    path.write_text(json.dumps(payload), encoding="utf-8")


@pytest.mark.unit
def test_scorer_core_cases_and_field_groups(tmp_path: Path) -> None:
    gold = tmp_path / "SYNTHETIC_gold.csv"
    preds = tmp_path / "SYNTHETIC_preds.json"
    key_map = tmp_path / "gold_key_map.yaml"
    _write_sample_gold(gold)
    _write_sample_predictions(preds)
    _write_key_map(
        key_map,
        mapped={
            "fin.revenue": "fin.revenue_from_operations",
            "fin.pat": "fin.pat",
            "fin.ebitda": "fin.ebitda",
            "issue.face_value": "issue.face_value",
            "issue.price_floor": "issue.price_band_floor",
            "issue.price_cap": "issue.price_band_cap",
        },
        unmapped=["bs.cash_and_bank"],
    )

    report = score_ipo(gold, preds, split="dev", ipo_name="SYNTHETIC", gold_key_map_path=key_map)

    # Exact match across all 5 dimensions
    assert report.rows["SYN-1"].value == "MATCH"
    assert report.rows["SYN-1"].unit == "MATCH"
    assert report.rows["SYN-1"].period == "MATCH"
    assert report.rows["SYN-1"].basis == "MATCH"
    assert report.rows["SYN-1"].page == "MATCH"

    # Wrong value
    assert report.rows["SYN-2"].value == "MISMATCH"
    assert report.rows["SYN-2"].period == "MATCH"

    # Wrong period
    assert report.rows["SYN-3"].value == "MATCH"
    assert report.rows["SYN-3"].period == "MISMATCH"

    # Wrong page
    assert report.rows["SYN-4"].value == "MATCH"
    assert report.rows["SYN-4"].page == "MISMATCH"

    # Unmapped key
    assert report.rows["SYN-5"].value == "NO_MAPPING"
    assert report.rows["SYN-5"].unit == "NO_MAPPING"
    assert report.rows["SYN-5"].period == "NO_MAPPING"
    assert report.rows["SYN-5"].basis == "NO_MAPPING"
    assert report.rows["SYN-5"].page == "NO_MAPPING"

    # NOT_DISCLOSED scored separately (both Tonbo and HDB spellings)
    assert report.rows["SYN-6"].value == "NOT_DISCLOSED_MATCH"
    assert report.rows["SYN-7"].value == "NOT_DISCLOSED_MISMATCH"
    assert report.not_disclosed_totals == {
        "match": 1,
        "mismatch": 1,
        "no_prediction": 0,
        "no_mapping": 0,
    }
    assert report.disclosed_totals == {
        "match": 3,
        "mismatch": 1,
        "no_prediction": 0,
        "no_mapping": 1,
    }

    # Per-field-group accuracy
    assert report.group_stats["fin"].value_match == 2
    assert report.group_stats["fin"].value_mismatch == 1
    assert report.group_stats["fin"].disclosed_accuracy == Decimal("2") / Decimal("3")
    assert report.group_stats["bs"].unmapped_rows == 1
    assert report.group_stats["issue"].not_disclosed_rows == 2

    # Citation correctness: 6 mapped rows with page predictions, 5 matched (SYN-4 mismatched)
    assert report.citations.page_predicted == 6
    assert report.citations.page_matched == 5
    assert report.citations.page_correctness == Decimal("5") / Decimal("6")


@pytest.mark.unit
def test_holdout_writes_once_and_refuses_overwrite(tmp_path: Path) -> None:
    gold = tmp_path / "SYNTHETIC_holdout_gold.csv"
    preds = tmp_path / "SYNTHETIC_preds.json"
    _write_sample_gold(gold)
    _write_sample_predictions(preds)

    out_csv = tmp_path / "holdout_scores.csv"
    out_json = tmp_path / "holdout_scores.json"
    out_md = tmp_path / "holdout_scores.md"

    rc = scorer_main(
        [
            "--gold",
            str(gold),
            "--predictions",
            str(preds),
            "--ipo",
            "SYNTHETIC_HOLDOUT",
            "--holdout",
            "--out",
            str(out_csv),
            "--json-out",
            str(out_json),
            "--md-out",
            str(out_md),
        ]
    )
    assert rc == 0
    assert out_csv.exists()
    assert out_json.exists()
    assert out_md.exists()

    original_csv = out_csv.read_text(encoding="utf-8")

    # Second --holdout run targeting existing output must refuse overwrite
    rc_second = scorer_main(
        [
            "--gold",
            str(gold),
            "--predictions",
            str(preds),
            "--ipo",
            "SYNTHETIC_HOLDOUT",
            "--holdout",
            "--out",
            str(out_csv),
        ]
    )
    assert rc_second != 0
    assert out_csv.read_text(encoding="utf-8") == original_csv

    # Direct API call also refuses overwrite
    report = score_ipo(gold, preds, split="holdout", ipo_name="SYNTHETIC_HOLDOUT")
    with pytest.raises(FileExistsError):
        write_score_outputs(report, csv_out=out_csv)


@pytest.mark.unit
def test_dev_cannot_silently_score_gold_holdout_path(tmp_path: Path) -> None:
    holdout_dir = tmp_path / "gold_holdout"
    holdout_dir.mkdir()
    gold = holdout_dir / "SYNTHETIC_holdout.csv"
    preds = tmp_path / "SYNTHETIC_preds.json"
    _write_sample_gold(gold)
    _write_sample_predictions(preds)

    with pytest.raises(ValueError, match="holdout"):
        score_ipo(gold, preds, split="dev", ipo_name="SYNTHETIC_HOLDOUT")


@pytest.mark.unit
def test_scorer_supports_csv_predictions_and_no_key_map(tmp_path: Path) -> None:
    gold = tmp_path / "SYNTHETIC_gold.csv"
    _write_sample_gold(gold)
    preds_csv = tmp_path / "SYNTHETIC_preds.csv"
    preds_csv.write_text(
        "id,value,unit,period,basis,page\n"
        "SYN-1,100.50,INR million,FY2026,Restated Consolidated,93\n"
        "SYN-6,NOT_DISCLOSED,,,,143\n",
        encoding="utf-8",
    )

    report = score_ipo(gold, preds_csv, split="dev", ipo_name="SYNTHETIC_CSV")
    assert report.rows["SYN-1"].value == "MATCH"
    assert report.rows["SYN-5"].value == "NO_PREDICTION"
    assert report.rows["SYN-6"].value == "NOT_DISCLOSED_MATCH"
    assert report.rows["SYN-7"].value == "NOT_DISCLOSED_NO_PREDICTION"


@pytest.mark.unit
def test_bench_report_tracks_page_mismatches_groups_and_citations(
    tmp_path: Path,
) -> None:
    from eval.scoring.bench_report import score_bench_reports, write_real_scores_md

    gold = tmp_path / "gold.csv"
    gold.write_text(
        "id,key,value,unit,period,basis,pdf_page_index0,quote,type,status\n"
        "G-1,issue.face_value,2,INR per share,,,88,face value Rs 2,money,DRAFT_UNVERIFIED\n"
        "G-2,issuer.cin,U123,text,,,0,CIN U123,id,DRAFT_UNVERIFIED\n",
        encoding="utf-8",
    )
    key_map = tmp_path / "map.yaml"
    _write_key_map(
        key_map,
        mapped={"issue.face_value": "issue.face_value", "issuer.cin": "issuer.cin"},
        unmapped=[],
    )
    extract = tmp_path / "extract.json"
    extract.write_text(json.dumps({"hits": 0, "gold_values": 0, "by_field": {}}), encoding="utf-8")
    facts = tmp_path / "extract_facts.json"
    facts.write_text(
        json.dumps(
            {
                "hits": 2,
                "gold_rows": 2,
                "rules": ["issue.face_value", "issuer.cin"],
                "not_disclosed": [],
                "page_agrees_with_gold": {
                    "issue.face_value": [7, 88],
                    "issuer.cin": [0, 0],
                },
                "misses": [],
            }
        ),
        encoding="utf-8",
    )
    report = score_bench_reports(gold, extract, facts, gold_key_map_path=key_map)
    assert len(report.page_mismatches) == 1
    mm = report.page_mismatches[0]
    assert mm.field_id == "G-1"
    assert mm.gold_page == "88"
    assert mm.predicted_page == "7"
    assert mm.quote_on_predicted_page == "UNSURE"
    assert report.citations.page_matched == 1
    assert report.citations.page_predicted == 2
    assert report.group_stats["issue"].value_match == 1

    md_path = tmp_path / "scores.md"
    write_real_scores_md(report, md_path)
    text = md_path.read_text(encoding="utf-8")
    assert "Page Mismatches" in text
    assert "G-1" in text
    assert "Citation Correctness" in text


@pytest.mark.unit
@pytest.mark.parametrize(
    ("ipo", "gold"),
    [("tonbo", "tonbo_rhp_gold_draft.csv"), ("hdb", "hdb_drhp_gold_draft.csv")],
)
def test_scorer_reads_part1_prediction_export(ipo: str, gold: str) -> None:
    """R10: the scorer consumes Part 1's committed per-row export (CONTRACTS section 3)."""
    root = Path(__file__).resolve().parents[4]
    predictions = root / "reports" / "bench" / f"predictions_{ipo}.json"
    if not predictions.is_file():
        pytest.skip("Part 1 prediction export not present")
    report = score_ipo(root / "eval" / "gold" / gold, predictions, split="dev", ipo_name=ipo)
    assert report.disclosed_totals["no_mapping"] == 0
    assert report.disclosed_totals["match"] > 0
    assert sum(report.disclosed_totals.values()) + sum(report.not_disclosed_totals.values()) == len(
        report.rows
    )
