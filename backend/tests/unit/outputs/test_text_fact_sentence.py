"""Accepted text facts must not stop the note build when they contain a date or figures."""

from __future__ import annotations

from datetime import date

import pytest
from app.outputs.numeric_guard import (
    NumericUnsupported,
    text_fact_sentence,
    validate_sentence,
)


@pytest.mark.unit
def test_iso_date_text_gets_a_date_evidence_block_and_passes_the_guard() -> None:
    text, block = text_fact_sentence("issue.open_date", "2026-03-04", "blk", "acc-1")
    assert block is not None and block.value == date(2026, 3, 4) and block.unit == "date"
    validate_sentence(text, {"blk": block}, ("blk",))
    assert "2026-03-04" in text


@pytest.mark.unit
def test_plain_text_without_figures_is_kept_as_written() -> None:
    text, block = text_fact_sentence("issuer.legal_name", "Example Limited", "blk", "acc-1")
    assert block is None
    assert text == "issuer.legal_name: Example Limited."
    validate_sentence(text, {}, ())


@pytest.mark.unit
def test_text_with_unsourced_figures_points_to_the_page_instead_of_failing() -> None:
    text, block = text_fact_sentence(
        "issuer.registered_office", "Plot 12, Example Road, City 560001", "blk", "acc-1"
    )
    assert block is None
    assert "560001" not in text and "cited page" in text
    validate_sentence(text, {}, ())


@pytest.mark.unit
def test_advice_wording_in_text_still_fails() -> None:
    with pytest.raises(NumericUnsupported):
        text, _ = text_fact_sentence("issuer.note", "We recommend you buy", "blk", "acc-1")
        validate_sentence(text, {}, ())


@pytest.mark.unit
def test_credit_rating_field_key_is_not_advice_wording() -> None:
    text, block = text_fact_sentence("rating.grade", "AA-", "blk", "acc-1")
    assert block is None
    assert text == "rating.grade: AA-."


@pytest.mark.unit
@pytest.mark.parametrize(
    "sentence",
    [
        "Analysts give a buy rating.",
        "The rating of the stock is high.",
        "Ratings: strong.",
    ],
)
def test_rating_wording_in_prose_still_fails(sentence: str) -> None:
    from app.outputs.numeric_guard import validate_prose

    with pytest.raises(NumericUnsupported):
        validate_prose(sentence)
