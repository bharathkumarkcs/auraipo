"""Unit tests for Task A15: companion document readers, source ranks, and multi-doc candidates."""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from app.extract.field_dictionary import load_field_dictionary
from app.vault.registry import DEFAULT_TIERS, DocType

ROOT = Path(__file__).resolve().parents[4]
DICT = ROOT / "fields" / "field_dictionary.yaml"


@pytest.mark.unit
def test_companion_doc_types_and_source_ranks_exist_in_vault() -> None:
    assert DEFAULT_TIERS[DocType.ANCHOR_LETTER] == 3
    assert DEFAULT_TIERS[DocType.EXCHANGE_ISSUE_INFO] == 2
    assert DEFAULT_TIERS[DocType.POST_ANCHOR_PARAMETERS] == 2
    assert DEFAULT_TIERS[DocType.RATING_RATIONALE] == 5
    assert DEFAULT_TIERS[DocType.PRICE_BAND_AD] == 2


@pytest.mark.unit
def test_companion_fields_present_in_dictionary() -> None:
    dictionary = load_field_dictionary(DICT)
    for key in (
        "rating.agency",
        "rating.grade",
        "rating.outlook",
        "rating.date",
        "rating.validity",
        "anchor.post_anchor_shares",
    ):
        assert key in dictionary, f"missing dictionary key: {key}"


@pytest.mark.unit
def test_anchor_letter_reader_extracts_fields_and_marks_missing_not_found() -> None:
    from app.extract.companion_documents import read_companion_document

    pages = [
        "ANCHOR INVESTOR ALLOCATION INTIMATION\n"
        "Anchor Investor Bid/Offer Date: October 12, 2026\n"
        "Anchor Price: ₹ 210.00 per Equity Share\n",
        "Total Equity Shares Allocated to Anchor Investors: 1,500,000 Equity Shares\n"
        "Total Anchor Investor Allocation Amount: ₹ 315.00 million\n"
        "30 Days Lock-in Shares: 750,000 Equity Shares\n",
    ]
    out = read_companion_document(DocType.ANCHOR_LETTER, pages, document_id="doc-anchor")
    by_key = {c.key: c for c in out}

    assert by_key["anchor.total_shares"].value == "1500000"
    assert by_key["anchor.total_shares"].page_index == 1
    assert by_key["anchor.total_shares"].source == "RULE"
    assert by_key["anchor.total_shares"].source_rank == 3
    assert "1,500,000" in by_key["anchor.total_shares"].quote
    assert by_key["anchor.total_amount"].value == "315.00"
    assert by_key["anchor.price"].value == "210.00"
    assert by_key["anchor.price"].page_index == 0
    assert by_key["anchor.allotment_date"].value == "2026-10-12"
    assert by_key["anchor.lockin_30_shares"].value == "750000"
    # missing lockin_90_shares must be NOT_FOUND, never guessed
    assert by_key["anchor.lockin_90_shares"].status == "NOT_FOUND"
    assert by_key["anchor.lockin_90_shares"].value is None


@pytest.mark.unit
def test_exchange_issue_info_reader_extracts_issue_fields_and_not_found() -> None:
    from app.extract.companion_documents import read_companion_document

    pages = [
        "NATIONAL STOCK EXCHANGE ISSUE INFORMATION\n"
        "Listing Exchange: NSE, BSE\n"
        "Price Band: ₹ 190 to ₹ 200 per Equity Share\n"
        "Lot Size / Bid Lot: 75 Equity Shares\n"
        "Issue Open Date: October 14, 2026\n"
        "Issue Close Date: October 16, 2026\n"
        "Total Issue Size: ₹ 4,500.00 million\n",
    ]
    out = read_companion_document(DocType.EXCHANGE_ISSUE_INFO, pages, document_id="doc-ex")
    by_key = {c.key: c for c in out}

    assert by_key["issue.price_band_floor"].value == "190"
    assert by_key["issue.price_band_cap"].value == "200"
    assert by_key["issue.lot_size"].value == "75"
    assert by_key["issue.open_date"].value == "2026-10-14"
    assert by_key["issue.close_date"].value == "2026-10-16"
    assert by_key["issuer.listing_exchanges"].value == "NSE, BSE"
    assert by_key["issue.total_size_gross"].value == "4500.00"
    assert all(c.source == "RULE" and c.source_rank == 2 for c in out)
    assert "200" in by_key["issue.price_band_cap"].quote


@pytest.mark.unit
def test_post_anchor_parameters_reader_handles_present_and_missing() -> None:
    from app.extract.companion_documents import read_companion_document

    pages = [
        "POST-ANCHOR ISSUE PARAMETERS\n"
        "Post-Anchor Equity Shares: 12,000,000\n"
        "Anchor Allotment Shares: 1,500,000\n",
    ]
    out = read_companion_document(DocType.POST_ANCHOR_PARAMETERS, pages, document_id="doc-pa")
    by_key = {c.key: c for c in out}

    assert by_key["anchor.post_anchor_shares"].value == "12000000"
    assert by_key["anchor.total_shares"].value == "1500000"
    assert by_key["anchor.total_shares"].source_rank == 2
    assert by_key["anchor.price"].status == "NOT_FOUND"
    assert by_key["anchor.price"].value is None


@pytest.mark.unit
def test_rating_rationale_reader_extracts_grade_outlook_agency_date_and_validity() -> None:
    from app.extract.companion_documents import read_companion_document

    pages = [
        "CREDIT RATING RATIONALE\n"
        "Rating Agency: CRISIL Ratings Limited\n"
        "Rating Grade: CRISIL A+\n"
        "Rating Outlook: Stable\n"
        "Rating Date: September 20, 2026\n"
        "Validity: Valid up to September 19, 2027\n",
    ]
    out = read_companion_document(DocType.RATING_RATIONALE, pages, document_id="doc-rat")
    by_key = {c.key: c for c in out}

    assert by_key["rating.agency"].value == "CRISIL Ratings Limited"
    assert by_key["rating.grade"].value == "CRISIL A+"
    assert by_key["rating.outlook"].value == "Stable"
    assert by_key["rating.date"].value == "2026-09-20"
    assert "September 19, 2027" in (by_key["rating.validity"].value or "")
    assert all(c.source == "RULE" and c.source_rank == 5 for c in out)


@pytest.mark.unit
def test_price_band_ad_reader_and_multi_document_price_band_conflict() -> None:
    from app.conflicts.detector import detect_conflict
    from app.extract.companion_documents import collect_companion_candidates

    ex_pages = [
        "ISSUE INFORMATION\nPrice Band: ₹ 190 to ₹ 200 per Equity Share\n"
        "Lot Size: 75 Equity Shares\n"
    ]
    ad_pages = [
        "PRICE BAND ADVERTISEMENT\n"
        "Price Band: ₹ 195 to ₹ 205 per Equity Share\n"
        "Bid/Offer Opens On: October 14, 2026\n"
        "Bid/Offer Closes On: October 16, 2026\n"
        "Book Running Lead Managers: Alpha Capital Advisors Limited\n",
    ]
    candidates = collect_companion_candidates(
        [
            ("doc-ex", DocType.EXCHANGE_ISSUE_INFO, ex_pages),
            ("doc-ad", DocType.PRICE_BAND_AD, ad_pages),
        ]
    )
    caps = [c for c in candidates if c.key == "issue.price_band_cap" and c.status == "FOUND"]
    assert len(caps) == 2
    assert {c.value for c in caps} == {"200", "205"}
    ad_brlm = next(c for c in candidates if c.document_id == "doc-ad" and c.key == "issuer.brlm")
    assert ad_brlm.value == "Alpha Capital Advisors Limited"

    conflict_inputs = [c.to_conflict_candidate(f"cand-{idx}") for idx, c in enumerate(caps)]
    clean_inputs = [ci for ci in conflict_inputs if ci is not None]
    assert len(clean_inputs) == 2
    conflict = detect_conflict(clean_inputs)
    assert conflict is not None and conflict.kind == "VALUE" and conflict.status == "OPEN"
    assert {c.value for c in conflict.candidates} == {Decimal("200"), Decimal("205")}


@pytest.mark.unit
def test_hindi_scanned_price_band_ad_conflicts_with_english_ad() -> None:
    from app.conflicts.detector import detect_conflict
    from app.extract.companion_documents import collect_companion_candidates
    from app.reading.ocr import OcrWord, ocr_page

    class _HindiAdOcr:
        def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
            return [
                OcrWord(
                    text="मूल्य बैंड:",
                    x0=20,
                    top=20,
                    x1=110,
                    bottom=36,
                    conf=Decimal("0.91"),
                ),
                OcrWord(
                    text="₹ ४०० से ₹ ४२०",
                    x0=120,
                    top=20,
                    x1=260,
                    bottom=36,
                    conf=Decimal("0.90"),
                ),
            ]

    ocr_res = ocr_page(_HindiAdOcr(), b"png-bytes", dpi=150)
    hindi_pages = [ocr_res.ocr_text]
    english_pages = ["Price Band: INR 410 to INR 430 per Equity Share"]

    candidates = collect_companion_candidates(
        [
            ("doc-hi", DocType.PRICE_BAND_AD, hindi_pages),
            ("doc-en", DocType.PRICE_BAND_AD, english_pages),
        ]
    )
    floors = [c for c in candidates if c.key == "issue.price_band_floor" and c.status == "FOUND"]
    assert {c.value for c in floors} == {"400", "410"}

    conflict_inputs = [
        ci for ci in (c.to_conflict_candidate(f"c-{i}") for i, c in enumerate(floors)) if ci
    ]
    conflict = detect_conflict(conflict_inputs)
    assert conflict is not None and conflict.kind == "VALUE" and conflict.status == "OPEN"
    assert {c.value for c in conflict.candidates} == {Decimal("400"), Decimal("410")}


# A price band advertisement in the standard SEBI layout. Some PDF fonts print the rupee sign as a
# backtick, and long sentences wrap across lines. The values are SYNTHETIC.
_AD_STANDARD_LAYOUT = [
    "ANCHOR INVESTOR BIDDING DATE : TUESDAY, MARCH 3, 2026\n"
    "BID/OFFER OPENS ON : WEDNESDAY, MARCH 4, 2026\n"
    "BID/OFFER CLOSES ON : FRIDAY, MARCH 6, 2026\n"
    "PRICE BAND: `120.00 TO `126.00 PER EQUITY SHARE BEARING FACE VALUE OF `2 EACH.\n"
    "BIDS CAN BE MADE FOR A MINIMUM OF 118 EQUITY SHARES OF FACE VALUE OF ` 2 EACH\n"
    "AND IN MULTIPLES OF 118 EQUITY SHARES OF FACE VALUE OF `2 EACH THEREAFTER.\n"
    "THE PRICE TO EARNINGS (P/E RATIO) BASED ON DILUTED EPS FOR FISCAL 2026 FOR THE COMPANY AT THE"
    " UPPER END OF THE PRICE BAND IS 30.10\n"
    "TIMES AND AT THE LOWER END OF THE PRICE BAND IS 28.67 TIMES AS COMPARED TO THE AVERAGE"
    " INDUSTRY PEER GROUP P/E RATIO OF 31.00 TIMES.\n"
    "Offer for Sale 1,000,000 120.00* 1,000,000 126.00*\n"
    "Post-Offer market capitalization of the Company 9,500,000 1,140.00 9,500,000 1,197.00\n"
    "*Offer size has been calculated considering the employee discount of `6 per Equity Share.\n"
]


@pytest.mark.unit
def test_price_band_ad_reads_standard_layout_with_backtick_rupee_sign() -> None:
    from app.extract.companion_documents import read_price_band_ad

    found = {c.key: c for c in read_price_band_ad(_AD_STANDARD_LAYOUT) if c.status == "FOUND"}
    assert found["issue.price_band_floor"].decimal_value == Decimal("120.00")
    assert found["issue.price_band_cap"].decimal_value == Decimal("126.00")
    assert found["issue.price_band_cap"].detector_unit() == "INR_PER_SHARE"
    assert found["issue.lot_size"].decimal_value == Decimal("118")
    assert found["issue.lot_size"].detector_unit() == "SHARES"
    assert found["issue.open_date"].value == "2026-03-04"
    assert found["issue.close_date"].value == "2026-03-06"
    assert found["issue.anchor_bid_date"].value == "2026-03-03"


@pytest.mark.unit
def test_price_band_ad_reads_discount_pe_and_post_offer_shares() -> None:
    from app.extract.companion_documents import read_price_band_ad

    found = {c.key: c for c in read_price_band_ad(_AD_STANDARD_LAYOUT) if c.status == "FOUND"}
    assert found["issue.employee_discount_per_share"].decimal_value == Decimal("6")
    assert found["issue.employee_discount_per_share"].detector_unit() == "INR_PER_SHARE"
    assert found["val.pe_at_cap_disclosed"].decimal_value == Decimal("30.10")
    assert found["val.pe_at_floor_disclosed"].decimal_value == Decimal("28.67")
    assert found["val.pe_at_cap_disclosed"].detector_unit() == "TIMES"
    assert found["cap.post_issue_shares"].decimal_value == Decimal("9500000")
    assert found["cap.post_issue_shares"].detector_unit() == "SHARES"
    assert "market capitalization" in found["cap.post_issue_shares"].quote


@pytest.mark.unit
def test_price_band_ad_skips_post_offer_shares_when_floor_and_cap_counts_differ() -> None:
    from app.extract.companion_documents import read_price_band_ad

    pages = [
        "Post-Offer market capitalization of the Company 9,500,000 1,140.00 9,600,000 1,197.00\n"
    ]
    keys = {c.key for c in read_price_band_ad(pages) if c.status == "FOUND"}
    assert "cap.post_issue_shares" not in keys


@pytest.mark.unit
def test_new_price_band_ad_keys_are_dictionary_keys() -> None:
    dictionary = load_field_dictionary(DICT)
    for key in (
        "issue.anchor_bid_date",
        "issue.employee_discount_per_share",
        "val.pe_at_floor_disclosed",
        "val.pe_at_cap_disclosed",
        "cap.post_issue_shares",
        "issue.lot_size",
    ):
        assert key in dictionary, f"missing dictionary key: {key}"


@pytest.mark.unit
def test_text_value_made_only_of_web_links_is_not_a_name() -> None:
    from app.extract.companion_documents import read_price_band_ad

    pages = [
        "Please refer to the websites of the BRLMs: www.alpha.example and www.beta.example\n"
        "Book Running Lead Managers: Alpha Capital Limited and Beta Securities Limited\n"
    ]
    brlm = next(c for c in read_price_band_ad(pages) if c.key == "issuer.brlm")
    assert brlm.value == "Alpha Capital Limited and Beta Securities Limited"


@pytest.mark.unit
def test_contact_details_are_cut_from_a_name_value() -> None:
    from app.extract.companion_documents import read_price_band_ad

    pages = ["Book Running Lead Managers: Alpha Capital Limited, Tel: +91 00 0000 0000\n"]
    brlm = next(c for c in read_price_band_ad(pages) if c.key == "issuer.brlm")
    assert brlm.value == "Alpha Capital Limited"


def test_count_and_ratio_units_reach_the_conflict_checker() -> None:
    from app.conflicts.detector import Candidate, detect_conflict

    lot_a = Candidate("a", "issue.lot_size", "d1", 1, Decimal("21"), unit="SHARES")
    lot_b = Candidate("b", "issue.lot_size", "d2", 2, Decimal("20"), unit="SHARES")
    assert lot_a.canonical_value == Decimal("21")
    conflict = detect_conflict([lot_a, lot_b])
    assert conflict is not None and conflict.kind == "VALUE"
