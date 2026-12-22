"""Plain-English names for field keys and periods, shared by the Excel working and the reports."""

from __future__ import annotations

from datetime import date

_KNOWN = {
    "issuer.legal_name": "Company name",
    "issuer.cin": "CIN",
    "issue.price_band_floor": "Price band (lower)",
    "issue.price_band_cap": "Price band (upper)",
    "issue.price_floor": "Price band (lower)",
    "issue.price_cap": "Price band (upper)",
    "issue.lot_size": "Bid lot (shares)",
    "issue.total_size_gross": "Offer size",
    "issue.ofs_amount": "Offer for sale amount",
    "issue.ofs_shares": "Offer for sale shares",
    "issue.post_offer_shares": "Shares after the offer",
    "issue.pre_offer_shares": "Shares before the offer",
    "fin.revenue_from_operations": "Revenue from operations",
    "fin.pat": "Profit after tax",
    "fin.pbt": "Profit before tax",
    "fin.ebitda_disclosed": "EBITDA",
    "fin.eps_diluted": "Diluted EPS",
    "fin.eps_basic": "Basic EPS",
    "fin.net_worth": "Net worth",
    "anchor.total_amount": "Anchor amount",
    "anchor.total_shares": "Anchor shares",
}
_ACRONYMS = {
    "pat": "PAT",
    "pbt": "PBT",
    "eps": "EPS",
    "ebitda": "EBITDA",
    "ofs": "OFS",
    "qib": "QIB",
    "nii": "NII",
    "cin": "CIN",
    "pe": "P/E",
    "pb": "P/B",
    "ronw": "RoNW",
    "mf": "MF",
    "ppe": "PPE",
    "cwip": "CWIP",
    "roc": "RoC",
    "frn": "FRN",
    "icdr": "ICDR",
    "upi": "UPI",
    "pct": "%",
    "brlm": "BRLM",
    "nav": "NAV",
}
_MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")


def field_label(field_key: str) -> str:
    """'fin.pat' -> 'Profit after tax'; unknown keys are spelled out from their parts."""
    base, _, suffix = field_key.partition("[")
    if base in _KNOWN:
        label = _KNOWN[base]
    else:
        words = base.split(".", 1)[-1].replace("_", " ").split()
        label = " ".join(_ACRONYMS.get(w.lower(), w) for w in words)
        label = label[:1].upper() + label[1:]
    return f"{label} ({suffix.rstrip(']')})" if suffix else label


def period_name(period_key: str) -> str:
    """'FULL_YEAR:2026-03-31' -> 'FY26'; 'STUB:2026-06-30' -> '3M FY27'; 'STATIC' -> ''."""
    kind, _, end = (period_key or "").partition(":")
    try:
        day = date.fromisoformat(end[:10])
    except ValueError:
        return ""
    fiscal = day.year if day.month <= 3 else day.year + 1
    if kind == "FULL_YEAR":
        return f"FY{fiscal % 100:02d}"
    if kind == "STUB":
        return f"{(day.month - 3) % 12 or 12}M FY{fiscal % 100:02d}"
    return f"{day.day} {_MONTHS[day.month - 1]} {day.year}"


def field_with_period(field_key: str, period_key: str = "") -> str:
    period = period_name(period_key)
    return f"{field_label(field_key)}, {period}" if period else field_label(field_key)


# Same plain names as the web desk (web/components/checks/words.ts).
FORMULA_NAMES = {
    "FM-01": "Revenue growth %",
    "FM-02": "EBITDA",
    "FM-03": "EBITDA margin %",
    "FM-04": "Profit margin (PAT) %",
    "FM-05": "Profit growth (PAT) %",
    "FM-06": "EBIT",
    "FM-07": "Interest cover",
    "FM-08": "Return on equity %",
    "FM-09": "Return on capital %",
    "FM-10": "Debt to equity",
    "FM-11": "Current ratio",
    "FM-12": "Days to collect payment",
    "FM-13": "Days of stock",
    "FM-14": "Days to pay suppliers",
    "FM-15": "Book value per share",
    "FM-16": "Market value after the issue",
    "FM-17": "Price to earnings (P/E)",
    "FM-18": "Price to book (P/B)",
    "FM-19": "Enterprise value",
    "FM-20": "EV to EBITDA",
    "FM-21": "Issue size (check)",
    "FM-22": "Share of the issue sold by existing owners %",
    "FM-23": "Net issue after discount",
    "FM-24": "Shares that trade freely after the issue %",
    "FM-25": "Bank holding %",
    "FM-26": "Most shares the bank can hold",
    "FM-27": "Most money for a share cap",
    "FM-28": "Room left under group or industry limit",
    "FM-29": "Limit used %",
    "FM-30": "Most the bank may put in",
    "FM-31": "Stop-loss price",
    "FM-32": "Top anchor investors' share %",
    "FM-33": "Anchor share by investor type %",
    "FM-34": "Anchor lock-in ends (first)",
    "FM-35": "Anchor lock-in ends (second)",
    "FM-36": "Shares freed on a date",
    "FM-37": "Applications per investor",
    "FM-38": "Employee discount %",
    "FM-39": "Unit conversion",
}
_INPUT_NAMES = {
    "acquisition_price": "the bank's purchase price per share",
    "limit": "the bank's approved limit",
    "limit_pct": "the holding limit (%)",
    "existing_holding_shares": "the bank's current holding",
    "proposed_shares": "the shares the bank proposes to buy",
    "public_post_shares": "public shares after the issue",
    "nav_per_share": "net asset value per share",
    "stop_loss_pct": "the stop-loss %",
}


def formula_name(formula_id: str) -> str:
    """ "FM-21" becomes "Issue size (check) (FM-21)"; anything else is returned unchanged."""
    name = FORMULA_NAMES.get(formula_id)
    return f"{name} ({formula_id})" if name else formula_id


def input_name(key: str) -> str:
    return _INPUT_NAMES.get(key) or field_label(key)
