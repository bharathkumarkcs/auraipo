"""WS1: real gold files, provisional pre-fill and the honest scorer (ADR-0043).

Rows here are SYNTHETIC: they test the scoring rules only and never produce a reported number.
"""

from __future__ import annotations

import sys
from decimal import Decimal
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.extract.real_gold import (  # noqa: E402
    GOLD_COLUMNS,
    GoldError,
    GoldRow,
    Prediction,
    load_gold_csv,
    prefill_rows,
    render_report,
    same_value,
    score_document,
    write_gold_csv,
)

SHA = "SYNTHETIC" + "0" * 55


def _row(key: str, value: str, *, presence: str = "PRESENT", period: str = "",
         status: str = "VERIFIED", page: str = "3") -> GoldRow:  # fmt: skip
    return GoldRow(
        doc_sha256=SHA, dictionary_key=key, period=period, presence=presence, value=value,
        unit="TEXT", pdf_page=page, source="PERSON", status=status,
        verified_by="AB" if status == "VERIFIED" else "", note="SYNTHETIC",
    )  # fmt: skip


@pytest.mark.unit
@pytest.mark.parametrize(
    ("gold", "pred", "same"),
    [
        ("KFin Technologies Limited", "KFIN  TECHNOLOGIES LIMITED", True),
        ("Cecilia D'Souza", "Cecilia D’Souza", True),
        ("25,000.0", "25000", True),
        ("25000", "25000.5", False),
        ("Link Intime", "KFin", False),
    ],
)
def test_text_ignores_case_spacing_apostrophes_and_numbers_compare_as_decimal(
    gold: str, pred: str, same: bool
) -> None:
    assert same_value(gold, pred) is same


@pytest.mark.unit
def test_wrong_value_counts_double_and_blank_is_a_miss() -> None:
    gold = [
        _row("issuer.registrar", "KFin Technologies Limited"),
        _row("issuer.legal_name", "SYNTHETIC LIMITED"),
        _row("issue.lot_size", "21"),
    ]
    preds = [
        Prediction("issuer.registrar", "", "FOUND", "KFin Technologies Limited", 2),
        Prediction("issuer.legal_name", "", "FOUND", "OTHER LIMITED", 0),
    ]
    score = score_document("synthetic.pdf", "train", gold, preds)
    assert (score.correct, score.wrong, score.missed) == (1, 1, 1)
    assert score.precision == Decimal("0.5")
    assert score.coverage == Decimal(2) / Decimal(3)
    assert score.accuracy == Decimal(1) / Decimal(4)  # 1 / (1 + 1 + 2*1)
    assert score.page_wrong == 0  # registrar on pdf page 3 = page index 2


@pytest.mark.unit
def test_abstention_is_correct_only_when_gold_also_says_absent() -> None:
    gold = [
        _row("issue.price_band_floor", "", presence="NOT_IN_DOCUMENT_TYPE"),
        _row("issue.lot_size", "", presence="BLANK_IN_DOCUMENT"),
    ]
    preds = [Prediction("issue.lot_size", "", "FOUND", "21", 5)]
    score = score_document("synthetic.pdf", "train", gold, preds)
    assert score.correct_abstain == 1
    assert score.wrong == 1  # a value where the document prints a blank


@pytest.mark.unit
def test_provisional_rows_never_score() -> None:
    gold = [_row("issuer.registrar", "KFin Technologies Limited", status="PROVISIONAL")]
    preds = [Prediction("issuer.registrar", "", "FOUND", "KFin Technologies Limited", 2)]
    score = score_document("synthetic.pdf", "train", gold, preds)
    assert score.scored_rows == 0


@pytest.mark.unit
def test_period_must_match_for_financial_rows() -> None:
    gold = [_row("fin.pat", "100.5", period="2026-03-31")]
    preds = [
        Prediction("fin.pat", "2025-03-31", "FOUND", "100.5", 3),
        Prediction("fin.pat", "2026-03-31", "FOUND", "100.50", 3),
    ]
    assert score_document("s.pdf", "train", gold, preds).correct == 1


@pytest.mark.unit
def test_verified_row_needs_a_person_and_a_page(tmp_path: Path) -> None:
    bad = tmp_path / "bad.csv"
    row = _row("issuer.registrar", "KFin")
    write_gold_csv(bad, [GoldRow(**{**row.__dict__, "verified_by": ""})])
    with pytest.raises(GoldError, match="verified_by"):
        load_gold_csv(bad)


@pytest.mark.unit
def test_csv_round_trip_keeps_every_column(tmp_path: Path) -> None:
    path = tmp_path / "g.csv"
    rows = [
        _row("issuer.registrar", "KFin"),
        _row("fin.pat", "1.5", period="2026-03-31"),
    ]
    write_gold_csv(path, rows)
    assert path.read_text(encoding="utf-8").splitlines()[0] == ",".join(GOLD_COLUMNS)
    assert load_gold_csv(path) == rows


@pytest.mark.unit
def test_prefill_marks_every_row_provisional_with_its_reason() -> None:
    preds = [
        Prediction("issuer.registrar", "", "FOUND", "KFin", 1),
        Prediction("issuer.registrar", "", "FOUND", "KFin", 40),
        Prediction("issue.lot_size", "", "NOT_DISCLOSED", "", 0),
    ]
    rows = prefill_rows(SHA, "RHP", preds)
    by_key = {r.dictionary_key: r for r in rows}
    assert all(r.status == "PROVISIONAL" and not r.verified_by for r in rows)
    assert by_key["issuer.registrar"].source == "AGREEMENT"  # two pages print the same name
    assert by_key["issuer.registrar"].pdf_page == "2"
    assert by_key["issue.lot_size"].presence == "BLANK_IN_DOCUMENT"
    assert by_key["issuer.industry"].value == "" and "person" in by_key["issuer.industry"].note
    assert by_key["anchor.investors"].presence == "NOT_IN_DOCUMENT_TYPE"


@pytest.mark.unit
def test_report_keeps_splits_apart_and_says_when_nothing_is_verified() -> None:
    assert "No verified real gold yet" in render_report([])
    gold = [_row("issuer.registrar", "KFin")]
    preds = [Prediction("issuer.registrar", "", "FOUND", "KFin", 2)]
    text = render_report(
        [
            score_document("a.pdf", "train", gold, preds),
            score_document("b.pdf", "holdout", gold, []),
        ]
    )
    assert "| train |" in text and "| holdout |" in text
    assert "Quote only hold-out numbers" in text
