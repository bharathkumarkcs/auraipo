"""Deterministic sentence composition and Annex D.16 numeric evidence guard."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Literal

from app.outputs.advice_terms import ADVICE_TERMS
from app.trust.injection import scan_text


class NumericUnsupported(ValueError):
    """A sentence contains unsafe prose or a numeric claim without evidence."""


Badge = Literal["FACT", "CALC"]


@dataclass(frozen=True)
class EvidenceBlock:
    block_id: str
    badge: Badge
    value: Decimal | date
    unit: str
    source_id: str

    def __post_init__(self) -> None:
        if not self.block_id or not self.source_id or not self.unit:
            raise ValueError("Every numeric block needs an id, unit and source")
        if self.badge not in ("FACT", "CALC") or not isinstance(self.value, (Decimal, date)):
            raise ValueError("Numeric block must be a FACT or CALC Decimal/date")
        if isinstance(self.value, date) and self.unit != "date":
            raise ValueError("Date block needs date unit")
        if isinstance(self.value, Decimal) and not self.value.is_finite():
            raise ValueError("Numeric block value must be finite")


@dataclass(frozen=True)
class SourcedSentence:
    text: str
    block_ids: tuple[str, ...]
    source_ids: tuple[str, ...]
    badge: str = "AI DRAFT"


_WORDS = {
    "one": Decimal(1),
    "two": Decimal(2),
    "three": Decimal(3),
    "four": Decimal(4),
    "five": Decimal(5),
    "six": Decimal(6),
    "seven": Decimal(7),
    "eight": Decimal(8),
    "nine": Decimal(9),
    "ten": Decimal(10),
    "half": Decimal("0.5"),
    "quarter": Decimal("0.25"),
    "double": Decimal(2),
    "doubled": Decimal(2),
    "triple": Decimal(3),
    "tripled": Decimal(3),
}
_DATE = re.compile(r"(?<!\w)\d{4}-\d{2}-\d{2}(?!\w)")
_NUMBER = re.compile(r"(?<![\w.])-?\d[\d,]*(?:\.\d+)?(?:[eE][+-]?\d+)?%?(?!\w)")
_WORD = re.compile(r"\b(?:" + "|".join(_WORDS) + r")\b", re.IGNORECASE)
_PLACEHOLDER = re.compile(r"\{([A-Za-z][A-Za-z0-9_]*)\}")
_ADVICE = re.compile(r"\b(?:" + "|".join(ADVICE_TERMS) + r")\b", re.IGNORECASE)
_SUFFIX = re.compile(
    r"\s*(thousand|lakh|million|crore|days?|shares?|percent|times?|rupees?|inr|count)\b",
    re.IGNORECASE,
)
_CONTEXT = {
    "inr": r"issue size|revenue|profit|market cap(?:italisation)?|net worth|amount|fees?",
    "inr_per_share": r"per[ -]share|offer price|issue price|earnings per share",
    "ratio": r"growth|ratio|multiple",
    "days": r"days|duration",
    "shares": r"shares",
}


def _context_unit(prefix: str) -> str:
    clause = re.split(r"[.;!?]|\band\b", prefix.lower())[-1]
    matches = [
        unit for unit, pattern in _CONTEXT.items() if re.search(r"\b(?:" + pattern + r")\b", clause)
    ]
    return matches[0] if len(matches) == 1 else ""


def _explicit_unit(text: str, match: re.Match[str], raw: str) -> str:
    if raw.endswith("%"):
        return "percent"
    suffix = text[match.end() :]
    if re.match(r"\s*(?:(?:inr|rupees?)\s*)?(?:per\s+share|/share)\b", suffix, re.IGNORECASE):
        return "inr_per_share"
    if explicit := _SUFFIX.match(suffix):
        name = explicit[1].lower()
        return {
            "day": "days",
            "share": "shares",
            "rupee": "inr",
            "rupees": "inr",
            "time": "ratio",
            "times": "ratio",
        }.get(name, name)
    if re.search(r"(?:\bINR|₹)\s*$", text[: match.start()], re.IGNORECASE):
        return "inr"
    return "year" if re.fullmatch(r"(?:19|20|21)\d{2}", raw) else ""


def _numbers(text: str) -> list[tuple[Decimal, str]]:
    found: list[tuple[Decimal, str]] = []
    previous_end = 0
    for match in _NUMBER.finditer(text):
        raw = match.group().replace(",", "")
        unit = _explicit_unit(text, match, raw) or _context_unit(text[previous_end : match.start()])
        found.append((Decimal(raw.rstrip("%")), unit))
        previous_end = match.end()
    for match in _WORD.finditer(text):
        found.append((_WORDS[match.group().lower()], "ratio"))
    return found


def validate_prose(text: str) -> None:
    if _ADVICE.search(text) or scan_text(0, text):
        raise NumericUnsupported("UNSAFE_PROSE")


def validate_sentence(
    text: str, blocks: Mapping[str, EvidenceBlock], attached_ids: tuple[str, ...]
) -> None:
    """Reject unsafe prose and numeric tokens without a sourced FACT/CALC block."""
    validate_prose(text)
    attached: list[EvidenceBlock] = []
    for block_id in attached_ids:
        block = blocks.get(block_id)
        if block is None or not block.source_id:
            raise NumericUnsupported(f"Unknown or unsourced block: {block_id}")
        attached.append(block)
    masked = list(text)
    for match in _DATE.finditer(text):
        try:
            value_date = date.fromisoformat(match.group())
        except ValueError as exc:
            raise NumericUnsupported(f"NUMERIC_UNSUPPORTED: {match.group()}") from exc
        if not any(block.value == value_date and block.unit == "date" for block in attached):
            raise NumericUnsupported(f"NUMERIC_UNSUPPORTED: {value_date}")
        masked[match.start() : match.end()] = " " * (match.end() - match.start())
    for value, token_unit in _numbers("".join(masked)):
        if not any(
            token_unit and block.value == value and block.unit.lower() == token_unit
            for block in attached
        ):
            raise NumericUnsupported(f"NUMERIC_UNSUPPORTED: {value} {token_unit}")


def render_sentence(template: str, blocks: Mapping[str, EvidenceBlock]) -> SourcedSentence:
    """Fill only named numeric block placeholders, then validate the complete sentence."""
    block_ids: list[str] = []

    def replace(match: re.Match[str]) -> str:
        block_id = match.group(1)
        block = blocks.get(block_id)
        if block is None:
            raise NumericUnsupported(f"Unknown block: {block_id}")
        block_ids.append(block_id)
        return str(block.value)

    sentence = _PLACEHOLDER.sub(replace, template)
    ids = tuple(dict.fromkeys(block_ids))
    validate_sentence(sentence, blocks, ids)
    return SourcedSentence(sentence, ids, tuple(blocks[key].source_id for key in ids))


_ISO_DATE_ONLY = re.compile(r"\d{4}-\d{2}-\d{2}")


_ROW_SERIAL = re.compile(r"^\s*\d+\s*[.)]\s*")


def _passes_guard(text: str) -> bool:
    try:
        validate_sentence(text, {}, ())
    except NumericUnsupported:
        return False
    return True


def prose_label(field_key: str) -> str:
    """The field name to print in a note sentence.

    A row name read from a table can hold figures ("face value ₹2 each"). Those figures have no
    evidence block, so the row name is left out of the sentence; the Excel keeps the full key.
    The number check on the sentence itself does not change.
    """
    if _passes_guard(field_key):
        return field_key
    base, _, rest = field_key.partition("[")
    unnumbered = f"{base}[{_ROW_SERIAL.sub('', rest, count=1)}" if rest else field_key
    if _passes_guard(unnumbered):
        return unnumbered
    return f"{base} (a table row)" if _passes_guard(base) else "An accepted table fact"


def text_fact_sentence(
    field_key: str, text_value: str, block_id: str, source_id: str
) -> tuple[str, EvidenceBlock | None]:
    """Sentence for an accepted text fact that still passes the numeric guard.

    A date gets its own date evidence block. Other text is kept as written unless it holds
    figures the guard cannot source (an address, a registration number); then the sentence
    points to the cited page instead of repeating the figures. Unsafe wording still fails.
    """
    field_key = prose_label(field_key)
    if _ISO_DATE_ONLY.fullmatch(text_value):
        try:
            value = date.fromisoformat(text_value)
        except ValueError:
            value = None
        if value is not None:
            block = EvidenceBlock(block_id, "FACT", value, "date", source_id)
            return f"{field_key}: {text_value}.", block
    sentence = f"{field_key}: {text_value}."
    validate_prose(sentence)
    try:
        validate_sentence(sentence, {}, ())
    except NumericUnsupported:
        return f"{field_key}: accepted text with figures; see the cited page.", None
    return sentence, None
