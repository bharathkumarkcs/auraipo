"""More live formulas for the working: margins, growth and returns by year, valuation at both
ends of the band, offer size and employee discount.

Each one is a registry formula (FM-xx) over accepted facts in the Sources sheet, so the Formula
Twin checks it like every other formula. A metric whose inputs are not all accepted is left out;
nothing is estimated. Labels and a plain "how calculated" line travel with each formula.
"""

from __future__ import annotations

from collections.abc import Collection, Mapping

from app.outputs.labels import period_name

# metric id -> (label, how it is calculated)
LABELS: dict[str, tuple[str, str]] = {
    "market_cap": ("Market capitalisation at upper band (₹)", "Post-issue shares × upper band"),
    "ebitda": ("EBITDA, calculated (₹)", "PBT + finance costs + depreciation − other income"),
    "pat_margin": ("PAT margin, latest year (%)", "PAT ÷ revenue from operations × 100"),
    "debt_to_equity": ("Debt to equity (x)", "Borrowings ÷ total equity"),
    "pe_ratio": ("P/E at upper band (x)", "Upper band ÷ diluted EPS"),
    "pb_ratio": ("P/B at upper band (x)", "Upper band ÷ NAV per share"),
    "free_float_pct": ("Post-issue free float (%)", "Public shares ÷ post-issue shares × 100"),
    "bank_holding_pct": (
        "Bank holding after allotment (%)",
        "(Existing + proposed shares) ÷ post-issue shares × 100",
    ),
    "market_cap_lower": (
        "Market capitalisation at lower band (₹)",
        "Post-issue shares × lower band",
    ),
    "pe_lower": ("P/E at lower band (x)", "Lower band ÷ diluted EPS"),
    "book_value_per_share": (
        "Book value per share, post-issue shares (₹ per share)",
        "Latest net worth ÷ post-issue shares",
    ),
    "offer_size_upper": ("Offer size at upper band (₹)", "Upper band × (fresh + OFS shares)"),
    "employee_discount_pct": (
        "Employee discount (% of upper band)",
        "Employee discount ÷ upper band × 100",
    ),
}

Spec = tuple[str, str, dict[str, str], str]  # metric id, formula id, operand -> source key, sheet


def _years(keys: Collection[str], field: str) -> list[str]:
    prefix = f"{field}__FULL_YEAR:"
    return sorted((k.split("__", 1)[1] for k in keys if k.startswith(prefix)), reverse=True)


def _first(keys: Collection[str], *options: str) -> str | None:
    return next((k for k in options if k in keys), None)


def _yearly(keys: Collection[str]) -> list[Spec]:
    rev, pat, ebitda = "fin.revenue_from_operations", "fin.pat", "fin.ebitda_disclosed"
    years = _years(keys, rev)[:3]
    out: list[Spec] = []
    for index, period in enumerate(years):
        tag = period_name(period)
        end = period.split(":", 1)[1]
        if f"{ebitda}__{period}" in keys:
            out.append(
                (
                    f"ebitda_margin_{tag}",
                    "FM-03",
                    {"ebitda": f"{ebitda}__{period}", "revenue": f"{rev}__{period}"},
                    "Ratios",
                )
            )
        if f"{pat}__{period}" in keys:
            out.append(
                (
                    f"pat_margin_{tag}",
                    "FM-04",
                    {"pat": f"{pat}__{period}", "revenue": f"{rev}__{period}"},
                    "Ratios",
                )
            )
        if index + 1 < len(years):
            prior = years[index + 1]
            out.append(
                (
                    f"revenue_growth_{tag}",
                    "FM-01",
                    {"rev": f"{rev}__{period}", "rev_prior": f"{rev}__{prior}"},
                    "Ratios",
                )
            )
            if f"{pat}__{period}" in keys and f"{pat}__{prior}" in keys:
                out.append(
                    (
                        f"pat_growth_{tag}",
                        "FM-05",
                        {"pat": f"{pat}__{period}", "pat_prior": f"{pat}__{prior}"},
                        "Ratios",
                    )
                )
            worth, worth_prior = (
                f"fin.net_worth__POINT:{end}",
                f"fin.net_worth__POINT:{prior.split(':', 1)[1]}",
            )
            if f"{pat}__{period}" in keys and worth in keys and worth_prior in keys:
                out.append(
                    (
                        f"ronw_{tag}",
                        "FM-08",
                        {
                            "pat": f"{pat}__{period}",
                            "net_worth": worth,
                            "net_worth_prior": worth_prior,
                        },
                        "Ratios",
                    )
                )
    return out


def _valuation(keys: Collection[str], operands: Mapping[str, str]) -> list[Spec]:
    out: list[Spec] = []
    floor = _first(keys, "issue.price_band_floor", "issue.price_floor")
    cap = _first(keys, "issue.price_band_cap", "issue.price_cap")
    shares, eps = operands.get("post_issue_shares"), operands.get("eps_diluted")
    if floor and shares:
        out.append(
            (
                "market_cap_lower",
                "FM-16",
                {"post_issue_shares": shares, "price": floor},
                "Valuation",
            )
        )
    if floor and eps:
        out.append(("pe_lower", "FM-17", {"price": floor, "eps_diluted": eps}, "Valuation"))
    worths = sorted(k for k in keys if k.startswith("fin.net_worth__POINT:"))
    if worths and shares:
        out.append(
            (
                "book_value_per_share",
                "FM-15",
                {"net_worth": worths[-1], "post_issue_shares": shares},
                "Valuation",
            )
        )
    fresh, ofs = _first(keys, "issue.fresh_shares"), _first(keys, "issue.ofs_shares")
    if cap and fresh and ofs:
        out.append(
            (
                "offer_size_upper",
                "FM-21",
                {"price": cap, "fresh_shares": fresh, "ofs_shares": ofs},
                "Issue and Offer",
            )
        )
    discount = _first(keys, "issue.employee_discount_per_share")
    if cap and discount:
        out.append(
            (
                "employee_discount_pct",
                "FM-38",
                {"employee_discount_per_share": discount, "price": cap},
                "Issue and Offer",
            )
        )
    return out


def extra_specs(keys: Collection[str], operands: Mapping[str, str]) -> list[Spec]:
    """Formulas to add, given the Sources keys and the resolved shared operands."""
    return [*_valuation(keys, operands), *_yearly(keys)]


def label_for(metric_id: str) -> tuple[str, str]:
    if metric_id in LABELS:
        return LABELS[metric_id]
    stem, _, tag = metric_id.rpartition("_")
    words = {
        "ebitda_margin": ("EBITDA margin", "EBITDA ÷ revenue from operations × 100"),
        "pat_margin": ("PAT margin", "PAT ÷ revenue from operations × 100"),
        "revenue_growth": ("Revenue growth", "(Revenue − prior-year revenue) ÷ prior year × 100"),
        "pat_growth": ("PAT growth", "(PAT − prior-year PAT) ÷ |prior-year PAT| × 100"),
        "ronw": ("Return on net worth", "PAT ÷ average of opening and closing net worth × 100"),
    }
    if stem in words:
        label, how = words[stem]
        return f"{label}, {tag} (%)", how
    return metric_id, ""
