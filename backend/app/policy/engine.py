"""Pure policy pack evaluation; this module has no approval or persistence authority."""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any

import yaml

PUBLIC_REFERENCE = "PUBLIC_REFERENCE"
# The bank's own policy words, read from its extract (often by OCR) and not yet confirmed by a
# person at the bank: rules are tested, but the deal never gets an automated conclusion (ADR-0044).
BANK_EXTRACT = "BANK_EXTRACT"
PACK_STATUSES = frozenset({"DRAFT", "APPROVED", "BRIEF_STATED", PUBLIC_REFERENCE, BANK_EXTRACT})
EVALUATED_STATUSES = frozenset({"APPROVED", "BRIEF_STATED", PUBLIC_REFERENCE, BANK_EXTRACT})
DEFAULT_PROPOSED_INPUT = "bank.proposed_application_rs"
HUNDRED = Decimal(100)
_PUBLIC_SOURCE_ID = re.compile(r"^PUB\.[A-Z0-9_.]+$")
# Inputs a person at the bank enters (capital base, exposures). Until then: can't check yet.
BANK_FIGURE_PREFIX = "bank."

OPERATORS = {
    "GTE",
    "GT",
    "LTE",
    "LT",
    "EQ",
    "NE",
    "IN",
    "NOT_IN",
    "GE_ORDINAL",
    "LE_ORDINAL",
    "BETWEEN",
    "LOSS_WITHIN_PCT",
}


@dataclass(frozen=True)
class Input:
    value: Decimal | str | tuple[Decimal, Decimal, Decimal] | None
    evidence_id: str
    state: str = "ACCEPTED"
    as_on_date: date | None = None
    note: str | None = None

    def __post_init__(self) -> None:
        if self.value is not None and not isinstance(self.value, (Decimal, str, tuple)):
            raise TypeError("Policy input must be Decimal or a named category")
        if isinstance(self.value, tuple) and not all(
            isinstance(item, Decimal) for item in self.value
        ):
            raise TypeError("Policy period values must be Decimal")


@dataclass(frozen=True)
class Check:
    input: str
    operator: str
    threshold: Decimal | str | tuple[str, ...] | tuple[Decimal, Decimal]


@dataclass(frozen=True)
class Tier:
    """Checks that apply while the tier input is at most `upto` (None: no upper bound)."""

    upto: Decimal | None
    checks: tuple[Check, ...]


@dataclass(frozen=True)
class Limit:
    """An amount limit: `base` x `pct` / 100, or a fixed `amount`; used inputs plus the proposal."""

    used: tuple[str, ...]
    base: str | None = None
    pct: Decimal | None = None
    amount: Decimal | None = None
    proposed: str = DEFAULT_PROPOSED_INPUT

    def inputs(self) -> tuple[str, ...]:
        return tuple(
            dict.fromkeys((*((self.base,) if self.base else ()), *self.used, self.proposed))
        )


@dataclass(frozen=True)
class Alternative:
    """One reading of a rule when two sources in the pack disagree; never picked silently."""

    label: str
    rule: Rule


@dataclass(frozen=True)
class Rule:
    rule_key: str
    clause_ref: str
    input: str | None = None
    operator: str | None = None
    threshold: Decimal | str | tuple[str, ...] | tuple[Decimal, Decimal] | None = None
    checks: tuple[Check, ...] = ()
    combine: str = "ALL"
    phase: str = "PRE_INVESTMENT"
    stale_after_days: int | None = None
    requires: tuple[str, ...] = ()
    scope: str | None = None
    conditional_if: tuple[Check, ...] = ()
    attestation: bool = False
    tier_input: str | None = None
    tiers: tuple[Tier, ...] = ()
    quote: str | None = None
    limit: Limit | None = None
    alternatives: tuple[Alternative, ...] = ()
    proxy_note: str | None = None
    reference_input: str | None = None
    preview_input: str | None = None


@dataclass(frozen=True)
class Pack:
    pack: str
    version: str
    status: str
    board: str
    rules: tuple[Rule, ...]
    rating_scale: tuple[str, ...] = ()
    author: str | None = None
    approved_by: str | None = None
    bank_inputs_pending: bool = False
    approval_route: Mapping[str, str] | None = None


@dataclass(frozen=True)
class Verdict:
    rule_key: str
    clause_ref: str
    verdict: str
    reason: str | None
    actual: Decimal | str | tuple[Decimal, Decimal, Decimal] | None
    threshold: Decimal | str | tuple[str, ...] | tuple[Decimal, Decimal] | None
    inputs: tuple[str, ...]
    pack_version: str
    engine_version: str = "annex-c-1"
    pack_name: str = ""
    pack_status: str = ""
    quote: str | None = None
    alternatives: tuple[tuple[str, str, str | None], ...] = ()
    limit: Mapping[str, Decimal | None] | None = None
    detail: Mapping[str, Decimal] | None = None
    alternative_limits: tuple[Mapping[str, Decimal | None] | None, ...] = ()


@dataclass(frozen=True)
class Maximum:
    status: str
    amount: Decimal | None
    binding_limit: str | None
    blocked_limits: tuple[str, ...]


def _threshold(
    value: object,
) -> Decimal | str | tuple[str, ...] | tuple[Decimal, Decimal]:
    if isinstance(value, int):
        raise TypeError("Policy numeric thresholds must be quoted decimal strings")
    if isinstance(value, str):
        try:
            return Decimal(value)
        except Exception:
            return value
    if isinstance(value, list):
        return tuple(str(item) for item in value)
    raise TypeError("Invalid policy threshold")


def _check(data: Mapping[str, object]) -> Check:
    op = str(data["operator"])
    if op not in OPERATORS:
        raise ValueError("Unknown operator")
    return Check(str(data["input"]), op, _threshold(data["threshold"]))


def _tiers(raw: object) -> tuple[Tier, ...]:
    if raw is None:
        return ()
    if not isinstance(raw, list) or not raw:
        raise ValueError("Tiers must be a non-empty list")
    tiers: list[Tier] = []
    for index, item in enumerate(raw):
        if not isinstance(item, dict) or not item.get("checks"):
            raise ValueError("Each tier needs checks")
        upto_raw = item.get("upto")
        upto = None if upto_raw is None else _threshold(upto_raw)
        if upto is not None and not isinstance(upto, Decimal):
            raise ValueError("Tier bound must be a decimal string")
        if upto is None and index != len(raw) - 1:
            raise ValueError("Only the last tier may be open-ended")
        if tiers and upto is not None and tiers[-1].upto is not None and upto <= tiers[-1].upto:
            raise ValueError("Tier bounds must rise")
        tiers.append(Tier(upto, tuple(_check(check) for check in item["checks"])))
    return tuple(tiers)


def _has_numeric_threshold(entry: Mapping[str, object]) -> bool:
    values: list[object] = [entry.get("threshold")]
    checks = list(entry.get("checks") or ())  # type: ignore[call-overload]
    for tier in entry.get("tiers") or ():  # type: ignore[attr-defined]
        values.append(tier.get("upto"))
        checks.extend(tier.get("checks") or ())
    values.extend(check.get("threshold") for check in checks)
    for value in values:
        if isinstance(value, list):
            if any(_is_number(item) for item in value):
                return True
        elif _is_number(value):
            return True
    return False


def _is_number(value: object) -> bool:
    if value is None or isinstance(value, bool):
        return False
    try:
        return Decimal(str(value)).is_finite()
    except Exception:
        return False


def _check_clause_ref(
    raw: Mapping[str, object], entry: Mapping[str, object], overlay: bool
) -> None:
    clause_ref = entry.get("clause_ref")
    if overlay:
        if (
            not isinstance(clause_ref, str)
            or not clause_ref.strip()
            or clause_ref == "TO_BE_MAPPED"
        ):
            raise ValueError("Overlay rules require a mapped clause reference")
        return
    status = raw.get("status")
    if status == PUBLIC_REFERENCE:
        if clause_ref == "TO_BE_MAPPED":
            if _has_numeric_threshold(entry):
                raise ValueError("A rule without a public source cannot carry a number")
            return
        if not isinstance(clause_ref, str) or not _PUBLIC_SOURCE_ID.match(clause_ref):
            raise ValueError("Public reference rules must cite a public source id")
        return
    if clause_ref != "TO_BE_MAPPED" and not (
        status == "BRIEF_STATED"
        and clause_ref
        == "Problem statement, compliance scope (brief-stated, not the bank's policy extract)"
    ):
        raise ValueError("Unverified clause reference")


def load_pack(path: Path) -> Pack:
    return parse_pack(path.read_bytes())


def _decimal(value: object, what: str) -> Decimal:
    if not isinstance(value, str):
        raise TypeError(f"{what} must be a quoted decimal string")
    number = Decimal(value)
    if not number.is_finite():
        raise ValueError(f"{what} must be finite")
    return number


def _limit(raw: object) -> Limit | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("A limit must be a mapping")
    used = raw.get("used", [])
    if not isinstance(used, list) or not all(isinstance(item, str) for item in used):
        raise ValueError("Limit 'used' must list input names")
    base = raw.get("base")
    pct = _decimal(raw["pct"], "Limit pct") if "pct" in raw else None
    amount = _decimal(raw["amount"], "Limit amount") if "amount" in raw else None
    if (base is None) == (amount is None) or (base is not None and pct is None):
        raise ValueError("A limit needs either base and pct, or a fixed amount")
    return Limit(
        used=tuple(used),
        base=str(base) if base is not None else None,
        pct=pct,
        amount=amount,
        proposed=str(raw.get("proposed", DEFAULT_PROPOSED_INPUT)),
    )


def _merge_alternative(entry: Mapping[str, object], alt: Mapping[str, object]) -> dict[str, object]:
    merged = {key: value for key, value in entry.items() if key != "alternatives"}
    for key, value in alt.items():
        if key == "label":
            continue
        base_limit = merged.get("limit")
        if key == "limit" and isinstance(value, dict) and isinstance(base_limit, dict):
            merged[key] = {**base_limit, **value}
        else:
            merged[key] = value
    return merged


def _parse_rule(entry: Mapping[str, Any], *, nested: bool = False) -> Rule:
    tiers = _tiers(entry.get("tiers"))
    if tiers and not entry.get("tier_input"):
        raise ValueError("Tiers need a tier input")
    checks = tuple(_check(item) for item in entry.get("checks", ()))
    conditional = tuple(_check(item) for item in entry.get("conditional_if", ()))
    op = entry.get("operator")
    if op is not None and op not in OPERATORS:
        raise ValueError("Unknown operator")
    alternatives: list[Alternative] = []
    for alt in entry.get("alternatives") or ():
        if nested or not isinstance(alt, dict) or not str(alt.get("label") or "").strip():
            raise ValueError("Each alternative needs a label")
        alternatives.append(
            Alternative(
                str(alt["label"]),
                _parse_rule(_merge_alternative(entry, alt), nested=True),
            )
        )
    if len(alternatives) == 1:
        raise ValueError("A conflict needs at least two alternatives")
    return Rule(
        str(entry["rule_key"]),
        str(entry["clause_ref"]),
        entry.get("input"),
        op,
        _threshold(entry["threshold"]) if "threshold" in entry else None,
        checks,
        str(entry.get("combine", "ALL")),
        str(entry.get("phase", "PRE_INVESTMENT")),
        entry.get("stale_after_days"),
        tuple(entry.get("requires", ())),
        entry.get("scope"),
        conditional,
        bool(entry.get("attestation", False)),
        entry.get("tier_input"),
        tiers,
        quote=str(entry["quote"]).strip() if entry.get("quote") else None,
        limit=_limit(entry.get("limit")),
        alternatives=tuple(alternatives),
        proxy_note=str(entry["proxy_note"]) if entry.get("proxy_note") else None,
        reference_input=(str(entry["reference_input"]) if entry.get("reference_input") else None),
        preview_input=(str(entry["preview_input"]) if entry.get("preview_input") else None),
    )


def _approval_route(raw: object) -> Mapping[str, str] | None:
    if raw is None:
        return None
    if not isinstance(raw, dict):
        raise ValueError("Approval route must be a mapping")
    return {str(key): str(value) for key, value in raw.items()}


def parse_pack(contents: bytes, *, overlay: bool = False) -> Pack:
    raw = yaml.safe_load(contents)
    if not isinstance(raw, dict):
        raise ValueError("Invalid policy pack")
    bank_extract = raw.get("status") == BANK_EXTRACT
    if bank_extract and not overlay:
        raise ValueError("A bank extract pack is local only (POLICY_PACK_DIR)")
    rules: list[Rule] = []
    for entry in raw["rules"]:
        _check_clause_ref(raw, entry, overlay)
        if bank_extract and not str(entry.get("quote") or "").strip():
            raise ValueError("Each bank extract rule quotes the policy words")
        rules.append(_parse_rule(entry))
    status = str(raw["status"])
    if status not in PACK_STATUSES:
        raise ValueError("Invalid pack status")
    approved_by = raw.get("approved_by")
    if overlay:
        if approved_by is not None and not isinstance(approved_by, str):
            raise ValueError("Invalid policy approver")
        approved_by = approved_by.strip() if approved_by else None
        unapproved = BANK_EXTRACT if bank_extract else "DRAFT"
        status = "APPROVED" if approved_by else unapproved
    if status == PUBLIC_REFERENCE and approved_by:
        raise ValueError("A public reference pack is never bank-approved")
    if status == "APPROVED" and (not approved_by or approved_by == raw.get("author")):
        raise ValueError("Pack author cannot approve its own pack")
    return Pack(
        str(raw["pack"]),
        str(raw["version"]),
        status,
        str(raw["board"]),
        tuple(rules),
        tuple(raw.get("rating_scale", ())),
        raw.get("author"),
        approved_by,
        not overlay and raw.get("bank_inputs_pending") is True,
        _approval_route(raw.get("approval_route")),
    )


def _compare(actual: Decimal | str, op: str, threshold: object, scale: tuple[str, ...]) -> bool:
    if op in {"GTE", "GT", "LTE", "LT", "EQ", "NE", "BETWEEN"}:
        if not isinstance(actual, Decimal):
            raise TypeError("Numeric comparison needs Decimal")
        if op == "BETWEEN":
            if not isinstance(threshold, tuple) or len(threshold) != 2:
                raise ValueError("BETWEEN needs two bounds")
            lo, hi = (Decimal(str(x)) for x in threshold)
            return lo <= actual <= hi
        if isinstance(threshold, str):
            threshold = Decimal(threshold)
        if not isinstance(threshold, Decimal):
            raise TypeError("Numeric threshold needs Decimal")
        return {
            "GTE": actual >= threshold,
            "GT": actual > threshold,
            "LTE": actual <= threshold,
            "LT": actual < threshold,
            "EQ": actual == threshold,
            "NE": actual != threshold,
        }[op]
    if op in {"IN", "NOT_IN"}:
        if not isinstance(threshold, tuple):
            raise TypeError("Set operator needs list")
        found = str(actual) in threshold
        return found if op == "IN" else not found
    if op in {"GE_ORDINAL", "LE_ORDINAL"}:
        if not isinstance(threshold, str):
            raise TypeError("Ordinal threshold needs name")
        if str(actual) not in scale or threshold not in scale:
            raise ValueError("Unknown ordinal value")
        return (
            scale.index(str(actual)) <= scale.index(threshold)
            if op == "GE_ORDINAL"
            else scale.index(str(actual)) >= scale.index(threshold)
        )
    raise ValueError("Unknown operator")


def required_inputs(rule: Rule, inputs: Mapping[str, Input]) -> tuple[str, ...]:
    """Names the evaluator needs for this rule and its active tier."""
    checks = rule.checks or (
        (Check(rule.input, rule.operator, rule.threshold),)
        if rule.input and rule.operator and rule.threshold is not None
        else ()
    )
    tier_inputs: tuple[str, ...] = ()
    if rule.tiers and rule.tier_input:
        tier_inputs = (rule.tier_input,)
        checks = _tier_checks(rule, inputs.get(rule.tier_input))
    limit_inputs = rule.limit.inputs() if rule.limit is not None else ()
    return tuple(
        dict.fromkeys(
            (*rule.requires, *tier_inputs, *(check.input for check in checks), *limit_inputs)
        )
    )


def evaluate_rule(
    rule: Rule,
    inputs: Mapping[str, Input],
    *,
    pack_status: str,
    pack_version: str,
    as_of: date | None = None,
    has_allotment: bool = False,
    rating_scale: tuple[str, ...] = (),
    board_matches: bool = True,
    bank_inputs_pending: bool = False,
    pack_name: str = "",
) -> Verdict:
    checks = rule.checks or (
        (Check(rule.input, rule.operator, rule.threshold),)
        if rule.input and rule.operator and rule.threshold is not None
        else ()
    )
    if rule.tiers and rule.tier_input:
        checks = _tier_checks(rule, inputs.get(rule.tier_input))
    needed = required_inputs(rule, inputs)
    actual_key = rule.tier_input if rule.tiers else (checks[0].input if checks else None)
    actual: Decimal | str | tuple[Decimal, Decimal, Decimal] | None = (
        inputs[actual_key].value if actual_key and actual_key in inputs else None
    )
    shown_threshold = None if rule.tiers else (checks[0].threshold if checks else rule.threshold)
    limit_detail: dict[str, Decimal | None] | None = None
    alternatives: tuple[tuple[str, str, str | None], ...] = ()
    alternative_limits: tuple[Mapping[str, Decimal | None] | None, ...] = ()
    detail = _stop_loss_detail(rule, inputs)

    def verdict(kind: str, reason: str | None = None) -> Verdict:
        return Verdict(
            rule.rule_key,
            rule.clause_ref,
            kind,
            reason,
            actual,
            None if bank_inputs_pending else shown_threshold,
            tuple(inputs[name].evidence_id for name in needed if name in inputs),
            pack_version,
            pack_name=pack_name,
            pack_status=pack_status,
            quote=rule.quote,
            alternatives=alternatives,
            limit=limit_detail,
            detail=detail,
            alternative_limits=alternative_limits,
        )

    if bank_inputs_pending:
        return verdict("NOT_YET_TESTABLE", "BANK_POLICY_INPUT_REQUIRED")
    if pack_status in {"BRIEF_STATED", PUBLIC_REFERENCE} and rule.clause_ref == "TO_BE_MAPPED":
        return verdict("NOT_YET_TESTABLE", "BANK_POLICY_INPUT_REQUIRED")
    if pack_status not in EVALUATED_STATUSES or not pack_version:
        return verdict("MANUAL_REVIEW", "POLICY_NOT_APPROVED")
    if not board_matches:
        return verdict("MANUAL_REVIEW", "BOARD_MISMATCH")
    if rule.phase == "POST_ALLOTMENT" and not has_allotment:
        if rule.preview_input:
            detail = _allotment_preview(rule, inputs)
            return verdict("NOT_YET_TESTABLE", "AFTER_ALLOTMENT")
        return verdict("NOT_YET_TESTABLE")
    if rule.alternatives:
        alt_outcomes = [
            (
                alt.label,
                evaluate_rule(
                    alt.rule,
                    inputs,
                    pack_status=pack_status,
                    pack_version=pack_version,
                    as_of=as_of,
                    has_allotment=has_allotment,
                    rating_scale=rating_scale,
                    pack_name=pack_name,
                ),
            )
            for alt in rule.alternatives
        ]
        alternatives = tuple((label, item.verdict, item.reason) for label, item in alt_outcomes)
        alternative_limits = tuple(item.limit for _, item in alt_outcomes)
        waiting = {(item.verdict, item.reason) for _, item in alt_outcomes}
        if len(waiting) == 1 and next(iter(waiting))[0] in {
            "MANUAL_REVIEW",
            "NOT_YET_TESTABLE",
        }:
            kind, reason = next(iter(waiting))
            return verdict(kind, reason)
        return verdict("MANUAL_REVIEW", "POLICY_CONFLICT")
    for name in needed:
        item = inputs.get(name)
        if item is None or item.value is None:
            if pack_status in {PUBLIC_REFERENCE, BANK_EXTRACT} and name.startswith(
                BANK_FIGURE_PREFIX
            ):
                return verdict("NOT_YET_TESTABLE", "BANK_FIGURE_REQUIRED")
            return verdict("MANUAL_REVIEW", "MISSING_INPUT")
        if item.state != "ACCEPTED":
            return verdict("MANUAL_REVIEW", item.state)
        if (
            rule.stale_after_days is not None
            and as_of is not None
            and item.as_on_date is not None
            and (as_of - item.as_on_date).days > rule.stale_after_days
        ):
            return verdict("MANUAL_REVIEW", "STALE_INPUT")
    if rule.limit is not None:
        limit_detail = _limit_detail(rule.limit, inputs)
        if limit_detail is None:
            return verdict("MANUAL_REVIEW", "MISSING_INPUT")
        actual = limit_detail["used"] + limit_detail["proposed"]  # type: ignore[operator]
        shown_threshold = limit_detail["limit_amount"]
        after = limit_detail["headroom_after"]
        return verdict("PASS" if after is not None and after >= 0 else "FAIL")
    if not checks:
        if rule.attestation:
            item = inputs.get(rule.input or "")
            if item is not None and item.value == "CONFIRMED" and item.note and item.note.strip():
                return verdict("PASS")
            return verdict("MANUAL_REVIEW", "ATTESTATION_REQUIRED")
        if rule.phase == "POST_ALLOTMENT" and rule.input is not None and rule.input in inputs:
            return verdict("PASS")
        return verdict("MANUAL_REVIEW", "MISSING_CHECK")

    def passes(check: Check) -> bool:
        item = inputs[check.input]
        if check.operator == "LOSS_WITHIN_PCT":
            acquisition = inputs.get("pol.acquisition_price")
            if (
                acquisition is None
                or not isinstance(item.value, Decimal)
                or not isinstance(acquisition.value, Decimal)
                or acquisition.value <= 0
            ):
                raise ValueError("Positive acquisition price is required")
            assert isinstance(check.threshold, Decimal)
            boundary = acquisition.value * (Decimal(1) - check.threshold / Decimal(100))
            return item.value >= boundary
        if rule.scope in _YEAR_SCOPES:
            if not isinstance(item.value, tuple) or len(item.value) != 3:
                raise ValueError("Three full years required")
            years, needed_hits = _YEAR_SCOPES[rule.scope]
            hits = sum(
                _compare(v, check.operator, check.threshold, rating_scale)
                for v in item.value[-years:]
            )
            return hits >= needed_hits
        assert isinstance(item.value, (Decimal, str))
        return _compare(item.value, check.operator, check.threshold, rating_scale)

    outcomes = [passes(check) for check in checks]
    if not (all(outcomes) if rule.combine == "ALL" else any(outcomes)):
        return verdict("FAIL")
    for condition in rule.conditional_if:
        item = inputs.get(condition.input)
        if (
            item is not None
            and isinstance(item.value, (Decimal, str))
            and _compare(item.value, condition.operator, condition.threshold, rating_scale)
        ):
            return verdict("CONDITIONAL", "LATEST_INTERIM_LOSS")
    if rule.proxy_note:
        return verdict("CONDITIONAL", "PROXY_INPUT")
    return verdict("PASS")


# Scope name: (latest full years looked at, how many of them must pass).
_YEAR_SCOPES: dict[str, tuple[int, int]] = {
    "EACH_OF_LAST_3_FULL_YEARS": (3, 3),
    "AT_LEAST_2_OF_LAST_3_FULL_YEARS": (3, 2),
    "EACH_OF_LAST_2_FULL_YEARS": (2, 2),
}


def _number_input(inputs: Mapping[str, Input], name: str) -> Decimal | None:
    item = inputs.get(name)
    return item.value if item is not None and isinstance(item.value, Decimal) else None


def _limit_detail(limit: Limit, inputs: Mapping[str, Input]) -> dict[str, Decimal | None] | None:
    """Limit amount, what is used, headroom before and after the proposal (all Decimal)."""
    used_values = [_number_input(inputs, name) for name in limit.used]
    proposed = _number_input(inputs, limit.proposed)
    base = _number_input(inputs, limit.base) if limit.base else None
    if proposed is None or any(value is None for value in used_values):
        return None
    if limit.base is not None:
        if base is None or limit.pct is None:
            return None
        limit_amount = base * limit.pct / HUNDRED
    else:
        assert limit.amount is not None
        limit_amount = limit.amount
    used = sum((value for value in used_values if value is not None), Decimal(0))
    after_total = used + proposed
    return {
        "base": base,
        "pct": limit.pct,
        "limit_amount": limit_amount,
        "used": used,
        "headroom_before": limit_amount - used,
        "proposed": proposed,
        "headroom_after": limit_amount - after_total,
        "utilisation_pct_after": (after_total / base * HUNDRED) if base else None,
    }


def _allotment_preview(rule: Rule, inputs: Mapping[str, Input]) -> dict[str, Decimal] | None:
    """Before allotment: the holding if the whole application were allotted, and the
    subscription multiple at which the allotment stays at the limit."""
    preview = _number_input(inputs, rule.preview_input or "")
    if preview is None or not isinstance(rule.threshold, Decimal) or rule.threshold <= 0:
        return None
    return {
        "holding_pct_if_fully_allotted": preview,
        "limit_pct": rule.threshold,
        "subscription_times_needed": preview / rule.threshold,
    }


def _stop_loss_detail(rule: Rule, inputs: Mapping[str, Input]) -> dict[str, Decimal] | None:
    """For a stop-loss rule, the loss amount and trigger price from the reference price."""
    if rule.operator != "LOSS_WITHIN_PCT" or not rule.reference_input:
        return None
    reference = _number_input(inputs, rule.reference_input)
    if reference is None or reference <= 0 or not isinstance(rule.threshold, Decimal):
        return None
    loss = reference * rule.threshold / HUNDRED
    return {
        "reference_price": reference,
        "stop_loss_amount": loss,
        "trigger_price": reference - loss,
    }


def _tier_checks(rule: Rule, item: Input | None) -> tuple[Check, ...]:
    """The checks of the first tier whose bound covers the tier input; none when it is unknown."""
    if item is None or not isinstance(item.value, Decimal):
        return ()
    for tier in rule.tiers:
        if tier.upto is None or item.value <= tier.upto:
            return tier.checks
    return ()


def evaluate_pack(
    pack: Pack,
    inputs: Mapping[str, Input],
    *,
    board: str,
    as_of: date | None = None,
    has_allotment: bool = False,
) -> tuple[Verdict, ...]:
    """Evaluate a pinned pack without giving this engine approval authority."""
    return tuple(
        evaluate_rule(
            rule,
            inputs,
            pack_status=pack.status,
            pack_version=pack.version,
            board_matches=board == pack.board,
            rating_scale=pack.rating_scale,
            as_of=as_of,
            has_allotment=has_allotment,
            bank_inputs_pending=pack.bank_inputs_pending,
            pack_name=pack.pack,
        )
        for rule in pack.rules
    )


def aggregate_status(verdicts: tuple[Verdict, ...], *, pack_status: str = "") -> str:
    """Return the conservative deal status without collapsing unknowns into compliance."""
    if pack_status == "BRIEF_STATED" or any(
        item.pack_status == "BRIEF_STATED" for item in verdicts
    ):
        return "CONDITIONAL"
    if pack_status == BANK_EXTRACT or any(item.pack_status == BANK_EXTRACT for item in verdicts):
        # The bank's words are not yet confirmed by a person: no automated conclusion.
        return "MANUAL_REVIEW"
    values = {item.verdict for item in verdicts}
    if "FAIL" in values:
        return "BREACHED"
    if pack_status == PUBLIC_REFERENCE or any(
        item.pack_status == PUBLIC_REFERENCE for item in verdicts
    ):
        # Public regulation is a reference, not the bank's approval: never "compliant".
        if "MANUAL_REVIEW" in values or "NOT_YET_TESTABLE" in values:
            return "MANUAL_REVIEW"
        return "CONDITIONAL"
    if "MANUAL_REVIEW" in values or "NOT_YET_TESTABLE" in values:
        return "MANUAL_REVIEW"
    if "CONDITIONAL" in values:
        return "CONDITIONAL"
    if values and values == {"PASS"}:
        return "COMPLIANT"
    return "MANUAL_REVIEW"


def what_would_flip(rule: Rule, actual: Decimal, *, quantum: Decimal) -> Decimal:
    """Exact adjacent representable input value at the verdict boundary."""
    if rule.threshold is None or rule.operator is None or quantum <= 0:
        raise ValueError("Numeric rule and positive quantum required")
    if rule.operator not in {"GTE", "GT", "LTE", "LT", "EQ", "NE"}:
        raise ValueError("No single numeric boundary")
    bound = Decimal(str(rule.threshold))
    passing = _compare(actual, rule.operator, bound, ())
    if rule.operator == "GTE":
        return bound - quantum if passing else bound
    if rule.operator == "GT":
        return bound if passing else bound + quantum
    if rule.operator == "LTE":
        return bound + quantum if passing else bound
    if rule.operator == "LT":
        return bound if passing else bound - quantum
    if rule.operator == "EQ":
        return bound + quantum if passing else bound
    if rule.operator == "NE":
        return bound if passing else bound + quantum
    raise ValueError("No single numeric boundary")


def maximum_permissible(limits: Mapping[str, Decimal | None]) -> Maximum:
    blocked = tuple(name for name, amount in limits.items() if amount is None)
    known = {name: amount for name, amount in limits.items() if amount is not None}
    if not known:
        return Maximum("BLOCKED", None, None, blocked)
    binding = min(known, key=lambda name: known[name])
    amount = max(Decimal(0), known[binding])
    return Maximum("PARTIAL" if blocked else "OK", amount, binding, blocked)


def sandbox_headroom(
    limits: Mapping[str, Decimal | None], proposed_amount: Decimal
) -> dict[str, Decimal | None]:
    if proposed_amount < 0:
        raise ValueError("Negative proposal")
    return {
        name: None if headroom is None else headroom - proposed_amount
        for name, headroom in limits.items()
    }


def categorical_flip(rule: Rule, actual: str, *, rating_scale: tuple[str, ...] = ()) -> str:
    """Nearest named value that changes an IN or ordinal result."""
    if rule.operator in {"IN", "NOT_IN"} and isinstance(rule.threshold, tuple):
        allowed = tuple(str(item) for item in rule.threshold)
        if not allowed:
            raise ValueError("Empty set threshold")
        if actual not in allowed:
            return allowed[0]
        raise ValueError("Outside category universe is not defined")
    if rule.operator in {"GE_ORDINAL", "LE_ORDINAL"} and rating_scale:
        if not isinstance(rule.threshold, str):
            raise ValueError("Ordinal threshold required")
        threshold_index = rating_scale.index(rule.threshold)
        passing = _compare(actual, rule.operator, rule.threshold, rating_scale)
        if rule.operator == "GE_ORDINAL":
            target_index = threshold_index + 1 if passing else threshold_index
        else:
            target_index = threshold_index - 1 if passing else threshold_index
        if not 0 <= target_index < len(rating_scale):
            raise ValueError("No adjacent ordinal value")
        return rating_scale[target_index]
    raise ValueError("No categorical boundary")
