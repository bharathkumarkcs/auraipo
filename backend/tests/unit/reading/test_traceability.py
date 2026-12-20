"""Source traceability of read candidates: page exists, excerpt is on that page (SYNTHETIC)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.pipeline import ExtractedCandidate
from app.reading.traceability import measure_traceability

pytestmark = pytest.mark.unit

PAGES = ["Cover page", "Revenue from operations 18,487 13,448", "Other income 631 242"]


def _cand(key: str, page: int, excerpt: str, status: str = "FOUND") -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key,
        kind="financial",
        status=status,
        value_decimal=Decimal("1"),
        value_text=None,
        period_key="P",
        period_end=None,
        scope=None,
        unit_scale=None,
        page_index0=page,
        box=None,
        excerpt=excerpt,
        confidence=Decimal("0"),
    )


def test_a_candidate_whose_excerpt_is_on_its_page_is_traced() -> None:
    report = measure_traceability(
        [_cand("fin.revenue", 1, "Revenue from operations 18,487")], PAGES
    )
    assert (report.material, report.traced, report.untraced) == (1, 1, ())


def test_spacing_and_case_differences_do_not_break_the_trace() -> None:
    report = measure_traceability([_cand("fin.revenue", 1, "revenue  FROM operations")], PAGES)
    assert report.traced == 1


def test_an_excerpt_missing_from_its_page_is_untraced() -> None:
    report = measure_traceability([_cand("fin.other", 1, "Other income 631")], PAGES)
    assert report.traced == 0 and report.untraced == ("fin.other",)


def test_a_page_outside_the_document_is_untraced() -> None:
    report = measure_traceability([_cand("fin.x", 9, "Revenue")], PAGES)
    assert report.untraced == ("fin.x",)


def test_blank_and_not_disclosed_candidates_are_not_material() -> None:
    report = measure_traceability([_cand("fin.x", 0, "[●]", "NOT_DISCLOSED")], PAGES)
    assert report.material == 0 and report.rate is None


def test_rate_is_traced_over_material() -> None:
    cands = [_cand("a", 1, "Revenue from operations"), _cand("b", 2, "nothing here")]
    assert measure_traceability(cands, PAGES).rate == Decimal("0.5")


def test_stacked_columns_pass_when_every_word_and_number_is_on_the_page() -> None:
    pages = ["Peers\nZen Technologies Limited\nP/E\n54.10"]
    assert (
        measure_traceability(
            [_cand("peer.zen.pe", 0, "Zen Technologies Limited 54.10")], pages
        ).traced
        == 1
    )


def test_a_nil_fact_needs_only_its_page_to_exist() -> None:
    assert (
        measure_traceability([_cand("issue.fresh", 1, "Pure Offer for Sale", "NIL")], PAGES).traced
        == 1
    )
    assert (
        measure_traceability([_cand("issue.fresh", 7, "Pure Offer for Sale", "NIL")], PAGES).traced
        == 0
    )


def test_one_word_missing_from_the_page_is_untraced() -> None:
    assert (
        measure_traceability([_cand("a", 1, "Revenue from operations 99,999")], PAGES).traced == 0
    )


def test_an_excerpt_cut_mid_word_at_the_storage_limit_is_still_traced() -> None:
    head = "Registrar to the offer KFin Technologies Limited " + "Tel 040 6716 2222 " * 3
    page = [head + "1800 309 4001"]
    cut = (head + "1800 309 4")[:104]
    assert len(cut) >= 100
    assert measure_traceability([_cand("issuer.registrar", 0, cut)], page).traced == 1


def test_a_calculated_total_is_traced_when_every_printed_component_is_on_the_page() -> None:
    page = "Bank guarantees issued (SYNTHETIC) 10.00\nClaims not acknowledged as debt 2.30\n"
    excerpt = (
        "calculated, for review: Bank guarantees issued (SYNTHETIC) 10.00"
        " + Claims not acknowledged as debt 2.30"
    )
    report = measure_traceability([_cand("fin.contingent_liabilities", 0, excerpt)], [page])
    assert report.traced == 1


def test_a_calculated_total_with_a_component_missing_from_the_page_is_untraced() -> None:
    page = "Bank guarantees issued (SYNTHETIC) 10.00\n"
    excerpt = "calculated, for review: Bank guarantees issued (SYNTHETIC) 10.00 + Other claims 7.70"
    report = measure_traceability([_cand("fin.contingent_liabilities", 0, excerpt)], [page])
    assert report.traced == 0
