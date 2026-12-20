"""Public-regulation reference packs: sourced rules, SYNTHETIC verdicts, and no unsourced numbers.

All deal values below are SYNTHETIC. Thresholds come from the packs, which cite
policy/sources/public_regulatory_sources.yaml.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest
from app.policy.catalog import PackSource, PolicyCatalogError, load_policy_catalog
from app.policy.engine import (
    Check,
    Input,
    Pack,
    Rule,
    Verdict,
    aggregate_status,
    evaluate_pack,
    evaluate_rule,
    parse_pack,
)
from app.policy.public_sources import load_public_sources, source_summary

PUBLIC_PACKS = ("AU_IPO_MAINBOARD_PUBLIC", "AU_IPO_SME_PUBLIC")
Catalog = dict[str, PackSource]


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return load_policy_catalog(overlay=Path("does-not-exist"))


def _pack(catalog: Catalog, name: str) -> Pack:
    return catalog[name].pack


def _rule(pack: Pack, key: str) -> Rule:
    return next(rule for rule in pack.rules if rule.rule_key == key)


def _run(pack: Pack, rule: Rule, values: dict[str, object]) -> Verdict:
    inputs = {
        name: Input(value=value, evidence_id=f"ev:{name}")  # type: ignore[arg-type]
        for name, value in values.items()
    }
    return evaluate_rule(
        rule,
        inputs,
        pack_status=pack.status,
        pack_version=pack.version,
        rating_scale=pack.rating_scale,
        pack_name=pack.pack,
    )


def _numeric_thresholds(rule: Rule) -> list[object]:
    found: list[object] = []
    checks = list(rule.checks) + [check for tier in rule.tiers for check in tier.checks]
    if rule.threshold is not None:
        found.append(rule.threshold)
    found.extend(check.threshold for check in checks)
    found.extend(tier.upto for tier in rule.tiers if tier.upto is not None)
    return [item for item in found if item is not None]


@pytest.mark.parametrize("name", PUBLIC_PACKS)
def test_public_pack_is_loaded_as_public_reference(catalog: Catalog, name: str) -> None:
    pack = _pack(catalog, name)
    assert pack.status == "PUBLIC_REFERENCE"
    assert pack.approved_by is None
    assert pack.bank_inputs_pending is False
    review = catalog[name].quote_review
    assert review is not None
    assert review["PUB.SCRR.R19_2_B"]["quote_status"] == "NOT_FOUND"
    assert review["PUB.SCRR.R19_2_B"]["quote_needs_person"] is True


@pytest.mark.parametrize("name", PUBLIC_PACKS)
def test_every_public_rule_has_a_resolvable_source_or_is_to_be_mapped(
    catalog: Catalog, name: str
) -> None:
    sources = load_public_sources()
    for rule in _pack(catalog, name).rules:
        if rule.clause_ref == "TO_BE_MAPPED":
            continue
        assert rule.clause_ref in sources, rule.rule_key
        summary = source_summary(rule.clause_ref)
        assert summary is not None
        assert summary["url"].startswith("https://www.sebi.gov.in/") or summary["url"].startswith(
            "https://www.rbi.org.in/"
        )
        assert summary["quote"].strip()
        assert summary["clause"].strip()


@pytest.mark.parametrize("name", PUBLIC_PACKS)
def test_no_rule_without_a_source_has_a_numeric_threshold(catalog: Catalog, name: str) -> None:
    for rule in _pack(catalog, name).rules:
        if rule.clause_ref == "TO_BE_MAPPED":
            assert _numeric_thresholds(rule) == [], rule.rule_key


def test_every_source_entry_records_document_clause_quote_and_status() -> None:
    sources = load_public_sources()
    assert sources
    for source_id, entry in sources.items():
        assert source_id.startswith("PUB."), source_id
        assert entry["clause"] and entry["quote"] and entry["url"], source_id
        assert entry["in_force"] is True, source_id
        assert entry["in_force_note"], source_id


def test_a_public_pack_naming_an_unknown_source_is_refused(tmp_path: Path) -> None:
    committed = tmp_path / "packs"
    committed.mkdir()
    (committed / "bad.yaml").write_text(
        "pack: SYNTHETIC_PUBLIC\nversion: s\nstatus: PUBLIC_REFERENCE\nboard: MAINBOARD\n"
        "rules:\n- rule_key: SYNTHETIC.ONE\n  clause_ref: PUB.NOT.A.SOURCE\n"
        "  input: synthetic.fact\n  operator: GTE\n  threshold: '1'\n",
        encoding="utf-8",
    )
    with pytest.raises(PolicyCatalogError):
        load_policy_catalog(committed, overlay=tmp_path / "none")


def test_a_public_pack_with_an_unmapped_numeric_threshold_is_refused() -> None:
    with pytest.raises(ValueError):
        parse_pack(
            b"pack: P\nversion: s\nstatus: PUBLIC_REFERENCE\nboard: MAINBOARD\n"
            b"rules:\n- rule_key: R\n  clause_ref: TO_BE_MAPPED\n  input: x\n"
            b"  operator: GTE\n  threshold: '5'\n"
        )


def test_a_public_source_id_is_not_accepted_in_a_bank_draft_pack() -> None:
    with pytest.raises(ValueError):
        parse_pack(
            b"pack: P\nversion: s\nstatus: DRAFT\nboard: MAINBOARD\n"
            b"rules:\n- rule_key: R\n  clause_ref: PUB.ICDR.R29_2\n  input: x\n"
            b"  operator: LTE\n  threshold: '120'\n"
        )


def test_the_default_mainboard_pack_is_unchanged(catalog: Catalog) -> None:
    assert catalog["AU_IPO_MAINBOARD"].pack.status == "BRIEF_STATED"
    assert catalog["AU_IPO_SME"].pack.status == "DRAFT"


MAINBOARD_CASES = [
    (
        "PUB.ICDR.PRICE_BAND_CAP.001",
        {"derived.price_band_cap_pct_of_floor": Decimal("120")},
        {"derived.price_band_cap_pct_of_floor": Decimal("120.01")},
    ),
    (
        "PUB.ICDR.PRICE_BAND_SPREAD.001",
        {"derived.price_band_cap_pct_of_floor": Decimal("105")},
        {"derived.price_band_cap_pct_of_floor": Decimal("104.99")},
    ),
    (
        "PUB.ICDR.MIN_APPLICATION.001",
        {
            "derived.lot_value_at_floor": Decimal("10000"),
            "derived.lot_value_at_cap": Decimal("15000"),
        },
        {
            "derived.lot_value_at_floor": Decimal("10000"),
            "derived.lot_value_at_cap": Decimal("15000.01"),
        },
    ),
    (
        "PUB.ICDR.EMPLOYEE_DISCOUNT.001",
        {"derived.employee_discount_pct_of_floor": Decimal("10")},
        {"derived.employee_discount_pct_of_floor": Decimal("10.01")},
    ),
    (
        "PUB.ICDR.EMPLOYEE_RESERVATION.001",
        {"derived.employee_reservation_pct_of_post_issue": Decimal("5")},
        {"derived.employee_reservation_pct_of_post_issue": Decimal("5.01")},
    ),
    (
        "PUB.ICDR.ANCHOR_SHARE.001",
        {"issue.anchor_max_share_of_qib": Decimal("60")},
        {"issue.anchor_max_share_of_qib": Decimal("60.01")},
    ),
    (
        "PUB.ICDR.ANCHOR_BID_DAY.001",
        {"derived.anchor_bid_weekdays_before_open": Decimal("1")},
        {"derived.anchor_bid_weekdays_before_open": Decimal("2")},
    ),
]


@pytest.mark.parametrize(("key", "passing", "failing"), MAINBOARD_CASES)
def test_mainboard_public_rule_pass_fail_and_missing(
    catalog: Catalog, key: str, passing: dict[str, object], failing: dict[str, object]
) -> None:
    pack = _pack(catalog, "AU_IPO_MAINBOARD_PUBLIC")
    rule = _rule(pack, key)
    assert rule.clause_ref.startswith("PUB.")
    assert _run(pack, rule, passing).verdict == "PASS"
    assert _run(pack, rule, failing).verdict == "FAIL"
    missing = _run(pack, rule, {})
    assert (missing.verdict, missing.reason) == ("MANUAL_REVIEW", "MISSING_INPUT")


CRORE = Decimal("10000000")


@pytest.mark.parametrize(
    ("mcap_crore", "offer_pct", "offer_value_crore", "verdict"),
    [
        # (i) up to 1,600 crore: at least 25 per cent
        ("1600", "25", "400", "PASS"),
        ("1600", "24.99", "399.84", "FAIL"),
        # (ii) above 1,600 up to 4,000 crore: value of at least 400 crore
        ("1600.01", "10", "400", "PASS"),
        ("4000", "9.99", "399.99", "FAIL"),
        # (iii) above 4,000 up to 50,000 crore: at least 10 per cent
        ("4000.01", "10", "400", "PASS"),
        ("50000", "9.99", "4995", "FAIL"),
        # (iv) above 50,000 up to 1 lakh crore: 1,000 crore and 8 per cent
        ("100000", "8", "8000", "PASS"),
        ("60000", "1.6", "1000", "FAIL"),
        # (v) above 1 lakh up to 5 lakh crore: 6,250 crore and 2.75 per cent
        ("500000", "2.75", "13750", "PASS"),
        ("200000", "2.75", "5500", "FAIL"),
        # (vi) and (vii) above 5 lakh crore: 15,000 crore, 1 per cent, and 2.5 per cent
        ("600000", "2.5", "15000", "PASS"),
        ("1000000", "1.5", "15000", "FAIL"),
    ],
)
def test_minimum_public_offer_tiers(
    catalog: Catalog,
    mcap_crore: str,
    offer_pct: str,
    offer_value_crore: str,
    verdict: str,
) -> None:
    pack = _pack(catalog, "AU_IPO_MAINBOARD_PUBLIC")
    rule = _rule(pack, "PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR.001")
    result = _run(
        pack,
        rule,
        {
            "derived.post_issue_mcap_at_floor": Decimal(mcap_crore) * CRORE,
            "derived.offer_pct_of_post_issue": Decimal(offer_pct),
            "derived.offer_value_at_floor": Decimal(offer_value_crore) * CRORE,
        },
    )
    assert result.verdict == verdict


def test_minimum_public_offer_needs_the_market_cap_first(catalog: Catalog) -> None:
    pack = _pack(catalog, "AU_IPO_MAINBOARD_PUBLIC")
    rule = _rule(pack, "PUB.SCRR.MIN_PUBLIC_OFFER.CAP.001")
    result = _run(pack, rule, {"derived.offer_pct_of_post_issue": Decimal("50")})
    assert (result.verdict, result.reason) == ("MANUAL_REVIEW", "MISSING_INPUT")


@pytest.mark.parametrize(
    ("key", "passing", "failing"),
    [
        (
            "PUB.BANK.STATUTORY_HOLDING.001",
            {
                "bank.holding_pct_of_issuer_paid_up": Decimal("30"),
                "bank.holding_pct_of_own_capital_reserves": Decimal("1"),
            },
            {
                "bank.holding_pct_of_issuer_paid_up": Decimal("1"),
                "bank.holding_pct_of_own_capital_reserves": Decimal("30.01"),
            },
        ),
        (
            "PUB.BANK.CME_AGGREGATE.001",
            {"bank.cme_aggregate_pct_of_ecb": Decimal("40")},
            {"bank.cme_aggregate_pct_of_ecb": Decimal("40.01")},
        ),
        (
            "PUB.BANK.CME_DIRECT.001",
            {"bank.cme_direct_pct_of_ecb": Decimal("20")},
            {"bank.cme_direct_pct_of_ecb": Decimal("20.01")},
        ),
        (
            "PUB.BANK.SINGLE_COUNTERPARTY.001",
            {"bank.single_counterparty_pct_of_ecb": Decimal("20")},
            {"bank.single_counterparty_pct_of_ecb": Decimal("20.01")},
        ),
        (
            "PUB.BANK.GROUP_COUNTERPARTY.001",
            {"bank.group_counterparty_pct_of_ecb": Decimal("25")},
            {"bank.group_counterparty_pct_of_ecb": Decimal("25.01")},
        ),
    ],
)
@pytest.mark.parametrize("name", PUBLIC_PACKS)
def test_bank_side_rules_wait_for_bank_figures(
    catalog: Catalog,
    name: str,
    key: str,
    passing: dict[str, object],
    failing: dict[str, object],
) -> None:
    pack = _pack(catalog, name)
    rule = _rule(pack, key)
    waiting = _run(pack, rule, {})
    assert (waiting.verdict, waiting.reason) == (
        "NOT_YET_TESTABLE",
        "BANK_FIGURE_REQUIRED",
    )
    assert _run(pack, rule, passing).verdict == "PASS"
    assert _run(pack, rule, failing).verdict == "FAIL"


@pytest.mark.parametrize("name", PUBLIC_PACKS)
def test_bank_appetite_rules_stay_to_be_mapped(catalog: Catalog, name: str) -> None:
    pack = _pack(catalog, name)
    appetite = [rule for rule in pack.rules if rule.clause_ref == "TO_BE_MAPPED"]
    assert {rule.rule_key for rule in appetite} >= {
        "IPO.RATING.001",
        "IPO.STOP_LOSS.001",
    }
    for rule in appetite:
        result = _run(pack, rule, {"rating.grade": "AAA", "calc.FM-16": Decimal("1")})
        assert (result.verdict, result.reason) == (
            "NOT_YET_TESTABLE",
            "BANK_POLICY_INPUT_REQUIRED",
        )
        assert result.threshold is None


def test_icdr_eligibility_is_a_reviewer_confirmation(catalog: Catalog) -> None:
    pack = _pack(catalog, "AU_IPO_MAINBOARD_PUBLIC")
    rule = _rule(pack, "PUB.ICDR.ELIGIBILITY.001")
    assert rule.attestation is True
    assert _run(pack, rule, {}).reason == "ATTESTATION_REQUIRED"
    confirmed = evaluate_rule(
        rule,
        {
            "attestation.icdr_eligibility": Input(
                "CONFIRMED", "ev:att", note="RHP eligibility section read"
            )
        },
        pack_status=pack.status,
        pack_version=pack.version,
    )
    assert confirmed.verdict == "PASS"


SME_CASES = [
    (
        "PUB.ICDR.SME.PRICE_BAND_CAP.001",
        {"derived.price_band_cap_pct_of_floor": Decimal("120")},
        {"derived.price_band_cap_pct_of_floor": Decimal("121")},
    ),
    (
        "PUB.ICDR.SME.PRICE_BAND_SPREAD.001",
        {"derived.price_band_cap_pct_of_floor": Decimal("105")},
        {"derived.price_band_cap_pct_of_floor": Decimal("104")},
    ),
    (
        "PUB.ICDR.SME.MIN_APPLICATION.001",
        {"derived.lot_value_at_floor": Decimal("100000.01")},
        {"derived.lot_value_at_floor": Decimal("100000")},
    ),
    (
        "PUB.ICDR.SME.OPERATING_PROFIT.001",
        {"derived.ebitda_last3": (Decimal("0"), CRORE, CRORE)},
        {"derived.ebitda_last3": (CRORE, Decimal("9999999.99"), Decimal("-1"))},
    ),
]


@pytest.mark.parametrize(("key", "passing", "failing"), SME_CASES)
def test_sme_public_rule_pass_fail_and_missing(
    catalog: Catalog, key: str, passing: dict[str, object], failing: dict[str, object]
) -> None:
    pack = _pack(catalog, "AU_IPO_SME_PUBLIC")
    rule = _rule(pack, key)
    assert _run(pack, rule, passing).verdict == "PASS"
    assert _run(pack, rule, failing).verdict == "FAIL"
    assert _run(pack, rule, {}).verdict == "MANUAL_REVIEW"


def test_public_reference_status_is_never_reported_as_compliant(
    catalog: Catalog,
) -> None:
    pack = Pack(
        "SYNTHETIC_PUBLIC",
        "s",
        "PUBLIC_REFERENCE",
        "MAINBOARD",
        (Rule("R", "PUB.ICDR.R29_2", "x", "LTE", Decimal("120")),),
    )
    passing = evaluate_pack(pack, {"x": Input(Decimal("100"), "e")}, board="MAINBOARD")
    assert passing[0].verdict == "PASS"
    assert aggregate_status(passing, pack_status="PUBLIC_REFERENCE") == "CONDITIONAL"
    failing = evaluate_pack(pack, {"x": Input(Decimal("121"), "e")}, board="MAINBOARD")
    assert aggregate_status(failing, pack_status="PUBLIC_REFERENCE") == "BREACHED"


def test_at_least_two_of_three_years_scope_needs_three_values() -> None:
    rule = Rule(
        "R",
        "PUB.ICDR.R229_6",
        checks=(Check("y", "GTE", Decimal("1")),),
        scope="AT_LEAST_2_OF_LAST_3_FULL_YEARS",
    )
    two_years = {"y": Input((Decimal("1"), Decimal("1"), Decimal("0")), "e")}
    assert (
        evaluate_rule(rule, two_years, pack_status="PUBLIC_REFERENCE", pack_version="s").verdict
        == "PASS"
    )
    with pytest.raises(ValueError):
        evaluate_rule(
            rule,
            {"y": Input(Decimal("1"), "e")},
            pack_status="PUBLIC_REFERENCE",
            pack_version="s",
        )
