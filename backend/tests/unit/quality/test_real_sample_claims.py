"""Item 5: claims for the real sample come only from cited candidates; coverage is honest.

Synthetic candidates only. Nothing is invented: a section with no candidate stays unpopulated.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from app.outputs.note import Claim, load_template
from app.reading.pipeline import ExtractedCandidate
from eval.scoring.real_sample_claims import (
    SECTION_REASONS,
    build_claims,
    measure_coverage,
)

ROOT = Path(__file__).resolve().parents[4]
TEMPLATE = load_template(ROOT / "templates/ic_note_mainboard.yaml")


def cand(
    key: str,
    text: str | None = None,
    number: str | None = None,
    page: int = 5,
    status: str = "FOUND",
) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key,
        kind="fact",
        status=status,
        value_decimal=None if number is None else Decimal(number),
        value_text=text,
        period_key="STATIC",
        period_end=None,
        scope=None,
        unit_scale=None,
        page_index0=page,
        box=None,
        excerpt=text or number or "",
        confidence=Decimal(0),
    )


@pytest.mark.unit
def test_company_profile_claim_cites_the_candidate_page() -> None:
    rows = (cand("issuer.legal_name", "Example Limited", page=3),)

    claims = build_claims(rows)

    assert "Example Limited" in claims["company_profile"].text
    assert claims["company_profile"].pdf_page_index == 3


@pytest.mark.unit
def test_no_candidate_gives_no_claim() -> None:
    assert build_claims(()) == {}


@pytest.mark.unit
def test_a_blank_printed_value_is_never_used_as_a_value() -> None:
    rows = (cand("issuer.legal_name", None, status="NOT_DISCLOSED"),)

    assert "company_profile" not in build_claims(rows)


@pytest.mark.unit
def test_the_listing_board_is_not_taken_for_a_list_of_directors() -> None:
    claims = build_claims((cand("issuer.board", "MAINBOARD"),))

    assert "other_directors" not in claims


@pytest.mark.unit
def test_every_claim_is_a_draft_with_a_citation() -> None:
    rows = (
        cand("issuer.legal_name", "Example Limited"),
        cand("issuer.promoters", "A One; B Two"),
        cand("cap.pre_issue_shares", number="1000", page=7),
    )

    claims = build_claims(rows)

    assert claims and all(isinstance(c, Claim) and c.badge == "AI DRAFT" for c in claims.values())
    assert all(c.file_name and c.evidence_id for c in claims.values())


@pytest.mark.unit
def test_strict_coverage_does_not_count_the_blank_human_section() -> None:
    claims = build_claims((cand("issuer.legal_name", "Example Limited"),))

    cov = measure_coverage(TEMPLATE, claims)

    assert "Recommendation Fields" not in cov.populated
    assert "Recommendation Fields" in cov.unpopulated


@pytest.mark.unit
def test_a_section_with_only_some_of_its_inputs_is_partial_not_populated() -> None:
    rows = (cand("valuation.peer_pe_average", number="80.5", page=9),)

    cov = measure_coverage(TEMPLATE, build_claims(rows))

    assert "Valuation and Peer Comparison" in cov.partial
    assert "Valuation and Peer Comparison" not in cov.populated


@pytest.mark.unit
def test_every_unpopulated_section_has_its_own_stated_reason() -> None:
    cov = measure_coverage(TEMPLATE, {})

    assert set(cov.unpopulated) == {s.title for s in TEMPLATE.sections}
    assert all(cov.unpopulated[t].startswith(SECTION_REASONS[t]) for t in cov.unpopulated)
    assert len(set(cov.unpopulated.values())) > 3


@pytest.mark.unit
def test_with_reasons_adds_only_sections_that_carry_a_reason() -> None:
    claims = build_claims((cand("issuer.legal_name", "Example Limited"),))

    cov = measure_coverage(TEMPLATE, claims)

    assert cov.total == len(TEMPLATE.sections)
    assert len(cov.populated) < cov.with_reasons <= cov.total
    assert cov.strict_percent < cov.with_reasons_percent


def _year(key: str, number: str, period_end: str, page: int) -> ExtractedCandidate:
    from datetime import date

    base = cand(key, number=number, page=page)
    return base.model_copy(
        update={
            "period_key": f"FULL_YEAR:{period_end}",
            "period_end": date.fromisoformat(period_end),
        }
    )


@pytest.mark.unit
def test_a_part_year_column_labelled_full_year_is_not_used_as_the_latest_year() -> None:
    rows = (
        _year("fin.revenue_from_operations", "3626.48", "2026-03-31", 93),
        _year("fin.revenue_from_operations", "4690.80", "2025-03-31", 93),
        _year("fin.revenue_from_operations", "360.08", "2026-06-30", 333),
    )

    claim = build_claims(rows)["key_financials"]

    assert "3626.48" in claim.text and "360.08" not in claim.text


def companion(key: str, value: str, page: int = 0) -> object:
    from app.extract.companion_documents import CompanionCandidate
    from app.vault.registry import DocType

    return CompanionCandidate(
        key=key,
        value=value,
        page_index=page,
        quote=f"{key} {value}",
        doc_type=DocType.PRICE_BAND_AD,
        source_rank=2,
        decimal_value=Decimal(value),
    )


@pytest.mark.unit
def test_each_placeholder_gets_its_own_cited_claim() -> None:
    rows = (
        cand("issuer.cin", "U00000KA2000PLC000000", page=1),
        cand("issuer.registered_office", "1 Example Road, Bengaluru", page=1),
        cand("issue.bid_open_date", "2026-10-15", page=2),
        cand("issue.bid_close_date", "2026-10-19", page=2),
        cand("issue.face_value", "2", page=88),
        cand("valuation.peer_pe_lowest", "45.70", page=144),
    )
    claims = build_claims(rows)
    assert claims["profile_cin"].pdf_page_index == 1
    assert "1 Example Road" in claims["profile_registered_office"].text
    assert "2026-10-15" in claims["issue_open_date"].text
    assert "45.70" in claims["peer_pe_lowest"].text
    assert claims["peer_pe_lowest"].pdf_page_index == 144


@pytest.mark.unit
def test_price_band_advert_fills_lot_size_and_market_cap_is_an_exact_calculation() -> None:
    rows = (cand("issue.lot_size", None, page=1, status="NOT_DISCLOSED"),)
    ads = (
        companion("issue.lot_size", "21"),
        companion("issue.price_band_cap", "700.00"),
        companion("cap.post_issue_shares", "57282100"),
        companion("val.pe_at_cap_disclosed", "78.83"),
        companion("issue.employee_discount_per_share", "65"),
    )
    claims = build_claims(rows, companions=ads)
    assert "21" in claims["issue_lot_size"].text
    assert claims["market_cap"].badge == "CALC"
    # 700.00 x 57,282,100 = 40,097,470,000 rupees = 40,097.47 INR million, exactly.
    assert claims["market_cap"].numeric_value == Decimal("40097.47")
    assert "78.83" in claims["post_issue_pe"].text
    assert "65" in claims["issue_employee_discount"].text


@pytest.mark.unit
def test_a_placeholder_printed_as_blank_in_the_rhp_alone_stays_empty() -> None:
    rows = (cand("issue.lot_size", None, page=1, status="NOT_DISCLOSED"),)
    assert "issue_lot_size" not in build_claims(rows)


@pytest.mark.unit
def test_unpopulated_reason_names_the_inputs_still_missing() -> None:
    rows = (cand("issuer.legal_name", "Example Limited", page=3),)
    coverage = measure_coverage(TEMPLATE, build_claims(rows))
    reason = coverage.unpopulated["Company and Industry Profile"]
    assert "profile_cin" in reason and "profile_registered_office" in reason
