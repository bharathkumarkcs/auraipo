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


# A table header read as a row name can carry figures ("face value ₹2 each"). The note must still
# build: the figures in the name are left out of the sentence, and the number check is unchanged.
_FIGURE_KEY = (
    "holding.pre_offer_shares[Number of Equity Shares of face value ₹2 each 8. Example LLP]"
)


@pytest.mark.unit
def test_prose_label_keeps_a_plain_field_name() -> None:
    from app.outputs.numeric_guard import prose_label

    plain = "holding.pre_offer_pct[Example Holder]"
    assert prose_label(plain) == plain
    assert prose_label("holding.pre_offer_pct[1. Example Holder]") == (
        "holding.pre_offer_pct[Example Holder]"
    )
    assert prose_label("fin.pat") == "fin.pat"


@pytest.mark.unit
def test_prose_label_drops_a_row_name_that_holds_figures() -> None:
    from app.outputs.numeric_guard import prose_label

    label = prose_label(_FIGURE_KEY)
    assert "₹2" not in label
    assert label.startswith("holding.pre_offer_shares")
    validate_sentence(f"{label}: accepted.", {}, ())


@pytest.mark.unit
def test_text_fact_with_a_figure_bearing_name_still_passes_the_guard() -> None:
    sentence, block = text_fact_sentence(_FIGURE_KEY, "Example LLP", "b1", "src-1")
    assert block is None
    assert "₹2" not in sentence
    validate_sentence(sentence, {}, ())


@pytest.mark.unit
def test_figures_in_the_sentence_itself_are_still_rejected() -> None:
    with pytest.raises(NumericUnsupported):
        validate_sentence("Offer size is ₹2 crore.", {}, ())
