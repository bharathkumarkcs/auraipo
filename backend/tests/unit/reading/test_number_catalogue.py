"""T-NUM-01..40: parsing printed numbers (Spec Annex D.7, Annex H). SYNTHETIC strings.

Indian and international grouping, brackets and minus signs, currency markers, mojibake rupee,
footnote markers, Devanagari digits, percentages, inline unit words (returned, never applied),
dash and NIL (no value, never zero), and malformed values that must be rejected.
"""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.numbers import parse_number

pytestmark = pytest.mark.unit

VALUES = [
    pytest.param("1,234.56", "1234.56", id="T-NUM-01-international-grouping"),
    pytest.param("12,34,567.89", "1234567.89", id="T-NUM-02-indian-grouping"),
    pytest.param("1,23,45,678", "12345678", id="T-NUM-03-indian-crore-grouping"),
    pytest.param("3,626.48", "3626.48", id="T-NUM-04-thousands"),
    pytest.param("360.08", "360.08", id="T-NUM-05-plain-decimal"),
    pytest.param("0.00", "0.00", id="T-NUM-06-zero-is-a-value"),
    pytest.param("(130.37)", "-130.37", id="T-NUM-07-bracket-negative"),
    pytest.param("-45.70", "-45.70", id="T-NUM-08-minus-negative"),
    pytest.param("−12.5", "-12.5", id="T-NUM-09-unicode-minus"),
    pytest.param("( 1,234.00 )", "-1234.00", id="T-NUM-10-bracket-with-spaces"),
    pytest.param("₹ 700", "700", id="T-NUM-11-rupee-sign"),
    pytest.param("Rs. 665", "665", id="T-NUM-12-rs-prefix"),
    pytest.param("INR 1,147.60", "1147.60", id="T-NUM-13-inr-prefix"),
    pytest.param("4,690.80*", "4690.80", id="T-NUM-16-star-footnote"),
    pytest.param("117.74#", "117.74", id="T-NUM-17-hash-footnote"),
    pytest.param("29.8[2]", "29.8", id="T-NUM-18-bracket-footnote"),
    pytest.param("36.2¹", "36.2", id="T-NUM-19-superscript-footnote"),
    pytest.param("५७,२८२", "57282", id="T-NUM-20-devanagari-grouped"),
    pytest.param("४००", "400", id="T-NUM-21-devanagari-plain"),
    pytest.param("1 234 567", "1234567", id="T-NUM-33-spaces-inside"),
]


@pytest.mark.parametrize(("raw", "value"), VALUES)
def test_printed_value_parses_to_the_exact_decimal(raw: str, value: str) -> None:
    parsed = parse_number(raw)
    assert parsed is not None and parsed.value == Decimal(value)
    assert isinstance(parsed.value, Decimal)
    assert parsed.negative is value.startswith("-")


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        pytest.param("`1,234", "1234", id="T-NUM-14-mojibake-backtick"),
        pytest.param("¢ 45", "45", id="T-NUM-15-mojibake-cent"),
    ],
)
def test_mojibake_rupee_is_stripped_and_flagged(raw: str, value: str) -> None:
    parsed = parse_number(raw)
    assert parsed is not None and parsed.value == Decimal(value)
    assert "MOJIBAKE_CURRENCY" in parsed.flags


@pytest.mark.parametrize(
    ("raw", "value"),
    [
        pytest.param("२५.२१%", "25.21", id="T-NUM-22-devanagari-percent"),
        pytest.param("19.55%", "19.55", id="T-NUM-23-percent"),
        pytest.param("(1.26)%", "-1.26", id="T-NUM-24-bracket-negative-percent"),
    ],
)
def test_percentages_keep_the_number_and_say_percent(raw: str, value: str) -> None:
    parsed = parse_number(raw)
    assert parsed is not None and parsed.is_percent
    assert parsed.value == Decimal(value)


@pytest.mark.parametrize(
    ("raw", "value", "unit", "scale"),
    [
        pytest.param("1,234 crore", "1234", "crore", 10_000_000, id="T-NUM-25-crore"),
        pytest.param("12.5 lakh", "12.5", "lakh", 100_000, id="T-NUM-26-lakh"),
        pytest.param("45 mn", "45", "mn", 1_000_000, id="T-NUM-27-mn"),
        pytest.param("3.2 billion", "3.2", "billion", 1_000_000_000, id="T-NUM-28-billion"),
        pytest.param("₹ 4,009.7 crore", "4009.7", "crore", 10_000_000, id="T-NUM-29-rupee-crore"),
    ],
)
def test_inline_unit_words_are_returned_not_applied(
    raw: str, value: str, unit: str, scale: int
) -> None:
    parsed = parse_number(raw)
    assert parsed is not None and parsed.value == Decimal(value)
    assert (parsed.unit, parsed.inline_scale) == (unit, Decimal(scale))


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("-", id="T-NUM-30-dash"),
        pytest.param("—", id="T-NUM-31-em-dash"),
        pytest.param("NIL", id="T-NUM-32-nil"),
    ],
)
def test_dash_and_nil_have_no_value_never_zero(raw: str) -> None:
    parsed = parse_number(raw)
    assert parsed is not None and parsed.is_dash_or_nil and parsed.value is None


@pytest.mark.parametrize(
    "raw",
    [
        pytest.param("", id="T-NUM-34-empty"),
        pytest.param("12,34", id="T-NUM-35-short-group"),
        pytest.param("1,2345", id="T-NUM-36-long-group"),
        pytest.param("12.34.56", id="T-NUM-37-two-decimal-points"),
        pytest.param("abc", id="T-NUM-38-words"),
        pytest.param("1,234,56", id="T-NUM-39-broken-last-group"),
        pytest.param("[●]", id="T-NUM-40-blank-placeholder"),
    ],
)
def test_malformed_values_are_rejected(raw: str) -> None:
    assert parse_number(raw) is None
