"""Decimal checks across extracted sections, for reviewer triage only."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from typing import Protocol

from app.extract.facts_common import canonical_unit_for_key

# Printed per-share and percentage values are commonly rounded to two places.
PER_SHARE_TOLERANCE = Decimal("0.01")
PERCENT_TOLERANCE = Decimal("0.01")
# Issue amounts may be independently rounded to two printed decimal places.
ISSUE_TOLERANCE = Decimal("0.02")
# A thousandfold gap is characteristic of a missing thousand/million unit conversion.
SCALE_FACTOR = Decimal(1000)


@dataclass(frozen=True)
class CrossValue:
    key: str
    value: Decimal | None
    period_end: date | None
    scope: str | None

    def __post_init__(self) -> None:
        if self.value is not None and (
            not isinstance(self.value, Decimal) or not self.value.is_finite()
        ):
            raise TypeError("Cross-section values must be finite Decimal")


class ExtractedLike(Protocol):
    @property
    def field_key(self) -> str: ...

    @property
    def value_decimal(self) -> Decimal | None: ...

    @property
    def period_end(self) -> date | None: ...

    @property
    def scope(self) -> str | None: ...

    @property
    def unit_scale(self) -> int | None: ...

    @property
    def status(self) -> str: ...


def values_from_candidates(candidates: Sequence[ExtractedLike]) -> list[CrossValue]:
    """Normalize already-extracted values to canonical rupees and shares."""
    values: list[CrossValue] = []
    for candidate in candidates:
        if candidate.status != "FOUND" or candidate.value_decimal is None:
            continue
        key = candidate.field_key.split("[", 1)[0]
        canonical = canonical_unit_for_key(key)
        is_ratio = key in {"ratio.ronw_disclosed", "ratio.nav_per_share_disclosed"}
        scale = (
            1
            if canonical in {"INR_PER_SHARE", "PERCENT", "RATIO"} or is_ratio
            else (candidate.unit_scale or 1)
        )
        values.append(
            CrossValue(
                key,
                candidate.value_decimal * Decimal(scale),
                candidate.period_end,
                candidate.scope,
            )
        )
    return values


@dataclass(frozen=True)
class CrossResult:
    identity: str
    status: str
    period_end: date | None
    scope: str | None
    inputs: dict[str, Decimal] = field(default_factory=dict)
    tolerance: Decimal = Decimal(0)
    left: Decimal | None = None
    right: Decimal | None = None
    difference: Decimal | None = None
    reason: str = ""
    terms: tuple[tuple[str, date | None, str | None], ...] = ()


_EPS = ("fin.pat", "fin.weighted_avg_shares", "fin.eps_basic")
_RONW = ("fin.pat", "fin.net_worth", "ratio.ronw_disclosed")
_NAV = ("fin.net_worth", "cap.pre_issue_shares", "ratio.nav_per_share_disclosed")
_ISSUE = ("issue.fresh_issue_amount", "issue.ofs_amount", "issue.total_size_gross")
_SCOPE_KEYS = frozenset((*_EPS, *_RONW, *_NAV))
_NONNEGATIVE = frozenset((*_ISSUE, "fin.weighted_avg_shares", "cap.pre_issue_shares"))


def _identity(
    name: str,
    keys: tuple[str, str, str],
    values: dict[str, CrossValue],
    tolerance: Decimal,
    mode: str,
    period: date | None,
    scope: str | None,
) -> CrossResult:
    present = {
        key: values[key].value for key in keys if key in values and values[key].value is not None
    }
    inputs = {key: value for key, value in present.items() if value is not None}
    terms = tuple((key, period, scope) for key in keys if key in values)
    if len(inputs) != len(keys):
        return CrossResult(
            name, "SKIPPED", period, scope, inputs, tolerance, reason="missing input", terms=terms
        )
    a, b, c = (inputs[key] for key in keys)
    if mode == "division":
        if b <= 0:
            return CrossResult(
                name,
                "SKIPPED",
                period,
                scope,
                inputs,
                tolerance,
                reason="non-positive denominator",
                terms=terms,
            )
        left, right = a / b, c
    elif mode == "percent":
        if b <= 0:
            return CrossResult(
                name,
                "SKIPPED",
                period,
                scope,
                inputs,
                tolerance,
                reason="non-positive denominator",
                terms=terms,
            )
        left, right = a / b * 100, c
    else:
        left, right = a + b, c
    difference = abs(left - right)
    return CrossResult(
        name,
        "PASS" if difference <= tolerance else "FAIL",
        period,
        scope,
        inputs,
        tolerance,
        left,
        right,
        difference,
        terms=terms,
    )


def check_cross_sections(values: Sequence[CrossValue]) -> list[CrossResult]:
    """Check comparable periods separately; ambiguous duplicates are treated as missing."""
    grouped: dict[tuple[date | None, str | None], list[CrossValue]] = defaultdict(list)
    for value in values:
        grouped[(value.period_end, value.scope)].append(value)
    results: list[CrossResult] = []
    scoped_values = [value for value in values if value.key in _SCOPE_KEYS]
    scopes = {value.scope for value in scoped_values if value.scope}
    entity_terms = tuple((v.key, v.period_end, v.scope) for v in scoped_values)
    scope_missing = any(value.scope is None for value in scoped_values)
    results.append(
        CrossResult(
            "entity scope",
            "FAIL" if len(scopes) > 1 else "SKIPPED" if scope_missing or not scopes else "PASS",
            None,
            None,
            reason="mixed entity scope" if len(scopes) > 1 else "",
            terms=entity_terms,
        )
    )
    for (period, scope), group in sorted(grouped.items(), key=lambda item: str(item[0])):
        by_key: dict[str, CrossValue] = {}
        duplicated: set[str] = set()
        for value in group:
            if value.key in by_key:
                duplicated.add(value.key)
            else:
                by_key[value.key] = value
        for key in duplicated:
            by_key.pop(key)
        results.extend(
            (
                _identity(
                    "PAT / weighted shares = EPS",
                    _EPS,
                    by_key,
                    PER_SHARE_TOLERANCE,
                    "division",
                    period,
                    scope,
                ),
                _identity(
                    "PAT / net worth = return on net worth",
                    _RONW,
                    by_key,
                    PERCENT_TOLERANCE,
                    "percent",
                    period,
                    scope,
                ),
                _identity(
                    "net worth / shares = NAV",
                    _NAV,
                    by_key,
                    PER_SHARE_TOLERANCE,
                    "division",
                    period,
                    scope,
                ),
                _identity(
                    "issue parts = total", _ISSUE, by_key, ISSUE_TOLERANCE, "sum", period, scope
                ),
            )
        )
        comparable = [
            (max(check.left, check.right) / min(check.left, check.right), check)
            for check in results[-4:]
            if check.left is not None
            and check.right is not None
            and check.left > 0
            and check.right > 0
        ]
        largest = max(comparable, key=lambda pair: pair[0]) if comparable else None
        ratio = largest[0] if largest else None
        checked = largest[1] if largest else None
        scale_status = "SKIPPED" if ratio is None else "FAIL" if ratio >= SCALE_FACTOR else "PASS"
        results.append(
            CrossResult(
                "scale bounds",
                scale_status,
                period,
                scope,
                checked.inputs if checked else {},
                SCALE_FACTOR,
                ratio,
                Decimal(1) if ratio is not None else None,
                reason="thousandfold cross-section gap" if scale_status == "FAIL" else "",
                terms=checked.terms if checked else (),
            )
        )
        signed = {
            key: v.value for key, v in by_key.items() if key in _NONNEGATIVE and v.value is not None
        }
        results.append(
            CrossResult(
                "sign bounds",
                (
                    "SKIPPED"
                    if not signed
                    else "FAIL" if any(v < 0 for v in signed.values()) else "PASS"
                ),
                period,
                scope,
                signed,
                Decimal(0),
                reason=(
                    "negative count or issue amount" if any(v < 0 for v in signed.values()) else ""
                ),
                terms=tuple((key, period, scope) for key in signed),
            )
        )
    return results


def failing_terms(results: Sequence[CrossResult]) -> frozenset[tuple[str, date | None, str | None]]:
    """Return (field key, period, scope), matching footing.failing_terms."""
    return frozenset(term for result in results if result.status == "FAIL" for term in result.terms)
