"""Synthetic traps for the deterministic note sections (value in quote, quote on page, reviewer input)."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.outputs.note import Unavailable, build_note, load_template
from app.outputs.note_sections import plan_sections

ROOT = Path(__file__).resolve().parents[2]
PAGE = "Offer for Sale Up to 1,000 Equity Shares\n"
QUOTE = "Offer for Sale Up to 1,000 Equity Shares"


@dataclass(frozen=True)
class _Row:
    field_key: str
    page_index0: int
    excerpt: str
    value_decimal: Decimal | None
    value_text: str | None = None
    period_key: str = "STATIC"
    scope: str | None = None


def note_traps() -> list[tuple[str, str, str, str, str, bool]]:
    """Each item: id, category, description, expected, observed, caught."""
    wrong_value = plan_sections(
        [_Row("issue.ofs_shares", 0, QUOTE, Decimal(999))],
        [PAGE],
        [],
        file_name="SYNTHETIC",
    )
    wrong_page = plan_sections(
        [_Row("issue.ofs_shares", 0, QUOTE, Decimal(1000))],
        ["unrelated text"],
        [],
        file_name="S",
    )
    full = plan_sections(
        [_Row("issue.ofs_shares", 0, QUOTE, Decimal(1000))],
        [PAGE],
        [],
        file_name="SYNTHETIC",
    )
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    reasons = {
        key: Unavailable(key, "REVIEWER_INPUT", "synthetic reason")
        for section in template.sections
        for key in [k for _, k in section.table]
    }
    reason_note = build_note(template, {}, unavailable=reasons)
    return [
        (
            "TRAP-W4-01",
            "note_value_not_in_quote",
            "Parsed value 999 is not inside its quote",
            "dropped and listed",
            str(wrong_value.dropped),
            "issue_details" not in wrong_value.claims and bool(wrong_value.dropped),
        ),
        (
            "TRAP-W4-02",
            "note_quote_not_on_page",
            "Quote is not on the cited page",
            "dropped and listed",
            str(wrong_page.dropped),
            "issue_details" not in wrong_page.claims and bool(wrong_page.dropped),
        ),
        (
            "TRAP-W4-03",
            "note_reviewer_input_defaulted",
            "Proposal, exposure, addressee and author are reviewer inputs",
            "no claim, stated reason",
            str(sorted(full.unavailable)),
            all(k not in full.claims and k in full.unavailable for k in REVIEWER_KEYS),
        ),
        (
            "TRAP-W4-04",
            "note_reason_counted_as_populated",
            "Sections with only a stated reason",
            "strict coverage below with-reason coverage",
            f"{reason_note.section_coverage_percent} vs "
            f"{reason_note.section_coverage_with_reason_percent}",
            reason_note.section_coverage_percent
            < reason_note.section_coverage_with_reason_percent,
        ),
    ]


REVIEWER_KEYS = ("to", "from", "current_exposure", "proposal")
