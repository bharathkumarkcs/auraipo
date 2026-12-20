"""Synthetic checks for the deterministic note sections: every sentence is cited and verified."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

from app.outputs.note import build_note, load_template
from app.outputs.note_extractive import EXTRACTIVE_KEYS
from app.outputs.note_sections import plan_sections

ROOT = Path(__file__).parents[4]
PAGE0 = "SYNTHETIC ISSUER LIMITED\nCORPORATE IDENTITY NUMBER: U00000XX0000PLC000000\n"
PAGE1 = "Offer for Sale Up to 1,000 Equity Shares\nPrice Band of Rs [●] to Rs [●]\n"
RISK = (
    "21\nSECTION II – RISK FACTORS\n"
    "1. Our synthetic demand is cyclical and\nexposed to budgets.\nBody text of the first factor.\n"
    "2. Our synthetic supply chain is narrow.\nMore body text here.\n"
    "4. A stray number that breaks the run.\n"
)
STRENGTH = (
    "253\nOUR STRENGTHS\n"
    "Leading synthetic provider with proprietary parts\nOur Company owns its parts. \n"
    "OUR STRATEGIES\n"
)
BOARD = (
    "Board of Directors\nOur Board comprises the following Directors, as on the date\n"
    "Name Designation DIN Address\nA Person Chair 01234567 Some road\n"
    "B Person Director 07654321 Other road\n"
)
PAGES = [PAGE0, PAGE1, RISK, STRENGTH, BOARD]


@dataclass(frozen=True)
class Cand:
    field_key: str
    page_index0: int
    excerpt: str
    value_text: str | None = None
    value_decimal: Decimal | None = None
    period_key: str = "STATIC"
    scope: str | None = None


@dataclass(frozen=True)
class Verd:
    rule_key: str
    verdict: str
    reason: str | None = None
    threshold: object = None
    clause_ref: str = "SYNTHETIC"
    pack_name: str = "SYNTH_PACK"
    pack_status: str = "BRIEF_STATED"


def _rows() -> list[Cand]:
    return [
        Cand(
            "issuer.legal_name",
            0,
            "SYNTHETIC ISSUER LIMITED",
            value_text="SYNTHETIC ISSUER LIMITED",
        ),
        Cand(
            "issue.ofs_shares",
            1,
            "Offer for Sale Up to 1,000 Equity Shares",
            value_decimal=Decimal(1000),
        ),
        Cand("issue.price_cap", 1, "Price Band of Rs [●] to Rs [●]"),
    ]


def test_only_verified_facts_reach_the_claims_and_blanks_are_stated() -> None:
    plan = plan_sections(_rows(), PAGES, [], file_name="SYN.pdf")
    text = plan.claims["issue_details"].text + " ".join(
        c.text for c in plan.claims["issue_details"].extra
    )
    assert "Offer for sale, equity shares up to: 1,000." in text
    assert "Price band cap: blank in the document ([●])." in text
    assert plan.claims["issuer_name"].text == "Issuer: SYNTHETIC ISSUER LIMITED."
    assert plan.claims["issue_details"].pdf_page_index == 1


def test_value_not_in_quote_is_dropped_and_listed() -> None:
    rows = [
        Cand(
            "issue.ofs_shares",
            1,
            "Offer for Sale Up to 1,000 Equity Shares",
            value_decimal=Decimal(999),
        )
    ]
    plan = plan_sections(rows, PAGES, [], file_name="SYN.pdf")
    assert "issue_details" not in plan.claims
    assert ("issue_details:issue.ofs_shares", "VALUE_NOT_IN_QUOTE") in plan.dropped


def test_quote_missing_from_its_page_is_dropped() -> None:
    rows = [
        Cand(
            "issue.ofs_shares",
            0,
            "Offer for Sale Up to 1,000 Equity Shares",
            value_decimal=Decimal(1000),
        )
    ]
    plan = plan_sections(rows, PAGES, [], file_name="SYN.pdf")
    assert ("issue_details:issue.ofs_shares", "QUOTE_NOT_ON_PAGE") in plan.dropped
    assert "issue_details" not in plan.claims


def test_market_cap_states_the_blank_price_band_as_the_reason() -> None:
    plan = plan_sections(_rows(), PAGES, [], file_name="SYN.pdf")
    reason = plan.unavailable["market_cap"]
    assert reason.kind == "NOT_IN_PUBLIC_DOCUMENTS"
    assert "blank ([●]) on PDF page 1" in reason.reason


def test_reviewer_inputs_are_never_filled() -> None:
    plan = plan_sections(_rows(), PAGES, [], file_name="SYN.pdf")
    for key in ("to", "from", "current_exposure", "proposal"):
        assert key not in plan.claims
        assert plan.unavailable[key].kind == "REVIEWER_INPUT"


def test_risk_headings_follow_an_unbroken_numbered_run() -> None:
    plan = plan_sections([], PAGES, [], file_name="SYN.pdf")
    risks = plan.claims["risks"]
    assert "numbers 2 risk factors" in risks.text
    assert risks.pdf_page_index == 2
    headings = [c.text for c in risks.extra]
    assert (
        headings[0]
        == "Risk factor 1 heading: Our synthetic demand is cyclical and exposed to budgets."
    )
    assert headings[1] == "Risk factor 2 heading: Our synthetic supply chain is narrow."


def test_strength_headings_and_directors_are_cited_to_their_page() -> None:
    plan = plan_sections([], PAGES, [], file_name="SYN.pdf")
    strengths = plan.claims["strengths"]
    assert strengths.pdf_page_index == 3
    assert "Leading synthetic provider with proprietary parts" in strengths.text
    directors = plan.claims["other_directors"]
    assert directors.pdf_page_index == 4
    assert "01234567, 07654321" in directors.text


def test_policy_claims_state_verdicts_and_thresholds() -> None:
    verdicts = [
        Verd(
            "IPO.MARKET_CAP.001",
            "MANUAL_REVIEW",
            "MISSING_INPUT",
            Decimal("20000000000"),
        ),
        Verd("IPO.RATING.001", "MANUAL_REVIEW", "MISSING_INPUT", "BBB-"),
        Verd(
            "IPO.REGULATORY.CME_TOTAL.001",
            "NOT_YET_TESTABLE",
            "BANK_POLICY_INPUT_REQUIRED",
        ),
    ]
    plan = plan_sections([], PAGES, verdicts, file_name="SYN.pdf")
    assert "threshold 20,000,000,000" in plan.claims["limits_summary"].text
    assert "IPO.RATING.001" in plan.claims["policy_guidelines"].text
    assert "IPO.REGULATORY.CME_TOTAL.001" in plan.claims["regulatory_limits"].text
    assert "no rule returned FAIL" in plan.claims["policy_deviation"].text
    assert "1 NOT_YET_TESTABLE" in plan.claims["compliance_status"].text


def test_failed_rule_is_listed_as_a_deviation() -> None:
    verdicts = [Verd("IPO.BANK_HOLDING.001", "FAIL")]
    plan = plan_sections([], PAGES, verdicts, file_name="SYN.pdf")
    assert "IPO.BANK_HOLDING.001 FAIL" in plan.claims["policy_deviation"].text


def test_plan_feeds_the_note_and_keeps_strict_and_reason_coverage_apart() -> None:
    plan = plan_sections(
        _rows(), PAGES, [Verd("IPO.RATING.001", "MANUAL_REVIEW")], file_name="SYN.pdf"
    )
    template = load_template(ROOT / "templates/ic_note_mainboard.yaml")
    note = build_note(template, plan.claims, unavailable=plan.unavailable)
    assert note.section_coverage_with_reason_percent > note.section_coverage_percent
    assert dict(note.section_status)["Proposal"] == "REASON"
    assert dict(note.section_status)["Issue Details"] == "POPULATED"


def test_empty_inputs_give_no_claims_and_no_crash() -> None:
    plan = plan_sections([], [], [], file_name="SYN.pdf")
    assert plan.claims == {}
    reviewer = {"to", "from", "current_exposure", "proposal"}
    # sections with no verbatim quote in the document say "Not available" (note_extractive)
    assert set(plan.unavailable) == reviewer | set(EXTRACTIVE_KEYS)


def test_quote_mode_prints_the_verified_excerpt_not_the_parsed_value() -> None:
    pages = ["OUR PROMOTERS: ADA ONE, BEN TWO AND CY THREE\n"]
    rows = [
        Cand(
            "issuer.promoters",
            0,
            "OUR PROMOTERS: ADA ONE, BEN TWO AND CY THREE",
            value_text="ADA ONE; BEN TWO; CY THREE",
        )
    ]
    plan = plan_sections(rows, pages, [], file_name="SYN.pdf")
    assert plan.claims["promoter_background"].text.endswith("ADA ONE, BEN TWO AND CY THREE")


def test_scaled_amount_is_accepted_when_the_quote_states_the_scale() -> None:
    pages = ["Net Worth (in ₹ million) 5,385.37 5,531.59\n"]
    rows = [
        Cand(
            "fin.net_worth[2026-03-31]",
            0,
            "Net Worth (in ₹ million) 5,385.37 5,531.59",
            value_decimal=Decimal("5531.59"),
        )
    ]
    plan = plan_sections(rows, pages, [], file_name="SYN.pdf")
    assert "Net worth at FY26 year end: 5,531.59 INR million." in plan.claims["key_financials"].text


def test_public_regulation_rules_fill_regulatory_limits() -> None:
    """SYNTHETIC: ICDR/SCRR/banking-regulation rules (PUB.*) belong in Regulatory Limits."""
    verdicts = [
        Verd("PUB.BANK.CME_AGGREGATE.001", "NOT_YET_TESTABLE", "BANK_POLICY_INPUT_REQUIRED"),
        Verd("PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR.001", "PASS"),
        Verd("IPO.RATING.001", "MANUAL_REVIEW", "MISSING_INPUT", "BBB-"),
    ]
    plan = plan_sections([], PAGES, verdicts, file_name="SYN.pdf")
    regulatory = plan.claims["regulatory_limits"].text
    assert "PUB.BANK.CME_AGGREGATE.001" in regulatory
    assert "PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR.001" in regulatory
    assert "PUB." not in plan.claims["policy_guidelines"].text
