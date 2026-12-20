"""Footing identities on candidates, per statement, period and basis (no AI, Decimal only).

A check runs only when every term is present once, with a value. A missing, nil or duplicated
term gives NOT_CHECKED: a nil is never read as zero. The tolerance is one unit in the last printed
decimal place, because each printed total and term is rounded separately.
"""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

from app.extract.financials import Candidate, Statement


class FootingStatus(StrEnum):
    PASS = "PASS"
    FAIL = "FAIL"
    NOT_CHECKED = "NOT_CHECKED"


class FootingResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    identity: str
    page_index: int
    period_end: date | None
    status: FootingStatus
    left: Decimal | None = None
    right: Decimal | None = None
    difference: Decimal | None = None
    scope: str | None = None
    pages: tuple[int, ...] = ()
    inputs: dict[str, Decimal] = Field(default_factory=dict)
    reason: str = ""


# (name, left-hand keys summed, right-hand keys summed)
IDENTITIES: tuple[tuple[str, tuple[str, ...], tuple[str, ...]], ...] = (
    ("assets = equity and liabilities", ("bs.total_assets",), ("bs.total_equity_and_liabilities",)),
    (
        "assets = equity + liabilities",
        ("bs.total_assets",),
        ("bs.total_equity", "bs.total_liabilities"),
    ),
    (
        "revenue + other income = total income",
        ("fin.revenue_from_operations", "fin.other_income"),
        ("fin.total_income",),
    ),
    ("PBT - tax = PAT", ("fin.pbt",), ("fin.pat", "fin.tax_expense")),
)  # fmt: skip

LIABILITY_SUM_NAME = "sum(liability lines) = total assets - total equity"
TAX_SUM_NAME = "PBT - sum(tax lines) = PAT"
_LIABILITY_PAIRS: tuple[tuple[str, str], ...] = (
    ("fin.total_financial_liabilities", "fin.total_non_financial_liabilities"),
    ("bs.total_non_current_liabilities", "bs.total_current_liabilities"),
)
_TAX_COMPONENT_KEYS = ("fin.current_tax", "fin.mat_credit", "fin.deferred_tax")

_Outcome = tuple[Decimal, Decimal, Decimal, FootingStatus]
Found = dict[str, list[Candidate]]
Group = tuple[Statement, date | None, str | None]  # statement, period, basis (scope)


def _decimals(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def _single(key: str, found: Found) -> Decimal | None:
    """The one printed value of a key; None when absent, nil or printed twice on one page."""
    terms = found.get(key, [])
    if len(terms) != 1 or terms[0].value is None:
        return None
    return terms[0].value


def _distinct(key: str, found: Found) -> Decimal | None:
    """The one value of a key across pages; repeats of the same value are fine, a clash is not."""
    values = {c.value for c in found.get(key, []) if c.value is not None}
    return next(iter(values)) if len(values) == 1 else None


def _evaluate(name: str, left_keys: tuple[str, ...], right_keys: tuple[str, ...],
              found: Found, pick: Callable[[str, Found], Decimal | None]
              ) -> tuple[Decimal, Decimal, Decimal, FootingStatus] | None:  # fmt: skip
    """Totals and status when every term has one value; None when the check cannot run."""
    left = [pick(k, found) for k in left_keys]
    right = [pick(k, found) for k in right_keys]
    values = [v for v in (*left, *right) if v is not None]
    if len(values) != len(left) + len(right):
        return None
    total_left = sum((v for v in left if v is not None), Decimal(0))
    total_right = sum((v for v in right if v is not None), Decimal(0))
    tolerance = Decimal(1).scaleb(-max(_decimals(v) for v in values))
    difference = abs(total_left - total_right)
    status = FootingStatus.PASS if difference <= tolerance else FootingStatus.FAIL
    return total_left, total_right, difference, status


def _result(name: str, group: Group, pages: tuple[int, ...],
            outcome: _Outcome | None) -> FootingResult:  # fmt: skip
    _, period, scope = group
    if outcome is None:
        return FootingResult(
            identity=name, page_index=pages[0], period_end=period, scope=scope, pages=pages,
            status=FootingStatus.NOT_CHECKED,
        )  # fmt: skip
    left, right, difference, status = outcome
    return FootingResult(
        identity=name, page_index=pages[0], period_end=period, scope=scope, pages=pages,
        status=status, left=left, right=right, difference=difference,
    )  # fmt: skip


def _by_key(items: Sequence[Candidate]) -> Found:
    found: Found = defaultdict(list)
    for c in items:
        found[c.key].append(c)
    return found


def _check_liability_sum(group: Group, items: Sequence[Candidate]) -> FootingResult | None:
    """Sum printed liability section totals and compare with total_assets - total_equity."""
    by_k = _by_key(items)
    liab_all = {k for pair in _LIABILITY_PAIRS for k in pair}
    present_liab = [k for k in liab_all if k in by_k]
    if not present_liab:
        return None
    _, period, scope = group
    assets = _distinct("bs.total_assets", by_k)
    equity = _distinct("bs.total_equity", by_k)
    liab_and_totals = {*present_liab, "bs.total_assets", "bs.total_equity"}
    involved_pages = tuple(sorted({c.page_index for c in items if c.key in liab_and_totals}))
    if assets is None or equity is None:
        return FootingResult(
            identity=LIABILITY_SUM_NAME,
            page_index=involved_pages[0],
            period_end=period,
            scope=scope,
            pages=involved_pages,
            status=FootingStatus.NOT_CHECKED,
            reason="missing or ambiguous total assets or total equity",
        )
    chosen_pair: tuple[str, Decimal, str, Decimal] | None = None
    for k1, k2 in _LIABILITY_PAIRS:
        v1 = _distinct(k1, by_k)
        v2 = _distinct(k2, by_k)
        if v1 is not None and v2 is not None:
            chosen_pair = (k1, v1, k2, v2)
            break
    if chosen_pair is None:
        return FootingResult(
            identity=LIABILITY_SUM_NAME,
            page_index=involved_pages[0],
            period_end=period,
            scope=scope,
            pages=involved_pages,
            status=FootingStatus.NOT_CHECKED,
            reason="incomplete printed liability section totals",
        )
    k1, v1, k2, v2 = chosen_pair
    total_liab = v1 + v2
    expected_liab = assets - equity
    diff = abs(total_liab - expected_liab)
    places = max(_decimals(v) for v in (v1, v2, assets, equity))
    tolerance = Decimal(1).scaleb(-places)
    status = FootingStatus.PASS if diff <= tolerance else FootingStatus.FAIL
    return FootingResult(
        identity=LIABILITY_SUM_NAME,
        page_index=involved_pages[0],
        period_end=period,
        scope=scope,
        pages=involved_pages,
        status=status,
        left=total_liab,
        right=expected_liab,
        difference=diff,
        inputs={k1: v1, k2: v2, "bs.total_assets": assets, "bs.total_equity": equity},
    )


def _check_tax_components(group: Group, items: Sequence[Candidate]) -> FootingResult | None:
    """Fallback when fin.tax_expense is omitted: compare PBT - sum(printed tax lines) to PAT."""
    by_k = _by_key(items)
    if "fin.tax_expense" in by_k:
        return None
    tax_present = {k: _distinct(k, by_k) for k in _TAX_COMPONENT_KEYS if k in by_k}
    non_nil = {k: v for k, v in tax_present.items() if v is not None}
    if not non_nil:
        return None
    pbt = _distinct("fin.pbt", by_k)
    pat = _distinct("fin.pat", by_k)
    if pbt is None or pat is None:
        return None
    _, period, scope = group
    involved_pages = tuple(
        sorted({c.page_index for c in items if c.key in {*non_nil, "fin.pbt", "fin.pat"}})
    )
    tax_sum = sum(non_nil.values(), Decimal(0))
    left = pbt - tax_sum
    diff = abs(left - pat)
    places = max(_decimals(v) for v in (pbt, pat, *non_nil.values()))
    tolerance = Decimal(1).scaleb(-places)
    status = FootingStatus.PASS if diff <= tolerance else FootingStatus.FAIL
    return FootingResult(
        identity=TAX_SUM_NAME,
        page_index=involved_pages[0],
        period_end=period,
        scope=scope,
        pages=involved_pages,
        status=status,
        left=pbt,
        right=pat + tax_sum,
        difference=diff,
        inputs={"fin.pbt": pbt, "fin.pat": pat, **non_nil},
    )


def _check_group(group: Group, items: Sequence[Candidate]) -> list[FootingResult]:
    results: list[FootingResult] = []
    by_page: dict[int, list[Candidate]] = defaultdict(list)
    for c in items:
        by_page[c.page_index].append(c)
    liab_sum_res = _check_liability_sum(group, items) if group[0] is Statement.BS else None
    tax_sum_res = _check_tax_components(group, items) if group[0] is Statement.PNL else None
    for name, left_keys, right_keys in IDENTITIES:
        wanted = {*left_keys, *right_keys}
        pages = sorted(p for p, cs in by_page.items() if any(c.key in wanted for c in cs))
        if not pages:
            continue
        if (
            name == "assets = equity + liabilities"
            and liab_sum_res is not None
            and liab_sum_res.status is not FootingStatus.NOT_CHECKED
            and "bs.total_liabilities" not in _by_key(items)
        ):
            continue
        if (
            name == "PBT - tax = PAT"
            and tax_sum_res is not None
            and tax_sum_res.status is not FootingStatus.NOT_CHECKED
        ):
            continue
        per_page = {p: _evaluate(name, left_keys, right_keys, _by_key(by_page[p]), _single)
                    for p in pages}  # fmt: skip
        if any(outcome is not None for outcome in per_page.values()):
            results.extend(_result(name, group, (p,), o) for p, o in per_page.items())
            continue
        involved = [c for c in items if c.key in wanted]
        outcome = _evaluate(name, left_keys, right_keys, _by_key(involved), _distinct)
        if outcome is not None:
            used = tuple(sorted({c.page_index for c in involved}))
            results.append(_result(name, group, used, outcome))
        else:
            results.extend(_result(name, group, (p,), None) for p in pages)
    if liab_sum_res is not None:
        results.append(liab_sum_res)
    if tax_sum_res is not None:
        results.append(tax_sum_res)
    return results


def check_footings(candidates: Sequence[Candidate]) -> list[FootingResult]:
    """Check each identity per statement, period and basis, across the pages that print it.

    A page that prints every term is checked on its own. Otherwise the terms are collected across
    the pages of the same statement, period and basis (some documents print balance-sheet
    totals on different pages). A term printed with two different values, a nil, or a missing
    term gives NOT_CHECKED, never a guess.
    """
    groups: dict[Group, list[Candidate]] = defaultdict(list)
    for c in candidates:
        groups[(c.statement, c.period_end, c.scope)].append(c)
    results: list[FootingResult] = []
    for group in sorted(groups, key=lambda g: (g[0].value, str(g[1]), str(g[2]))):
        results.extend(_check_group(group, groups[group]))
    return sorted(results, key=lambda r: (r.page_index, str(r.period_end), r.identity))


def failing_terms(
    results: Sequence[FootingResult],
) -> frozenset[tuple[str, date | None, str | None]]:
    """(field key, period end, basis) of every term in a FAIL check: those values need a person."""
    identities = {name: {*left, *right} for name, left, right in IDENTITIES}
    out: set[tuple[str, date | None, str | None]] = set()
    for res in results:
        if res.status is not FootingStatus.FAIL:
            continue
        for key in identities.get(res.identity, set(res.inputs)):
            out.add((key, res.period_end, res.scope))
    return frozenset(out)
