"""Pure Annex B calculations. Inputs are accepted, canonical Decimal facts."""

from __future__ import annotations

import ast
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from decimal import ROUND_CEILING, ROUND_FLOOR, ROUND_HALF_EVEN, Decimal, localcontext


@dataclass(frozen=True)
class Fact:
    value: Decimal
    evidence_id: str
    period_kind: str = "FULL_YEAR"
    basis: str = "RESTATED"
    scope: str = "CONSOLIDATED"
    currency: str = "INR"
    unit: str | None = None
    as_on_date: date | None = None
    state: str = "ACCEPTED"
    period_key: str | None = None

    def __post_init__(self) -> None:
        if not isinstance(self.value, Decimal) or not self.value.is_finite():
            raise TypeError("Fact value must be finite Decimal")


@dataclass(frozen=True)
class Result:
    formula_id: str
    status: str
    value: Decimal | date | None
    unit: str
    reason: str | None
    lineage: tuple[str, ...]
    version: str = "annex-b-1"
    flags: tuple[str, ...] = ()


UNITS: dict[str, str] = {
    **{f"FM-{n:02}": "PERCENT" for n in (1, 3, 4, 5, 8, 9, 22, 24, 25, 29, 32, 33, 36, 38)},
    **{f"FM-{n:02}": "RATIO" for n in (7, 10, 11, 17, 18, 20, 37)},
    **{f"FM-{n:02}": "DAYS" for n in (12, 13, 14)},
    **{f"FM-{n:02}": "INR_PER_SHARE" for n in (15, 31)},
    **{f"FM-{n:02}": "SHARES" for n in (26,)},
    **{f"FM-{n:02}": "DATE" for n in (34, 35)},
}


@dataclass(frozen=True)
class FormulaDefinition:
    formula_id: str
    expression: str
    output_unit: str
    version: str = "annex-b-1"


EXPRESSIONS = (
    "(rev-rev_prior)/rev_prior*100",
    "pbt+finance_costs+depreciation_amortisation-other_income",
    "ebitda/revenue*100",
    "pat/revenue*100",
    "(pat-pat_prior)/abs(pat_prior)*100",
    "pbt+finance_costs",
    "ebit/finance_costs",
    "pat/average(net_worth,net_worth_prior)*100",
    "ebit/(total_equity+borrowings_total)*100",
    "borrowings_total/total_equity",
    "current_assets/current_liabilities",
    "trade_receivables/revenue*days_in_period",
    "inventories/cost_of_materials*days_in_period",
    "trade_payables/cost_of_materials*days_in_period",
    "net_worth/post_issue_shares",
    "post_issue_shares*price",
    "price/eps_diluted",
    "price/nav_per_share",
    "market_cap+borrowings_total-cash_equivalents",
    "ev/ebitda",
    "price*(fresh_shares+ofs_shares)",
    "ofs_amount/(fresh_issue_amount+ofs_amount)*100",
    "total_size_gross-employee_reservation_shares*employee_discount_per_share",
    "public_post_shares/post_issue_shares*100",
    "(existing_holding_shares+proposed_shares)/post_issue_shares*100",
    "ceil(post_issue_shares*limit_pct/100)-1",
    "max(0,max_shares*price-existing_holding_amount)",
    "limit-(existing_exposure+proposed_amount)",
    "(existing_exposure+proposed_amount)/limit*100",
    "min(applicable_limits)",
    "acquisition_price*(1-stop_loss_pct/100)",
    "sum(top_k_amounts)/anchor_total_amount*100",
    "sum(category_amounts)/anchor_total_amount*100",
    "anchor_allotment_date+30 days",
    "anchor_allotment_date+90 days",
    "shares_freed/post_issue_shares*100",
    "num_applications/num_investors",
    "employee_discount_per_share/price*100",
    "value*scale(unit)",
)
FORMULA_REGISTRY = {
    f"FM-{number:02}": FormulaDefinition(
        f"FM-{number:02}", expression, UNITS.get(f"FM-{number:02}", "INR")
    )
    for number, expression in enumerate(EXPRESSIONS, start=1)
}
EXPRESSION_VARIANTS = {
    ("FM-02", "INCL_OTHER_INCOME"): "pbt+finance_costs+depreciation_amortisation+other_income",
    ("FM-08", "CLOSING_BASIS"): "pat/net_worth*100",
    ("FM-15", "PRE_ISSUE"): "net_worth/pre_issue_shares",
    ("FM-26", "NON_STRICT"): "floor(post_issue_shares*limit_pct/100)",
}
_CATEGORY_NAMES = (
    "qib",
    "anchor_qib",
    "nii_band_1",
    "nii_band_2",
    "retail",
    "employee",
)
BANK_EXPRESSIONS = tuple(
    expression
    for category in _CATEGORY_NAMES
    for price_band in ("upper", "lower")
    for expression in (
        f"issue_shares*allocation_{category}_pct/100",
        f"issue_shares*allocation_{category}_pct/100*price_{price_band}",
    )
)
BANK_EXPRESSIONS += (
    "issue_size-anchor_amount",
    "proposal_amount/(issue_size-anchor_amount)*100",
    "applications*shares_per_application",
    "applications*shares_per_application*issue_price",
    "proposal_amount/(post_issue_shares*face_value)*100",
    "proposal_amount/(post_issue_shares*issue_price)*100",
    "application_shares/oversubscription_multiple",
    "proposal_amount*funding_rate_pct*blocked_days/36500",
    "proposal_amount*fd_rate_pct*blocked_days/36500",
    "listing_price-issue_price",
    "allotted_shares*(listing_price-issue_price)",
    "allotted_shares*(listing_price-issue_price)-funding_cost",
    "(allotted_shares*(listing_price-issue_price)-funding_cost)/proposal_amount*365/blocked_days*100",
)
for _offset, _expression in enumerate(BANK_EXPRESSIONS, start=40):
    _is_amount = _offset <= 63 and _offset % 2 == 1 or _offset in {64, 67, 71, 72, 74, 75}
    _is_shares = _offset <= 63 and _offset % 2 == 0 or _offset in {66, 70}
    _unit = (
        "PERCENT"
        if _offset in {65, 68, 69, 76}
        else (
            "INR"
            if _is_amount
            else "SHARES" if _is_shares else "INR_PER_SHARE" if _offset == 73 else "INR"
        )
    )
    FORMULA_REGISTRY[f"FM-{_offset}"] = FormulaDefinition(
        f"FM-{_offset}", _expression, _unit, "annex-b-2"
    )
    UNITS[f"FM-{_offset}"] = _unit
SCALES = {
    "unit": Decimal(1),
    "thousand": Decimal(1000),
    "lakh": Decimal(100000),
    "million": Decimal(1000000),
    "crore": Decimal(10000000),
}

_OPERAND_UNITS = {
    **dict.fromkeys(
        (
            "price",
            "eps_diluted",
            "nav_per_share",
            "employee_discount_per_share",
            "acquisition_price",
        ),
        "INR_PER_SHARE",
    ),
    **dict.fromkeys(
        (
            "post_issue_shares",
            "pre_issue_shares",
            "fresh_shares",
            "ofs_shares",
            "employee_reservation_shares",
            "public_post_shares",
            "existing_holding_shares",
            "proposed_shares",
            "max_shares",
            "shares_freed",
        ),
        "SHARES",
    ),
    **dict.fromkeys(("limit_pct", "stop_loss_pct"), "PERCENT"),
    **dict.fromkeys(("num_applications", "num_investors"), "COUNT"),
    "days_in_period": "DAYS",
    "issue_shares": "SHARES",
    "post_issue_shares": "SHARES",
    "applications": "COUNT",
    "shares_per_application": "SHARES",
    "application_shares": "SHARES",
    "allotted_shares": "SHARES",
    "proposal_amount": "INR",
    "issue_size": "INR",
    "anchor_amount": "INR",
    "issue_price": "INR_PER_SHARE",
    "price_upper": "INR_PER_SHARE",
    "price_lower": "INR_PER_SHARE",
    "listing_price": "INR_PER_SHARE",
    "face_value": "INR_PER_SHARE",
    "blocked_days": "DAYS",
    "funding_rate_pct": "PERCENT",
    "fd_rate_pct": "PERCENT",
    "oversubscription_multiple": "RATIO",
}
for _category in _CATEGORY_NAMES:
    _OPERAND_UNITS[f"allocation_{_category}_pct"] = "PERCENT"
_UNIT_ALIASES = {"INR_TOTAL": "INR", "INR/SHARE": "INR_PER_SHARE", "%": "PERCENT"}
_FULL_YEAR_FORMULAS = frozenset({"FM-01", "FM-05", "FM-08", "FM-12", "FM-13", "FM-14"})


def _comparability_issue(formula_id: str, inputs: Mapping[str, Fact]) -> str | None:
    comparable = [fact for fact in inputs.values() if fact.period_kind != "STATIC"]
    periods = {fact.period_kind for fact in comparable}
    if (
        len(periods) > 1
        or ("UNKNOWN" in periods and len(comparable) > 1)
        or (formula_id in _FULL_YEAR_FORMULAS and periods - {"FULL_YEAR"})
    ):
        return "NON_COMPARABLE_PERIOD"
    period_keys = {
        fact.period_key
        for name, fact in inputs.items()
        if fact.period_kind != "STATIC" and fact.period_key and not name.endswith("_prior")
    }
    if len(period_keys) > 1:
        return "NON_COMPARABLE_PERIOD"
    basis_inputs = comparable or list(inputs.values())
    if (
        len({fact.basis for fact in basis_inputs}) > 1
        or len({fact.scope for fact in basis_inputs}) > 1
    ):
        return "BASIS_MISMATCH"
    for name, fact in inputs.items():
        expected = (
            "INR"
            if formula_id in {"FM-30", "FM-32", "FM-33", "FM-39"}
            else _OPERAND_UNITS.get(name, "INR")
        )
        if expected in {"INR", "INR_PER_SHARE"} and fact.currency != "INR":
            return "UNIT_MISMATCH"
        if fact.unit is not None:
            unit = fact.unit.upper()
            if _UNIT_ALIASES.get(unit, unit) != expected:
                return "UNIT_MISMATCH"
    return None


def display(value: Decimal, places: int) -> Decimal:
    """Presentation only; never feed a rounded result into another formula."""
    return value.quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_EVEN)


def _blocked(fid: str, reason: str, lineage: tuple[str, ...]) -> Result:
    return Result(fid, "BLOCKED", None, UNITS.get(fid, "INR"), reason, lineage)


def _registry_decimal(expression: str, inputs: Mapping[str, Fact]) -> Decimal:
    """Evaluate the registry's scalar arithmetic with Decimal and a restricted AST."""

    def exact(node: ast.AST) -> Decimal:
        if isinstance(node, ast.Name):
            if node.id not in inputs:
                raise KeyError(node.id)
            return inputs[node.id].value
        if isinstance(node, ast.Constant) and isinstance(node.value, int):
            return Decimal(node.value)
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            return -exact(node.operand)
        if isinstance(node, ast.BinOp):
            left, right = exact(node.left), exact(node.right)
            if isinstance(node.op, ast.Add):
                return left + right
            if isinstance(node.op, ast.Sub):
                return left - right
            if isinstance(node.op, ast.Mult):
                return left * right
            if isinstance(node.op, ast.Div):
                if right <= 0:
                    raise ArithmeticError("DENOM_NONPOSITIVE")
                return left / right
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and not node.keywords:
            args = [exact(arg) for arg in node.args]
            if node.func.id == "abs" and len(args) == 1:
                return abs(args[0])
            if node.func.id == "average" and args:
                return sum(args, Decimal(0)) / Decimal(len(args))
            if node.func.id == "max" and args:
                return max(args)
            if node.func.id == "min" and args:
                return min(args)
            if node.func.id == "ceil" and len(args) == 1:
                return args[0].to_integral_value(rounding=ROUND_CEILING)
            if node.func.id == "floor" and len(args) == 1:
                return args[0].to_integral_value(rounding=ROUND_FLOOR)
        raise ValueError("Unsupported scalar formula expression")

    return exact(ast.parse(expression, mode="eval").body)


_SCALAR_REGISTRY_IDS = {
    *(f"FM-{number:02}" for number in range(1, 30)),
    "FM-31",
    "FM-36",
    "FM-37",
    "FM-38",
} - {"FM-02", "FM-08", "FM-15", "FM-26"}


def evaluate(
    formula_id: str,
    inputs: Mapping[str, Fact],
    *,
    unit: str | None = None,
    strict: bool = True,
    ebitda_definition: str = "EXCL_OTHER_INCOME",
    dates: Mapping[str, date] | None = None,
    categories: Mapping[str, str] | None = None,
    target_category: str | None = None,
    k: int | None = None,
) -> Result:
    """Evaluate one versioned formula, returning a block instead of a partial number."""
    if formula_id not in FORMULA_REGISTRY:
        raise ValueError("Unknown formula")
    lineage = tuple(inputs)
    if formula_id != "FM-30":
        for fact in inputs.values():
            if fact.state != "ACCEPTED":
                return _blocked(formula_id, fact.state, lineage)
    comparable_inputs = inputs
    if formula_id == "FM-30":
        comparable_inputs = {key: fact for key, fact in inputs.items() if fact.state == "ACCEPTED"}
    if issue := _comparability_issue(formula_id, comparable_inputs):
        return _blocked(formula_id, issue, lineage)
    if formula_id == "FM-30":
        known = {key: fact.value for key, fact in inputs.items() if fact.state == "ACCEPTED"}
        blocked = tuple(key for key, fact in inputs.items() if fact.state != "ACCEPTED")
        if not known:
            return _blocked(formula_id, "ALL_LIMITS_BLOCKED", lineage)
        return Result(
            formula_id,
            "PARTIAL" if blocked else "OK",
            min(known.values()),
            "INR",
            ",".join(blocked) if blocked else None,
            lineage,
        )

    def v(name: str) -> Decimal:
        if name not in inputs:
            raise KeyError(name)
        return inputs[name].value

    def positive(name: str) -> Decimal:
        value = v(name)
        if value <= 0:
            raise ArithmeticError("DENOM_NONPOSITIVE")
        return value

    flags: tuple[str, ...] = ()
    with localcontext() as ctx:
        ctx.prec = 50
        try:
            if formula_id in {f"FM-{number}" for number in range(40, 77)}:
                expression = FORMULA_REGISTRY[formula_id].expression

                def exact(node: ast.AST) -> Decimal:
                    if isinstance(node, ast.Name):
                        return v(node.id)
                    if isinstance(node, ast.Constant) and isinstance(node.value, int):
                        return Decimal(node.value)
                    if isinstance(node, ast.BinOp):
                        left, right = exact(node.left), exact(node.right)
                        if isinstance(node.op, ast.Add):
                            return left + right
                        if isinstance(node.op, ast.Sub):
                            return left - right
                        if isinstance(node.op, ast.Mult):
                            return left * right
                        if isinstance(node.op, ast.Div):
                            if right <= 0:
                                raise ArithmeticError("DENOM_NONPOSITIVE")
                            return left / right
                    raise ValueError("Unsupported bank working expression")

                value = exact(ast.parse(expression, mode="eval").body)
                reviewer_names = {
                    "oversubscription_multiple",
                    "funding_rate_pct",
                    "fd_rate_pct",
                    "blocked_days",
                    "listing_price",
                    "allotted_shares",
                    "face_value",
                }
                flags = tuple(
                    f"REVIEWER_ASSUMPTION:{name}" for name in inputs if name in reviewer_names
                )
            elif formula_id in _SCALAR_REGISTRY_IDS:
                if formula_id == "FM-01":
                    positive("rev_prior")
                elif formula_id in {"FM-03", "FM-04"}:
                    positive("revenue")
                elif formula_id == "FM-05":
                    prior = v("pat_prior")
                    if prior == 0:
                        raise ArithmeticError("DENOM_NONPOSITIVE")
                    if (v("pat") < 0 < prior) or (prior < 0 < v("pat")):
                        flags = ("SIGN_CHANGE",)
                elif formula_id == "FM-07":
                    positive("finance_costs")
                elif formula_id == "FM-09":
                    if v("total_equity") + v("borrowings_total") <= 0:
                        raise ArithmeticError("DENOM_NONPOSITIVE")
                elif formula_id == "FM-10":
                    positive("total_equity")
                elif formula_id == "FM-11":
                    positive("current_liabilities")
                elif formula_id in {"FM-12", "FM-13", "FM-14"}:
                    if v("days_in_period") not in {Decimal(365), Decimal(366)}:
                        raise ArithmeticError("PERIOD_MISMATCH")
                    positive("revenue" if formula_id == "FM-12" else "cost_of_materials")
                elif formula_id == "FM-17" and v("eps_diluted") <= 0:
                    return Result(
                        formula_id, "NOT_MEANINGFUL", None, "RATIO", "DENOM_NONPOSITIVE", lineage
                    )
                elif formula_id == "FM-18":
                    positive("nav_per_share")
                elif formula_id == "FM-19":
                    selected = [
                        inputs[n].as_on_date
                        for n in ("market_cap", "borrowings_total", "cash_equivalents")
                    ]
                    if None in selected or len(set(selected)) > 1:
                        raise ArithmeticError("DATE_MISMATCH")
                elif formula_id == "FM-20":
                    positive("ebitda")
                elif formula_id == "FM-22":
                    if v("fresh_issue_amount") + v("ofs_amount") <= 0:
                        raise ArithmeticError("DENOM_NONPOSITIVE")
                elif formula_id in {"FM-24", "FM-25", "FM-36"}:
                    positive("post_issue_shares")
                elif formula_id in {"FM-28", "FM-29"}:
                    if (
                        inputs["limit"].as_on_date is None
                        or inputs["limit"].as_on_date != inputs["existing_exposure"].as_on_date
                    ):
                        raise ArithmeticError("DATE_MISMATCH")
                    if formula_id == "FM-29":
                        positive("limit")
                elif formula_id == "FM-31":
                    positive("acquisition_price")
                elif formula_id == "FM-37":
                    positive("num_investors")
                elif formula_id == "FM-38":
                    positive("price")
                value = _registry_decimal(FORMULA_REGISTRY[formula_id].expression, inputs)
            elif formula_id == "FM-02":
                if ebitda_definition not in {"EXCL_OTHER_INCOME", "INCL_OTHER_INCOME"}:
                    raise ValueError("Unknown EBITDA definition")
                if ebitda_definition == "EXCL_OTHER_INCOME":
                    value = _registry_decimal(FORMULA_REGISTRY[formula_id].expression, inputs)
                else:
                    value = _registry_decimal(
                        EXPRESSION_VARIANTS[(formula_id, "INCL_OTHER_INCOME")], inputs
                    )
                flags = ("EBITDA_" + ebitda_definition,)
            elif formula_id == "FM-08":
                worth = v("net_worth")
                if "net_worth_prior" in inputs:
                    worth = (worth + v("net_worth_prior")) / 2
                else:
                    flags = ("CLOSING_BASIS",)
                if worth <= 0:
                    raise ArithmeticError("DENOM_NONPOSITIVE")
                if "net_worth_prior" in inputs:
                    value = _registry_decimal(FORMULA_REGISTRY[formula_id].expression, inputs)
                else:
                    value = _registry_decimal(
                        EXPRESSION_VARIANTS[(formula_id, "CLOSING_BASIS")], inputs
                    )
            elif formula_id == "FM-15":
                shares = (
                    "post_issue_shares" if "post_issue_shares" in inputs else "pre_issue_shares"
                )
                positive(shares)
                if shares == "post_issue_shares":
                    value = _registry_decimal(FORMULA_REGISTRY[formula_id].expression, inputs)
                else:
                    value = _registry_decimal(
                        EXPRESSION_VARIANTS[(formula_id, "PRE_ISSUE")], inputs
                    )
            elif formula_id == "FM-26":
                value = _registry_decimal(
                    (
                        FORMULA_REGISTRY[formula_id].expression
                        if strict
                        else EXPRESSION_VARIANTS[(formula_id, "NON_STRICT")]
                    ),
                    inputs,
                )
            elif formula_id in {"FM-32", "FM-33"}:
                total = positive("anchor_total_amount")
                amounts = {
                    key: fact.value for key, fact in inputs.items() if key != "anchor_total_amount"
                }
                if formula_id == "FM-32":
                    if k not in {1, 5, 10}:
                        raise ValueError("k must be 1, 5 or 10")
                    value = (
                        sum(sorted(amounts.values(), reverse=True)[:k], Decimal(0)) / total * 100
                    )
                else:
                    if categories is None or target_category is None:
                        raise KeyError("categories")
                    if sum(amounts.values(), Decimal(0)) != total:
                        raise ArithmeticError("ANCHOR_TOTAL_MISMATCH")
                    value = (
                        sum(
                            (
                                amount
                                for key, amount in amounts.items()
                                if categories.get(key) == target_category
                            ),
                            Decimal(0),
                        )
                        / total
                        * 100
                    )
            elif formula_id in {"FM-34", "FM-35"}:
                if dates is None or "anchor_allotment_date" not in dates:
                    raise KeyError("anchor_allotment_date")
                anchor_date = dates["anchor_allotment_date"] + timedelta(
                    days=30 if formula_id == "FM-34" else 90
                )
                return Result(
                    formula_id,
                    "OK",
                    anchor_date,
                    "DATE",
                    None,
                    lineage,
                    flags=("UNVERIFIED_ICDR",),
                )
            else:
                if unit not in SCALES:
                    raise ArithmeticError("UNIT_UNKNOWN")
                value = v("value") * SCALES[unit]
        except KeyError as exc:
            return _blocked(formula_id, f"MISSING_INPUT:{exc.args[0]}", lineage)
        except ArithmeticError as exc:
            return _blocked(formula_id, str(exc), lineage)
    return Result(
        formula_id,
        "OK",
        value,
        UNITS.get(formula_id, "INR"),
        None,
        lineage,
        flags=flags,
    )
