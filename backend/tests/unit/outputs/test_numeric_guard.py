"""SYNTHETIC numeric guard cases for Annex D.16."""

from datetime import date
from decimal import Decimal

import pytest
from app.outputs.numeric_guard import (
    EvidenceBlock,
    NumericUnsupported,
    render_sentence,
    validate_sentence,
)


def blocks() -> dict[str, EvidenceBlock]:
    return {
        "rev": EvidenceBlock("rev", "FACT", Decimal("52.90"), "crore", "SYNTHETIC.RHP.p7"),
        "growth": EvidenceBlock("growth", "CALC", Decimal("2"), "ratio", "SYNTHETIC.FM-01"),
        "year": EvidenceBlock("year", "FACT", Decimal("2026"), "year", "SYNTHETIC.period"),
    }


def test_sourced_sentence_blocks() -> None:
    sentence = render_sentence("Revenue was {rev} crore in {year}.", blocks())
    assert sentence.text == "Revenue was 52.90 crore in 2026."
    assert sentence.source_ids == ("SYNTHETIC.RHP.p7", "SYNTHETIC.period")


def test_digit_word_and_year_checks() -> None:
    validate_sentence(
        "Revenue was 52.90 crore in 2026; it doubled.",
        blocks(),
        ("rev", "year", "growth"),
    )
    with pytest.raises(NumericUnsupported):
        validate_sentence("Revenue was 529.0 crore.", blocks(), ("rev",))
    with pytest.raises(NumericUnsupported):
        validate_sentence("Revenue was 52.90 crore in 2025.", blocks(), ("rev", "year"))


def test_missing_source_and_no_unattached_numbers() -> None:
    with pytest.raises(NumericUnsupported):
        validate_sentence("Revenue was 52.90 crore.", blocks(), ())
    with pytest.raises(ValueError, match="source"):
        EvidenceBlock("bad", "FACT", Decimal(1), "ratio", "")


def test_scientific_notation_and_dates_are_checked() -> None:
    with pytest.raises(NumericUnsupported):
        validate_sentence("Shares were 5e2.", blocks(), ())
    date_blocks = {
        "allotment": EvidenceBlock(
            "allotment", "FACT", date(2026, 10, 14), "date", "SYNTHETIC.anchor.p1"
        )
    }
    assert (
        render_sentence("Allotted on {allotment}.", date_blocks).text == "Allotted on 2026-10-14."
    )
    with pytest.raises(NumericUnsupported):
        validate_sentence("Allotted on 2026-10-15.", date_blocks, ("allotment",))


def test_money_unit_and_percent_cannot_borrow_wrong_block() -> None:
    with pytest.raises(NumericUnsupported):
        validate_sentence("Revenue was 52.90 lakh.", blocks(), ("rev",))
    with pytest.raises(NumericUnsupported):
        validate_sentence("Revenue rose 52.90%.", blocks(), ("rev",))


@pytest.mark.parametrize(
    "word", ["buy", "subscribe", "avoid", "recommend", "rating", "target price"]
)
def test_investment_advice_is_rejected_even_with_valid_amount(word: str) -> None:
    with pytest.raises(NumericUnsupported):
        validate_sentence(f"Revenue was 52.90 crore. {word}.", blocks(), ("rev",))
    validate_sentence("Revenue was 52.90 crore.", blocks(), ("rev",))


def test_bare_amount_needs_compatible_context() -> None:
    amounts = {
        "amount": EvidenceBlock("amount", "FACT", Decimal(50), "inr", "SYNTHETIC.amount"),
        "days": EvidenceBlock("days", "CALC", Decimal(50), "days", "SYNTHETIC.days"),
    }
    validate_sentence("Issue size is 50.", amounts, ("amount", "days"))
    validate_sentence("Inventory days were 50.", amounts, ("days",))
    with pytest.raises(NumericUnsupported):
        validate_sentence("The result was 50.", amounts, ("amount", "days"))


@pytest.mark.parametrize(
    ("sentence", "attached", "supported"),
    [
        ("Revenue 52.90 crore.", ("rev",), True),
        ("Revenue 52.9 crore.", ("rev",), True),
        ("Revenue 529 crore.", ("rev",), False),
        ("Revenue 5.29 crore.", ("rev",), False),
        ("Revenue 52.90 lakh.", ("rev",), False),
        ("Revenue 52.90%.", ("rev",), False),
        ("It doubled.", ("growth",), True),
        ("It tripled.", ("growth",), False),
        ("It was double.", ("growth",), True),
        ("It was triple.", ("growth",), False),
        ("It was two times.", ("growth",), True),
        ("It was one time.", ("growth",), False),
        ("In 2026.", ("year",), True),
        ("In 2025.", ("year",), False),
        ("Revenue 52.90 crore in 2026.", ("rev", "year"), True),
        ("Revenue 52.90 crore in 2025.", ("rev", "year"), False),
        ("Revenue 52.90 crore.", (), False),
        ("No numeric claim.", (), True),
        ("Shares 5e2.", (), False),
        ("Shares 5E+2.", (), False),
        ("Shares -5.", (), False),
        ("Shares 1,000.", (), False),
        ("Shares 0.5.", (), False),
        ("Growth 2.", ("growth",), True),
        ("Growth 3.", ("growth",), False),
        ("One claim in 2026.", ("year",), False),
        ("Two claims in 2026.", ("growth", "year"), True),
        ("Revenue 52.90 crore and growth 2.", ("rev", "growth"), True),
        ("Revenue 52.90 crore and growth 3.", ("rev", "growth"), False),
        ("Revenue 52.90 crore and growth 2 in 2026.", ("rev", "growth", "year"), True),
    ],
    ids=[f"T-NGD-{number:02}" for number in range(1, 31)],
)
def test_annex_h_numeric_guard(sentence: str, attached: tuple[str, ...], supported: bool) -> None:
    if supported:
        validate_sentence(sentence, blocks(), attached)
    else:
        with pytest.raises(NumericUnsupported):
            validate_sentence(sentence, blocks(), attached)
