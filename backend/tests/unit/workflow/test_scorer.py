"""P10.1 hand-made SYNTHETIC predictions; no measured dataset claims."""

from decimal import Decimal
from pathlib import Path

from eval.scoring.fields import Prediction, score_gold_csv


def test_gold_csv_scores_each_dimension_without_tolerance(tmp_path: Path) -> None:
    gold = tmp_path / "SYNTHETIC_draft_gold.csv"
    gold.write_text(
        "id,value,unit,period,basis,page\n"
        "pat,52.90,INR_CRORE,FY2026,RESTATED,7\n"
        "revenue,100,INR_CRORE,FY2026,RESTATED,8\n",
        encoding="utf-8",
    )
    result = score_gold_csv(
        gold,
        {
            "pat": Prediction(Decimal("52.9"), "INR_CRORE", "FY2026", "RESTATED", "7"),
            "revenue": Prediction(Decimal("1000"), "INR_LAKH", "FY2025", "STANDALONE", "9"),
        },
    )
    assert result["pat"].all_match
    assert result["revenue"].matches == {
        "value": False,
        "unit": False,
        "period": False,
        "basis": False,
        "page": False,
    }


def test_draft_schema_page_and_text_are_scored_exactly(tmp_path: Path) -> None:
    gold = tmp_path / "SYNTHETIC_draft.csv"
    gold.write_text(
        "id,key,value,unit,period,basis,pdf_page_index0,status\n"
        "TON-001,issuer.name,SYNTHETIC LTD,,,,3,DRAFT_UNVERIFIED\n"
        "TON-002,issue.shares,57282100,shares,,,88,DRAFT_UNVERIFIED\n",
        encoding="utf-8",
    )
    result = score_gold_csv(
        gold,
        {
            "TON-001": Prediction("SYNTHETIC LTD", "", "", "", "3"),
            "TON-002": Prediction(Decimal("57282100"), "shares", "", "", "88"),
        },
    )
    assert result["TON-001"].all_match
    assert result["TON-002"].all_match
