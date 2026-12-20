"""Number parser (Annex D.7). Decimal only; never a float.

Accepts Indian and international grouping, bracket and minus negatives, currency markers,
footnote markers, Devanagari digits and inline unit words. A dash or NIL has no value (it is
NULL, not zero, unless the table legend says so; that decision belongs to the table reader).
"""

from __future__ import annotations

import re
from decimal import Decimal, InvalidOperation

from pydantic import BaseModel, ConfigDict

SCALE_WORDS: dict[str, Decimal] = {
    "cr": Decimal(10_000_000),
    "crore": Decimal(10_000_000),
    "crores": Decimal(10_000_000),
    "lakh": Decimal(100_000),
    "lakhs": Decimal(100_000),
    "lac": Decimal(100_000),
    "lacs": Decimal(100_000),
    "mn": Decimal(1_000_000),
    "million": Decimal(1_000_000),
    "millions": Decimal(1_000_000),
    "bn": Decimal(1_000_000_000),
    "billion": Decimal(1_000_000_000),
    "thousand": Decimal(1_000),
    "thousands": Decimal(1_000),
}
_UNIT_RE = re.compile(
    r"\s*\b(" + "|".join(sorted(SCALE_WORDS, key=len, reverse=True)) + r")\b\.?\s*$",
    re.IGNORECASE,
)
_DASHES = {"-", "–", "—", "−", "nil", "NIL", "Nil"}
_DEVANAGARI = {ord("०") + i: str(i) for i in range(10)}
_SUPERSCRIPTS = "¹²³⁰⁴⁵⁶⁷⁸⁹"
_FOOTNOTE = re.compile(r"\[\d+\]|[*#]+|[" + _SUPERSCRIPTS + r"]+")
_CURRENCY = re.compile(r"^\s*(?:₹|rs\.?|inr)\s*", re.IGNORECASE)
_MOJIBAKE = re.compile(r"^\s*[`´¢Δ‘]\s*")
_BODY = re.compile(r"^\d+(?:\.\d+)?$")
_INDIAN = re.compile(r"^\d{1,2}(?:,\d{2})*,\d{3}(?:\.\d+)?$")
_INTL = re.compile(r"^\d{1,3}(?:,\d{3})+(?:\.\d+)?$")


class ParsedNumber(BaseModel):
    model_config = ConfigDict(frozen=True)

    raw: str
    value: Decimal | None  # as printed, sign applied, scale NOT applied
    negative: bool = False
    is_percent: bool = False
    is_dash_or_nil: bool = False
    unit: str | None = None
    inline_scale: Decimal | None = None
    flags: tuple[str, ...] = ()


def _valid_body(body: str) -> bool:
    if _BODY.match(body):
        return True
    if "," not in body:
        return False
    return bool(_INDIAN.match(body) or _INTL.match(body))


def parse_number(raw: str) -> ParsedNumber | None:
    """Parse one printed value, or return None when it is not a well-formed number."""
    text = raw.strip().translate(_DEVANAGARI)
    if not text:
        return None
    if text in _DASHES:
        return ParsedNumber(raw=raw, value=None, is_dash_or_nil=True)
    flags: list[str] = []
    text = _FOOTNOTE.sub("", text).strip()
    if _MOJIBAKE.match(text) and not text.startswith(("(", "-")):
        text, flags = _MOJIBAKE.sub("", text), [*flags, "MOJIBAKE_CURRENCY"]
    text = _CURRENCY.sub("", text)
    unit_match = _UNIT_RE.search(text)
    unit = scale = None
    if unit_match:
        unit = unit_match.group(1).lower()
        scale = SCALE_WORDS[unit]
        text = text[: unit_match.start()]
    text = _CURRENCY.sub("", text.strip())
    percent = text.endswith("%")  # "(1.26)%": the sign may sit outside the brackets
    text = text.rstrip("%").strip()
    negative = False
    if text.startswith("(") and text.endswith(")"):
        negative, text = True, text[1:-1].strip()
    elif text.startswith(("-", "−")):
        negative, text = True, text[1:].strip()
    percent = percent or text.endswith("%")
    text = text.rstrip("%").strip()
    if re.fullmatch(r"\d+(?: \d{1,3})+(?:\.\d+)?", text):
        text = text.replace(" ", "")  # D.7: spaces inside numbers are stripped
    if not _valid_body(text):
        return None
    try:
        value = Decimal(text.replace(",", ""))
    except InvalidOperation:
        return None
    return ParsedNumber(
        raw=raw,
        value=-value if negative else value,
        negative=negative,
        is_percent=percent,
        unit=unit,
        inline_scale=scale,
        flags=tuple(flags),
    )
