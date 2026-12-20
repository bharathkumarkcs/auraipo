"""Note section lines: one accepted fact each, with its own page, for the calculation period."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.api.note_sections import SECTION_LINES, section_claims
from app.outputs.note import Claim
from app.workflow.deal_access import AcceptedFactRecord

pytestmark = pytest.mark.unit


def _rec(
    key: str,
    period: str,
    *,
    number: str | None = None,
    text: str | None = None,
    page: int = 7,
    state: str = "ACCEPTED",
) -> AcceptedFactRecord:
    kind = period.split(":", 1)[0] if ":" in period else "STATIC"
    return AcceptedFactRecord(
        accepted_value_id=f"av:{key}|{period}", candidate_id="c", field_key=key, period_key=period,
        value_decimal=None if number is None else Decimal(number), value_text=text,
        unit_canonical="INR", basis="RESTATED", scope="CONSOLIDATED", document_id=None,
        file_name="rhp.pdf", pdf_page_index=page, printed_page_label=str(page), source_cell="c",
        as_on_date=None, state=state, period_kind=kind,
    )  # fmt: skip


def _skey(rec: AcceptedFactRecord) -> str:
    return rec.field_key if rec.period_key == "STATIC" else f"{rec.field_key}__{rec.period_key}"


def _fact_claim(rec: AcceptedFactRecord) -> Claim:
    text = (
        f"{rec.field_key} accepted value is {{value}} INR."
        if rec.value_decimal is not None
        else f"{rec.field_key}: {rec.value_text}."
    )
    return Claim(_skey(rec), text, "FACT", rec.file_name, rec.pdf_page_index,
                 rec.printed_page_label, rec.accepted_value_id, rec.value_decimal)  # fmt: skip


def _build(
    records: list[AcceptedFactRecord],
) -> tuple[dict[str, Claim], dict[str, str]]:
    claims = {_skey(r): _fact_claim(r) for r in records}
    ids = {_skey(r): _skey(r).replace(".", "_") for r in records if r.value_decimal is not None}
    return section_claims(records, claims, ids)


def test_revenue_line_uses_the_latest_full_year_and_its_own_page() -> None:
    records = [
        _rec(
            "fin.revenue_from_operations",
            "FULL_YEAR:2026-03-31",
            number="3626.48",
            page=93,
        ),
        _rec(
            "fin.revenue_from_operations",
            "FULL_YEAR:2025-03-31",
            number="4690.80",
            page=93,
        ),
        _rec("fin.revenue_from_operations", "STUB:2026-06-30", number="360.08", page=333),
        _rec("fin.pat", "FULL_YEAR:2026-03-31", number="508.80", page=94),
    ]

    claims, ids = _build(records)

    revenue = claims["key_financials"]
    assert revenue.numeric_value == Decimal("3626.48") and revenue.pdf_page_index == 93
    assert revenue.text == "Revenue from operations: {value} INR."
    assert ids["key_financials"] == "fin_revenue_from_operations__FULL_YEAR:2026-03-31"
    assert claims["kf_pat"].pdf_page_index == 94


def test_text_lines_keep_the_accepted_words_under_a_plain_label() -> None:
    claims, _ = _build([_rec("issuer.promoters", "STATIC", text="A and B")])

    assert claims["promoter_background"].text == "Promoters named in the offer document: A and B."


def test_a_fact_not_accepted_gives_no_line() -> None:
    claims, _ = _build([_rec("issuer.promoters", "STATIC", text="A", state="PENDING")])

    assert "promoter_background" not in claims


def test_every_line_has_a_unique_key_and_a_label() -> None:
    keys = [line.key for line in SECTION_LINES]
    assert len(keys) == len(set(keys))
    assert all(line.label and line.fields for line in SECTION_LINES)


def test_issue_terms_anchor_and_rating_lines_are_available() -> None:
    keys = {line.key for line in SECTION_LINES}
    assert {
        "issue_open_date", "issue_close_date", "issue_lot_size", "issue_face_value",
        "issue_ofs_shares", "anchor_top5", "anchor_top10", "anchor_mf_share",
        "rating_agency", "rating_grade", "rating_outlook",
    } <= keys  # fmt: skip


def test_an_issue_term_line_cites_its_own_page() -> None:
    rec = _rec("issue.lot_size", "STATIC", number="20", page=12)
    claims, _ = _build([rec])
    assert claims["issue_lot_size"].pdf_page_index == 12


def test_no_line_label_holds_a_number_or_number_word() -> None:
    from app.outputs.numeric_guard import validate_prose, validate_sentence

    for line in SECTION_LINES:
        validate_sentence(f"{line.label}: Example.", {}, ())
        validate_prose(line.label)
