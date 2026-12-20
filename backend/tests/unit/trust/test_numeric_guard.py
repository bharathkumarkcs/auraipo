"""T-TRU-25..: numeric hallucination guard (Spec 11.3, Annex D.16)."""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest
from app.trust.numeric_guard import (
    NUMERIC_UNSUPPORTED,
    UNKNOWN_FACT_ID,
    Fact,
    GuardResult,
    Periods,
    check_sentence,
)

REV = Fact(
    id="fld-101",
    value=Decimal("3626500000"),
    display_scale=Decimal(10_000_000),
    precision=2,
)
YOY = Fact(id="calc-7", value=Decimal("0.2165"), is_ratio=True, precision=1)
LOTS = Fact(id="fld-5", value=Decimal(2))
PERIODS = Periods(years=frozenset({2025, 2026}), dates=frozenset({date(2026, 3, 31)}))


def guard(sentence: str, *facts: Fact, **kw: object) -> GuardResult:
    return check_sentence(sentence, facts, PERIODS, **kw)  # type: ignore[arg-type]


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param("Revenue was 362.65 crore {FACT:fld-101}.", id="T-TRU-25-display-scale"),
        pytest.param("Revenue was Rs 362.65 Cr in FY26.", id="T-TRU-26-cr-and-fy"),
        pytest.param("Revenue was 3,62,65,00,000 rupees.", id="T-TRU-27-canonical-value"),
        pytest.param(
            "Revenue rose 21.7% on FY25 (fld-101).",
            id="T-TRU-28-rounded-percent-of-ratio",
        ),
        pytest.param(
            "As at 31 March 2026 revenue was 362.65 crore.",
            id="T-TRU-29-date-in-periods",
        ),
    ],
)
def test_supported_sentences_pass(sentence: str) -> None:
    assert guard(sentence, REV, YOY).ok


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence",
    [
        pytest.param("Revenue was 36.265 crore.", id="T-TRU-30-x0.1"),
        pytest.param("Revenue was 3,626.5 crore.", id="T-TRU-31-x10"),
        pytest.param("Revenue was 362.7 crore.", id="T-TRU-32-wrong-rounding"),
        pytest.param("Revenue was 362.65 crore and profit 40 crore.", id="T-TRU-33-extra-number"),
        pytest.param("Revenue rose 21.8%.", id="T-TRU-34-wrong-percent"),
        pytest.param("Revenue in FY27 was 362.65 crore.", id="T-TRU-35-fy-not-in-periods"),
        pytest.param("Revenue in 2019 was 362.65 crore.", id="T-TRU-36-year-not-in-periods"),
        pytest.param(
            "As at 30 June 2026 revenue was 362.65 crore.",
            id="T-TRU-37-date-not-in-periods",
        ),
        pytest.param("Revenue tripled to 362.65 crore.", id="T-TRU-38-ratio-word-unsupported"),
    ],
)
def test_unsupported_numbers_reject_the_sentence(sentence: str) -> None:
    result = guard(sentence, REV, YOY)

    assert not result.ok
    assert result.reason == NUMERIC_UNSUPPORTED
    assert result.unsupported


@pytest.mark.unit
def test_t_tru_39_number_words_need_a_matching_fact() -> None:
    assert guard("The issue has two lots.", LOTS).ok
    assert not guard("The issue has three lots.", LOTS).ok


@pytest.mark.unit
def test_t_tru_40_fact_from_another_deal_is_rejected() -> None:
    result = guard("Revenue was 362.65 crore.", REV, known_ids={"fld-999"})

    assert not result.ok
    assert result.reason == UNKNOWN_FACT_ID


@pytest.mark.unit
def test_t_tru_41_sentence_with_no_numbers_passes() -> None:
    assert guard("The company operates in textiles.").ok


@pytest.mark.unit
def test_t_tru_42_only_attached_facts_count() -> None:
    assert not guard("Revenue was 362.65 crore.", YOY).ok  # REV exists but is not attached
