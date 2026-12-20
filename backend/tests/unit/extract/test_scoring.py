"""P3.2 scoring: gold rows against extractor candidates, exact Decimal equality."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.extract.financials import Candidate, Statement
from app.extract.scoring import GoldRow, gold_period_end, score
from app.reading.types import PeriodKind


def cand(
    key: str,
    value: Decimal | None,
    end: date | None,
    *,
    nil: bool = False,
    page: int = 93,
) -> Candidate:
    return Candidate(
        key=key, label="x", value=value, is_nil=nil, period_end=end, period_kind=PeriodKind.UNKNOWN,
        page_index=page, row_top=Decimal("0"), unit_scale=1_000_000, scope=None,
        statement=Statement.PNL, raw="",
    )  # fmt: skip


@pytest.mark.unit
def test_gold_period_labels_map_to_period_end_dates() -> None:
    assert gold_period_end("Q1 FY2027 (3 months, stub, not annualised)") == date(2026, 6, 30)
    assert gold_period_end("FY2026 (year to 2026-03-31)") == date(2026, 3, 31)
    assert gold_period_end("FY2024") == date(2024, 3, 31)
    assert gold_period_end("pre-offer, as on RHP date") is None


@pytest.mark.unit
def test_hits_misses_and_reasons() -> None:
    end = date(2026, 3, 31)
    gold = [
        GoldRow("fin.a", "10.00", end, 93),  # hit
        GoldRow("fin.b", "NIL", end, 93),  # hit as NIL
        GoldRow("fin.c", "5.00", end, 93),  # value differs
        GoldRow("fin.d", "7.00", end, 93),  # no candidate
        GoldRow("fin.e", "NIL", end, 93),  # extractor has a number
    ]
    candidates = [
        cand("fin.a", Decimal("10.0"), end), cand("fin.b", None, end, nil=True),
        cand("fin.c", Decimal("5.01"), end), cand("fin.e", Decimal("1"), end),
    ]  # fmt: skip

    result = score(gold, candidates)

    assert result.total == 5 and result.hits == 2
    reasons = {m.key: m.reason for m in result.misses}
    assert reasons == {
        "fin.c": "VALUE_DIFFERS",
        "fin.d": "NOT_EXTRACTED",
        "fin.e": "NIL_MISMATCH",
    }
    assert result.by_key["fin.a"] == (1, 1)
    assert result.by_period[end] == (2, 5)
