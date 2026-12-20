"""T-TRU-01..24: citation verifier (Spec 11.1, 11.2)."""

from __future__ import annotations

from typing import Any

import pytest
from app.trust.citation import (
    Candidate,
    EvidenceChunk,
    FailureReason,
    normalise,
    quote_on_page,
    value_in_quote,
    verify_all,
    verify_candidate,
)

PAGE_41 = "Restated Consolidated Statement\nRevenue from operations   362.65   298.10\n(Rs. in crore)"  # noqa: E501
PAGE_42 = "Profit after tax (12.40) for the year. Return on net worth 12.5% for FY26."
CHUNKS = {
    "ev-1": EvidenceChunk(
        evidence_id="ev-1", page_start=41, page_end=42, pages={41: PAGE_41, 42: PAGE_42}
    ),
}


def cand(**over: object) -> Candidate:
    base: dict[str, Any] = {
        "field_key": "rev_fy26",
        "value_text": "362.65",
        "unit_text": "Rs. in crore",
        "quote": "Revenue from operations 362.65 298.10",
        "page_marker": 41,
        "evidence_id": "ev-1",
    }
    base.update(over)
    return Candidate(**base)


@pytest.mark.unit
def test_t_tru_01_valid_candidate_passes() -> None:
    verdict = verify_candidate(cand(), CHUNKS)
    assert verdict.ok and verdict.reason is None


@pytest.mark.unit
@pytest.mark.parametrize(
    ("over", "reason"),
    [
        pytest.param(
            {"evidence_id": "ev-9"},
            FailureReason.UNKNOWN_EVIDENCE_ID,
            id="T-TRU-02-unknown-id",
        ),
        pytest.param(
            {"page_marker": 99},
            FailureReason.PAGE_OUT_OF_RANGE,
            id="T-TRU-03-page-after-range",
        ),
        pytest.param(
            {"page_marker": 40},
            FailureReason.PAGE_OUT_OF_RANGE,
            id="T-TRU-04-page-before-range",
        ),
        pytest.param(
            {"page_marker": None},
            FailureReason.PAGE_OUT_OF_RANGE,
            id="T-TRU-05-no-page",
        ),
        pytest.param(
            {"page_marker": 42},
            FailureReason.QUOTE_NOT_ON_PAGE,
            id="T-TRU-06-quote-on-other-page",
        ),
        pytest.param(
            {"quote": "Revenue from operations 999.99"},
            FailureReason.QUOTE_NOT_ON_PAGE,
            id="T-TRU-07-invented-quote",
        ),
        pytest.param({"quote": None}, FailureReason.QUOTE_NOT_ON_PAGE, id="T-TRU-08-no-quote"),
        pytest.param(
            {"quote": "Revenue from"},
            FailureReason.VALUE_NOT_IN_QUOTE,
            id="T-TRU-09-quote-without-value",
        ),
        pytest.param(
            {"value_text": "36.265"},
            FailureReason.VALUE_NOT_IN_QUOTE,
            id="T-TRU-10-x0.1-error",
        ),
        pytest.param(
            {"value_text": "3626.5"},
            FailureReason.VALUE_NOT_IN_QUOTE,
            id="T-TRU-11-x10-error",
        ),
        pytest.param(
            {"value_text": None},
            FailureReason.NOT_AVAILABLE,
            id="T-TRU-12-missing-value",
        ),
    ],
)
def test_candidate_is_dropped_with_reason(over: dict[str, object], reason: FailureReason) -> None:
    verdict = verify_candidate(cand(**over), CHUNKS)

    assert not verdict.ok
    assert verdict.reason is reason


@pytest.mark.unit
def test_t_tru_13_quote_is_not_matched_by_prefix_of_a_longer_invented_quote() -> None:
    assert quote_on_page("Revenue from operations 362.65", PAGE_41)
    assert not quote_on_page("Revenue from operations 362.65 and rising fast", PAGE_41)


@pytest.mark.unit
def test_t_tru_14_whitespace_and_typographic_punctuation_are_normalised() -> None:
    page = "Net worth – as at March 31, 2026:   “120.00”"
    assert quote_on_page('Net worth - as at March 31, 2026: "120.00"', page)
    assert normalise("a  b\n\nc") == "a b c"


@pytest.mark.unit
def test_t_tru_15_digits_are_never_normalised_away() -> None:
    assert not quote_on_page("Revenue 36265", "Revenue 362.65")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("value", "unit", "quote", "expected"),
    [
        pytest.param(
            "1,23,456.78",
            None,
            "Total 1,23,456.78",
            True,
            id="T-TRU-16-indian-grouping",
        ),
        pytest.param(
            "(12.40)",
            None,
            "Profit after tax (12.40) for the year",
            True,
            id="T-TRU-17-bracket-negative",
        ),
        pytest.param(
            "12.40",
            None,
            "Profit after tax (12.40) for the year",
            False,
            id="T-TRU-18-sign-matters",
        ),
        pytest.param(
            "362.65",
            "crore",
            "Revenue 36,265 lakh",
            True,
            id="T-TRU-19-scale-converted",
        ),
        pytest.param("362.65", "lakh", "Revenue 362.65 crore", False, id="T-TRU-20-wrong-scale"),
        pytest.param(
            "12.5%",
            None,
            "Return on net worth 12.5% for FY26",
            True,
            id="T-TRU-21-percent",
        ),
        pytest.param(
            "12.5%",
            None,
            "Return on net worth 12.5 for FY26",
            False,
            id="T-TRU-22-percent-needs-sign",
        ),
        pytest.param(
            "Mumbai",
            None,
            "Registered office at Mumbai, Maharashtra",
            True,
            id="T-TRU-23-text-value",
        ),
    ],
)
def test_value_must_occur_inside_the_quote_with_unit_and_scale(
    value: str, unit: str | None, quote: str, expected: bool
) -> None:
    assert value_in_quote(value, unit, quote) is expected


@pytest.mark.unit
def test_t_tru_24_missing_unit_is_reported_never_defaulted() -> None:
    verdict = verify_candidate(cand(unit_text=None), CHUNKS, required_context=("unit", "period"))

    assert verdict.ok
    assert verdict.missing_context == ("unit", "period")


@pytest.mark.unit
def test_verify_all_splits_kept_and_dropped_with_reasons() -> None:
    good, bad = cand(), cand(field_key="x", value_text="1.00")

    kept, dropped = verify_all([good, bad], CHUNKS)

    assert kept == [good]
    assert [(c.field_key, r) for c, r in dropped] == [("x", FailureReason.VALUE_NOT_IN_QUOTE)]
