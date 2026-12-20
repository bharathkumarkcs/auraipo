"""Bank figures a person enters for the public regulation checks (ADR-0040).

The public pack compares the bank's own percentages with limits set by law and by
RBI. Those percentages come from the bank, never from the offer document and
never from a default. This module lists which figures the loaded packs need and
checks a value before it is stored.
"""

from __future__ import annotations

from collections.abc import Iterable
from decimal import Decimal, InvalidOperation

from app.policy.engine import BANK_FIGURE_PREFIX, Pack, Rule

MAX_DECIMAL_PLACES = 6
AMOUNT_DECIMAL_PLACES = 2
PERCENT_MIN = Decimal("0")
PERCENT_MAX = Decimal("100")
# Keys ending in this suffix are rupee amounts (a bank pack's limits); all others are percents.
AMOUNT_SUFFIX = "_rs"
SHARES_SUFFIX = "_shares"

LABELS: dict[str, str] = {
    "bank.holding_pct_of_issuer_paid_up": (
        "Bank's holding in the company, % of the company's paid-up share capital"
    ),
    "bank.holding_pct_of_own_capital_reserves": (
        "Bank's holding in the company, % of the bank's own paid-up capital and reserves"
    ),
    "bank.cme_aggregate_pct_of_ecb": (
        "All capital market exposure, % of eligible capital base (Tier 1)"
    ),
    "bank.cme_direct_pct_of_ecb": (
        "Direct capital market exposure, % of eligible capital base (Tier 1)"
    ),
    "bank.single_counterparty_pct_of_ecb": (
        "Exposure to this company, % of eligible capital base (Tier 1)"
    ),
    "bank.group_counterparty_pct_of_ecb": (
        "Exposure to this company's group, % of eligible capital base (Tier 1)"
    ),
    "bank.net_worth_rs": "Bank's net worth (previous audited balance sheet), rupees",
    "bank.capital_reserves_rs": "Bank's paid-up capital and reserves, rupees",
    "bank.capital_funds_rs": "Bank's capital funds (Tier I and Tier II), rupees",
    "bank.existing_equity_exposure_rs": "Existing equity investments (other than IPOs), rupees",
    "bank.existing_ipo_exposure_rs": "Existing main board IPO investments, rupees",
    "bank.existing_sme_ipo_exposure_rs": "Existing SME IPO investments, rupees",
    "bank.cme_outstanding_rs": "Total capital market exposure outstanding, rupees",
    "bank.proposed_application_rs": "Proposed application amount in this issue, rupees",
    "bank.existing_holding_in_issuer_rs": "Bank's existing holding in this company, rupees",
    "bank.allotted_shares": "Shares allotted to the bank in this issue (after allotment)",
    "bank.industry_group_allotment_rs": (
        "Bank's existing allotments to this company's industry or group, rupees"
    ),
}


class BankFigureError(ValueError):
    """A bank figure that cannot be stored."""


def _rule_inputs(rule: Rule) -> Iterable[str]:
    if rule.input:
        yield rule.input
    yield from rule.requires
    for check in rule.checks:
        yield check.input
    for tier in rule.tiers:
        for check in tier.checks:
            yield check.input
    if rule.limit is not None:
        yield from rule.limit.inputs()
    if rule.preview_input:
        yield rule.preview_input
    for alt in rule.alternatives:
        yield from _rule_inputs(alt.rule)


def bank_figure_keys(packs: Iterable[Pack]) -> tuple[str, ...]:
    """Every `bank.*` input the given packs read, in a stable order."""
    keys = {
        name
        for pack in packs
        for rule in pack.rules
        for name in _rule_inputs(rule)
        if name.startswith(BANK_FIGURE_PREFIX)
    }
    return tuple(sorted(keys))


def label_for(key: str) -> str:
    return LABELS.get(key, key)


def unit_for(key: str) -> str:
    if key.endswith(AMOUNT_SUFFIX):
        return "INR"
    if key.endswith(SHARES_SUFFIX):
        return "SHARES"
    return "PERCENT"


def parse_shares(raw: str) -> Decimal:
    """A whole number of shares, zero or more."""
    text = raw.strip()
    if not text or not text.isdigit():
        raise BankFigureError("Enter a whole number of shares such as 5000")
    return Decimal(text)


def parse_amount(raw: str) -> Decimal:
    """A plain rupee amount, zero or more, with at most two decimal places."""
    text = raw.strip()
    if not text or any(ch not in "0123456789." for ch in text) or text.count(".") > 1:
        raise BankFigureError("Enter a plain rupee amount such as 1250000.50")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise BankFigureError("Enter a plain rupee amount such as 1250000.50") from exc
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and -exponent > AMOUNT_DECIMAL_PLACES:
        raise BankFigureError(f"Use at most {AMOUNT_DECIMAL_PLACES} decimal places")
    return value


def parse_figure(key: str, raw: str) -> Decimal:
    """Parse a bank figure by its unit: rupee amount or percentage."""
    unit = unit_for(key)
    if unit == "INR":
        return parse_amount(raw)
    if unit == "SHARES":
        return parse_shares(raw)
    return parse_percentage(raw)


def parse_percentage(raw: str) -> Decimal:
    """A plain decimal percentage from 0 to 100 with at most six decimal places."""
    text = raw.strip()
    if not text or any(ch not in "0123456789." for ch in text) or text.count(".") > 1:
        raise BankFigureError("Enter a plain number such as 12.5")
    try:
        value = Decimal(text)
    except InvalidOperation as exc:
        raise BankFigureError("Enter a plain number such as 12.5") from exc
    exponent = value.as_tuple().exponent
    if isinstance(exponent, int) and -exponent > MAX_DECIMAL_PLACES:
        raise BankFigureError(f"Use at most {MAX_DECIMAL_PLACES} decimal places")
    if value < PERCENT_MIN or value > PERCENT_MAX:
        raise BankFigureError("A percentage must be from 0 to 100")
    return value
