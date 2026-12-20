"""Unit tests for Task A2: unit, period, basis on Candidate/Fact and unified prediction export."""

from __future__ import annotations

import json
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.extract.facts import extract_facts
from app.extract.facts_common import Fact
from app.extract.financials import extract_financials
from app.reading.types import Box, Column, PeriodKind, Row, Table
from app.reading.units import UnitInfo

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.scoring.ipo_scorer import score_ipo  # noqa: E402


def _synthetic_table() -> Table:
    box = Box(x0=10.0, top=100.0, x1=200.0, bottom=112.0)
    return Table(
        pages=(93,),
        columns=(
            Column(
                index=0,
                edge=120.0,
                header="June 30, 2026",
                period_end=date(2026, 6, 30),
                kind=PeriodKind.STUB,
            ),
            Column(
                index=1,
                edge=180.0,
                header="March 31, 2026",
                period_end=date(2026, 3, 31),
                kind=PeriodKind.FULL_YEAR,
            ),
        ),
        rows=(
            Row(
                label="Revenue from operations",
                values=(Decimal("100.50"), Decimal("400.00")),
                raw=("100.50", "400.00"),
                pdf_page_index=93,
                top=100.0,
                bottom=112.0,
                box=box,
                confidence=Decimal("0.99"),
            ),
            Row(
                label="Basic earnings per share",
                values=(Decimal("-1.25"), Decimal("5.50")),
                raw=("(1.25)", "5.50"),
                pdf_page_index=93,
                top=120.0,
                bottom=132.0,
                box=box,
                confidence=Decimal("0.99"),
            ),
            Row(
                label="Other income",
                values=(None, Decimal("10.00")),
                raw=("-", "10.00"),
                pdf_page_index=93,
                top=140.0,
                bottom=152.0,
                box=box,
                confidence=Decimal("0.99"),
            ),
        ),
        unit=UnitInfo(scale=Decimal(1000000), source="caption"),
        scope="restated_consolidated",
        caption=(
            "Restated Consolidated Statement of Profit and Loss",
            "(in ₹ million)",
        ),
    )


@pytest.mark.unit
def test_financial_candidates_carry_unit_period_basis_and_cell() -> None:
    res = extract_financials([_synthetic_table()])
    by_kp = {(c.key, c.period_end): c for c in res.candidates}

    rev_stub = by_kp[("fin.revenue_from_operations", date(2026, 6, 30))]
    assert rev_stub.unit == "INR million"
    assert rev_stub.period == "2026-06-30 (STUB)"
    assert rev_stub.basis == "Restated Consolidated"
    assert rev_stub.cell == "t0:r0:c0"

    rev_fy = by_kp[("fin.revenue_from_operations", date(2026, 3, 31))]
    assert rev_fy.period == "2026-03-31 (FULL_YEAR)"
    assert rev_fy.cell == "t0:r0:c1"

    eps = by_kp[("fin.eps_basic", date(2026, 3, 31))]
    assert eps.unit == "INR per share"
    assert eps.basis == "Restated Consolidated"


@pytest.mark.unit
def test_facts_carry_unit_period_and_basis() -> None:
    pages = [
        "THE OFFER\nOffer for Sale Up to 1,000,000 Equity Shares of face value of ₹2 each\n"
        "may allocate up to 60% of the QIB Portion to Anchor Investors\n",
        "Promoters (A)\nAlpha One 1,000 2.00 10.00 [●] [●]\nTotal (A) 1,000 2.00 10.00 [●] [●]\n"
        "Total (A+B+C+D) 1,000 10.00 [●] [●]\n",
        "Return on Net Worth\nMarch 31, 2026 12.50 1\n",
    ]
    got = {f.key: f for f in extract_facts(pages)}

    assert got["issue.face_value"].unit == "INR per share"
    assert got["issue.ofs_shares"].unit == "shares"
    assert got["issue.anchor_max_share_of_qib"].unit == "percent"
    assert got["holding.pre_offer_shares[Alpha One]"].unit == "shares"
    assert got["holding.pre_offer_shares[Alpha One]"].period == "pre-offer"
    assert got["holding.pre_offer_pct[Alpha One]"].unit == "percent"
    assert got["ratio.ronw_disclosed[2026-03-31]"].unit == "percent"
    assert got["ratio.ronw_disclosed[2026-03-31]"].period == "2026-03-31"


@pytest.mark.unit
def test_unified_prediction_export_matches_contract_and_scores_in_ipo_scorer(
    tmp_path: Path,
) -> None:
    from app.extract.prediction_export import (
        build_fact_predictions,
        build_financial_predictions,
        write_predictions_file,
    )

    res = extract_financials([_synthetic_table()])
    gold_csv = tmp_path / "SYN_gold.csv"
    gold_csv.write_text(
        "\n".join(
            [
                "id,key,value,unit,period,basis,pdf_page_index0,pdf_page_1based,"
                "printed_page,quote,type,note,status",
                "SYN-1,fin.revenue_from_operations,400.00,INR million,2026-03-31 (FULL_YEAR),"
                'Restated Consolidated,93,94,89,"Revenue from operations 400.00",'
                "money,,DRAFT_UNVERIFIED",
                "SYN-2,fin.other_income,NIL,INR million,2026-06-30 (STUB),Restated Consolidated,"
                '93,94,89,"Other income -",money,,DRAFT_UNVERIFIED',
                "SYN-3,issue.face_value,2,INR per share,,,88,89,84,"
                '"face value of ₹2 each",money,,DRAFT_UNVERIFIED',
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    gold_rows = [
        {
            "id": "SYN-1",
            "key": "fin.revenue_from_operations",
            "value": "400.00",
            "unit": "INR million",
            "period": "2026-03-31 (FULL_YEAR)",
            "basis": "Restated Consolidated",
            "pdf_page_index0": "93",
        },
        {
            "id": "SYN-2",
            "key": "fin.other_income",
            "value": "NIL",
            "unit": "INR million",
            "period": "2026-06-30 (STUB)",
            "basis": "Restated Consolidated",
            "pdf_page_index0": "93",
        },
        {
            "id": "SYN-3",
            "key": "issue.face_value",
            "value": "2",
            "unit": "INR per share",
            "period": "2026-06-30 (STUB)",
            "basis": "",
            "pdf_page_index0": "88",
        },
    ]
    fact_list = [
        Fact(
            "issue.face_value",
            "2",
            88,
            "face value of ₹2 each",
            unit="INR per share",
        )
    ]

    fin_preds = build_financial_predictions(gold_rows[:2], res.candidates)
    fact_preds = build_fact_predictions(gold_rows[2:], fact_list, key_map={})
    pred_path = tmp_path / "predictions_syn.json"
    write_predictions_file(pred_path, {**fin_preds, **fact_preds})

    payload = json.loads(pred_path.read_text(encoding="utf-8"))
    assert set(payload) == {"predictions"}
    assert set(payload["predictions"]) == {"SYN-1", "SYN-2", "SYN-3"}
    for row in payload["predictions"].values():
        assert set(row) == {
            "value",
            "unit",
            "period",
            "basis",
            "page",
            "cell",
            "status",
            "quote",
        }
    # A printed dash is a nil amount (as the app stores it), not "not disclosed" (blank or [●]).
    assert payload["predictions"]["SYN-2"]["status"] == "FOUND"
    assert payload["predictions"]["SYN-2"]["value"] == "NIL"

    report = score_ipo(gold_csv, pred_path, split="dev", ipo_name="SYNTHETIC")
    assert report.rows["SYN-1"].value == "MATCH"
    assert report.rows["SYN-1"].unit == "MATCH"
    assert report.rows["SYN-1"].period == "MATCH"
    assert report.rows["SYN-1"].basis == "MATCH"
    assert report.rows["SYN-1"].page == "MATCH"
    assert report.rows["SYN-2"].value == "MATCH"
    assert report.rows["SYN-3"].unit == "MATCH"
    assert report.rows["SYN-3"].page == "MATCH"
    for dim in ("unit", "period", "basis"):
        assert "NO_PREDICTION" not in report.dimension_totals[dim]


@pytest.mark.unit
def test_default_key_map_is_the_repository_gold_key_map() -> None:
    from app.extract.prediction_export import KEY_MAP_PATH, load_key_map

    assert KEY_MAP_PATH == ROOT / "fields" / "gold_key_map.yaml"
    assert load_key_map().get("valuation.ronw_pct") == "ratio.ronw_disclosed"


@pytest.mark.unit
def test_named_row_matches_when_the_key_adds_a_bracketed_alias() -> None:
    from app.extract.prediction_export import build_fact_predictions

    facts = [
        Fact(
            "offer.selling_shareholder_shares[Alpha Systems Private Limited]",
            "4998100",
            462,
            "Up to 4,998,100 Equity Shares",
            unit="shares",
        ),
        Fact(
            "holding.pre_offer_shares[Beta Advisory LLP]",
            "659700",
            119,
            "659,700 2.00 1.15",
            unit="shares",
        ),
    ]
    rows = [
        {
            "id": "S-1",
            "key": "offer.selling_shareholder_shares[Alpha Systems Private Limited "
            "(Alpha India)]",
            "period": "",
        },
        {
            "id": "S-2",
            "key": "holding.pre_offer_shares[Beta Advisory LLP (Promoter Group)]",
            "period": "",
        },
    ]
    preds = build_fact_predictions(rows, facts, key_map={})
    assert preds["S-1"]["value"] == "4998100"
    assert preds["S-2"]["value"] == "659700"


@pytest.mark.unit
def test_grand_total_row_matches_with_or_without_brackets() -> None:
    from app.extract.prediction_export import build_fact_predictions

    facts = [
        Fact(
            "holding.pre_offer_shares[Total (A+B+C+D)]",
            "32422600",
            120,
            "Total (A+B+C+D) 32,422,600 56.60",
            unit="shares",
        )
    ]
    rows = [{"id": "S-3", "key": "holding.pre_offer_shares[Total A+B+C+D]", "period": ""}]
    assert build_fact_predictions(rows, facts, key_map={})["S-3"]["value"] == "32422600"
