"""T-NUM / T-UNIT: number parser (Annex D.7) and unit detector (D.6). Decimal only."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.numbers import parse_number
from app.reading.units import UNIT_UNKNOWN, detect_unit


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "value", "negative"),
    [
        pytest.param("1,23,45,678.90", "12345678.90", False, id="T-NUM-01-indian-grouping"),
        pytest.param("12,345,678", "12345678", False, id="T-NUM-02-international-grouping"),
        pytest.param("(1,234.50)", "-1234.50", True, id="T-NUM-03-bracket-negative"),
        pytest.param("-1,234", "-1234", True, id="T-NUM-04-minus"),
        pytest.param("−1,234", "-1234", True, id="T-NUM-05-unicode-minus"),
        pytest.param("₹ 250", "250", False, id="T-NUM-06-rupee-sign"),
        pytest.param("Rs. 12.5", "12.5", False, id="T-NUM-07-rs-prefix"),
        pytest.param("INR 99", "99", False, id="T-NUM-08-inr-prefix"),
        pytest.param("362.65*", "362.65", False, id="T-NUM-09-star-footnote"),
        pytest.param("362.65[1]", "362.65", False, id="T-NUM-10-bracket-footnote"),
        pytest.param("362.65¹", "362.65", False, id="T-NUM-11-superscript-footnote"),
        pytest.param("१२,३४५", "12345", False, id="T-NUM-12-devanagari-digits"),
        pytest.param("0.35%", "0.35", False, id="T-NUM-13-percent"),
        pytest.param("1 234.5", "1234.5", False, id="T-NUM-14-space-inside"),
    ],
)
def test_parses_printed_numbers_to_decimal(raw: str, value: str, negative: bool) -> None:
    parsed = parse_number(raw)

    assert parsed is not None
    assert parsed.value == Decimal(value) and isinstance(parsed.value, Decimal)
    assert parsed.negative is negative and parsed.raw == raw


@pytest.mark.unit
@pytest.mark.parametrize(
    ("raw", "scale", "unit"),
    [
        pytest.param("1.5 Cr", Decimal(10_000_000), "cr", id="T-NUM-15-crore"),
        pytest.param("₹ 250 lakh", Decimal(100_000), "lakh", id="T-NUM-16-lakh"),
        pytest.param("Rs. 12.5 mn", Decimal(1_000_000), "mn", id="T-NUM-17-million"),
    ],
)
def test_inline_unit_words_are_returned_not_applied(raw: str, scale: Decimal, unit: str) -> None:
    parsed = parse_number(raw)

    assert parsed is not None and parsed.inline_scale == scale and parsed.unit == unit
    assert parsed.value in (Decimal("1.5"), Decimal("250"), Decimal("12.5"))


@pytest.mark.unit
@pytest.mark.parametrize("raw", ["NIL", "nil", "-", "–", "—"])
def test_nil_and_dash_have_no_value_and_are_never_zero(raw: str) -> None:
    """T-NUM-18: a dash is NULL unless the legend says otherwise (D.4 step 5)."""
    parsed = parse_number(raw)

    assert parsed is not None and parsed.value is None and parsed.is_dash_or_nil


@pytest.mark.unit
@pytest.mark.parametrize(
    "raw",
    [
        "1.2.3",
        "12,34,5",
        "1,2345",
        "abc",
        "12 apples",
        "",
        "   ",
        "1,234,56",
        "₹",
        "(1,234",
    ],
)
def test_malformed_numbers_are_rejected(raw: str) -> None:
    """T-NUM-19..: more than one decimal point, odd grouping, stray letters, empty."""
    assert parse_number(raw) is None


@pytest.mark.unit
def test_mojibake_rupee_is_stripped_and_flagged() -> None:
    parsed = parse_number("` 250")

    assert (
        parsed is not None and parsed.value == Decimal(250) and "MOJIBAKE_CURRENCY" in parsed.flags
    )


@pytest.mark.unit
def test_no_float_is_ever_produced() -> None:
    parsed = parse_number("0.1")

    assert parsed is not None and parsed.value is not None
    assert parsed is not None and parsed.value + Decimal("0.2") == Decimal("0.3")


@pytest.mark.unit
@pytest.mark.parametrize(
    ("lines", "scale", "source"),
    [
        pytest.param(
            ["(in ₹ million, unless otherwise stated)"],
            Decimal(1_000_000),
            "caption",
            id="T-UNIT-01",
        ),
        pytest.param(
            ["(All amounts are in Million of Indian Rupees, unless otherwise stated)"],
            Decimal(1_000_000),
            "caption",
            id="T-UNIT-02",
        ),
        pytest.param(["Rs. in lakhs"], Decimal(100_000), "caption", id="T-UNIT-03"),
        pytest.param(["(₹ in crore)"], Decimal(10_000_000), "caption", id="T-UNIT-04"),
        pytest.param(["(Rs. in thousands)"], Decimal(1_000), "caption", id="T-UNIT-05"),
        pytest.param(["(in INR)"], Decimal(1), "caption", id="T-UNIT-06"),
        pytest.param(
            ["(₹ in million, except share data)"],
            Decimal(1_000_000),
            "caption",
            id="T-UNIT-07",
        ),
    ],
)
def test_unit_is_found_in_the_caption(lines: list[str], scale: Decimal, source: str) -> None:
    info = detect_unit(lines)

    assert info.scale == scale and info.source == source and info.unit_canonical == "INR"
    assert info.flag is None


@pytest.mark.unit
def test_except_share_data_excludes_per_share_rows() -> None:
    info = detect_unit(["(₹ in million, except share data)"])

    assert info.excludes_per_share


@pytest.mark.unit
def test_document_note_is_used_when_no_caption_and_is_labelled_as_note() -> None:
    info = detect_unit(
        ["Particulars", "Revenue"],
        document_note="All figures are in ₹ millions unless otherwise stated",
    )

    assert info.scale == Decimal(1_000_000) and info.source == "note"


@pytest.mark.unit
def test_no_unit_means_unit_unknown_and_no_default_is_assumed() -> None:
    info = detect_unit(["Particulars", "Revenue 360.08"])

    assert info.scale is None and info.flag == UNIT_UNKNOWN and info.source is None


@pytest.mark.unit
def test_caption_wins_over_the_document_note() -> None:
    info = detect_unit(["(in ₹ crore)"], document_note="in ₹ million")

    assert info.scale == Decimal(10_000_000) and info.source == "caption"
