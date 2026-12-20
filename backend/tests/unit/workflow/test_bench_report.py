"""Tests for P10.1 real bench scorer."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

from eval.scoring.bench_report import score_bench_reports
from eval.scoring.fields import Prediction


def _write_key_map(path: Path, mapped_keys: list[str], unmapped_keys: list[str]) -> None:
    lines = ["mapped:"]
    for k in mapped_keys:
        lines.append(f"  {k}:")
        lines.append(f"    dictionary_key: {k}")
        lines.append("    confidence: EXACT")
    lines.append("unmapped:")
    for k in unmapped_keys:
        lines.append(f"  {k}: no Annex A key")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def test_scorer_exact_match_wrong_value_wrong_period_unmapped_and_not_disclosed(
    tmp_path: Path,
) -> None:
    """Task 3: exact match, wrong value, wrong period, unmapped key, and NOT_DISCLOSED."""
    gold = tmp_path / "gold.csv"
    gold.write_text(
        "id,key,value,unit,period,basis,pdf_page_index0,type,status\n"
        "G-1,fin.revenue,100.50,INR million,FY2026,Restated Consolidated,93,"
        "money,DRAFT_UNVERIFIED\n"
        "G-2,fin.pat,50.00,INR million,FY2026,Restated Consolidated,93,"
        "money,DRAFT_UNVERIFIED\n"
        "G-3,fin.ebitda,75.00,INR million,FY2026,Restated Consolidated,93,"
        "money,DRAFT_UNVERIFIED\n"
        "G-4,bs.cash_and_bank,12.00,INR million,FY2026,Restated Consolidated,91,"
        "money,DRAFT_UNVERIFIED\n"
        "G-5,issue.price_floor,NOT_DISCLOSED ([●]),INR,,,143,"
        "not_disclosed,DRAFT_UNVERIFIED\n",
        encoding="utf-8",
    )
    key_map = tmp_path / "gold_key_map.yaml"
    _write_key_map(
        key_map,
        mapped_keys=["fin.revenue", "fin.pat", "fin.ebitda", "issue.price_floor"],
        unmapped_keys=["bs.cash_and_bank"],
    )
    extract = tmp_path / "extract.json"
    extract.write_text(json.dumps({"hits": 0, "gold_values": 0, "by_field": {}}), encoding="utf-8")
    facts = tmp_path / "extract_facts.json"
    facts.write_text(
        json.dumps(
            {
                "hits": 1,
                "gold_rows": 1,
                "not_disclosed": ["issue.price_floor"],
                "page_agrees_with_gold": {"issue.price_floor": [143, 143]},
                "misses": [],
            }
        ),
        encoding="utf-8",
    )

    predictions = {
        "G-1": Prediction(
            Decimal("100.50"), "INR million", "FY2026", "Restated Consolidated", "93"
        ),
        "G-2": Prediction(Decimal("99.99"), "INR million", "FY2026", "Restated Consolidated", "93"),
        "G-3": Prediction(Decimal("75.00"), "INR million", "FY2025", "Restated Consolidated", "93"),
        "G-4": Prediction(Decimal("12.00"), "INR million", "FY2026", "Restated Consolidated", "91"),
    }

    report = score_bench_reports(
        gold, extract, facts, gold_key_map_path=key_map, predictions=predictions
    )

    # 1) Exact match across all 5 dimensions
    assert report.rows["G-1"].dimensions == {
        "value": "MATCH",
        "unit": "MATCH",
        "period": "MATCH",
        "basis": "MATCH",
        "page": "MATCH",
    }

    # 2) Wrong value
    assert report.rows["G-2"].value == "MISMATCH"
    assert report.rows["G-2"].period == "MATCH"

    # 3) Wrong period
    assert report.rows["G-3"].value == "MATCH"
    assert report.rows["G-3"].period == "MISMATCH"

    # 4) Unmapped key -> NO_MAPPING (never UNSURE)
    assert all(v == "NO_MAPPING" for v in report.rows["G-4"].dimensions.values())

    # 5) NOT_DISCLOSED scored separately
    assert report.rows["G-5"].value == "NOT_DISCLOSED_MATCH"
    assert report.rows["G-5"].page == "MATCH"
    assert report.not_disclosed_totals["match"] == 1
    assert report.disclosed_totals["match"] == 2
    assert report.disclosed_totals["mismatch"] == 1
    assert report.disclosed_totals["no_mapping"] == 1


def test_scorer_reads_p2_bench_json_with_key_map_and_page_order(tmp_path: Path) -> None:
    """P10.1: aggregate extract.json hits, extract_facts.json misses & [got, gold] pages."""
    gold = tmp_path / "gold.csv"
    gold.write_text(
        "id,key,value,unit,period,basis,pdf_page_index0,type,status\n"
        "A,fin.pat,10,INR million,FY2026,Restated Consolidated,93,money,DRAFT_UNVERIFIED\n"
        "B,issuer.legal_name,Tonbo Ltd,text,,,0,text,DRAFT_UNVERIFIED\n"
        "C,issue.face_value,2,INR,,,88,money,DRAFT_UNVERIFIED\n"
        "D,valuation.ronw_pct,12.5,percent,FY2026,,144,percent,DRAFT_UNVERIFIED\n"
        "E,bs.ppe,99,INR million,FY2026,Restated Consolidated,91,money,DRAFT_UNVERIFIED\n",
        encoding="utf-8",
    )
    key_map = tmp_path / "gold_key_map.yaml"
    _write_key_map(
        key_map,
        mapped_keys=[
            "fin.pat",
            "issuer.legal_name",
            "issue.face_value",
            "valuation.ronw_pct",
        ],
        unmapped_keys=["bs.ppe"],
    )
    extract = tmp_path / "extract.json"
    extract.write_text(
        json.dumps(
            {
                "hits": 2,
                "gold_values": 2,
                "by_field": {"fin.pat": "1/1", "bs.ppe": "1/1"},
                "misses": [],
            }
        ),
        encoding="utf-8",
    )
    facts = tmp_path / "extract_facts.json"
    facts.write_text(
        json.dumps(
            {
                "hits": 1,
                "gold_rows": 3,
                "rules": ["issuer.legal_name", "issue.face_value"],
                "not_disclosed": [],
                "page_agrees_with_gold": {
                    "issuer.legal_name": [0, 0],
                    "issue.face_value": [7, 88],
                },
                "misses": [
                    {
                        "id": "B",
                        "key": "issuer.legal_name",
                        "got": "FOUND: TONBO LTD",
                        "reason": "VALUE_DIFFERS",
                    },
                    {
                        "id": "D",
                        "key": "valuation.ronw_pct",
                        "got": "",
                        "reason": "NO_RULE",
                    },
                ],
            }
        ),
        encoding="utf-8",
    )

    report = score_bench_reports(gold, extract, facts, gold_key_map_path=key_map)
    assert report.rows["A"].value == "MATCH"
    assert report.rows["A"].unit == "NO_PREDICTION"
    assert report.rows["B"].value == "MISMATCH"
    assert report.rows["B"].page == "MATCH"
    assert report.rows["C"].value == "MATCH"
    assert report.rows["C"].page == "MISMATCH"
    assert report.rows["D"].value == "NO_PREDICTION"
    assert all(v == "NO_MAPPING" for v in report.rows["E"].dimensions.values())
