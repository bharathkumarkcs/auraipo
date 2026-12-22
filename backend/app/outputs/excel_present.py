"""The working's reading sheets: Summary, offer terms and book split, multi-year financials,
anchor book, exceptions, and a consistent look for every sheet.

Values here are accepted facts (with their source) or simple arithmetic on them that is labelled
as calculated. Live, Twin-checked formulas stay where build_workbook put them (rows from 2 in
columns A to E); everything here is written below them, as plain values, so no formula is added
that the Formula Twin has not registered.
"""

from __future__ import annotations

import json
from collections.abc import Mapping, Sequence
from decimal import ROUND_FLOOR, ROUND_HALF_UP, Decimal, InvalidOperation
from numbers import Number

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.worksheet import Worksheet

from app.outputs.exception_report import describe, field_name, type_name
from app.outputs.ic_note import FactRecord, Facts, long_date, period_label
from app.readiness.gates import ExceptionRecord

CRORE = Decimal(10_000_000)
TWO = Decimal("0.01")
NAVY = "1F3A5F"
HEAD_FILL = PatternFill("solid", fgColor=NAVY)
BAND_FILL = PatternFill("solid", fgColor="EEF2F7")
AMOUNT = "#,##0.00"
COUNT = "#,##0"
NOT_AVAILABLE = "Not available"


def _two(value: Decimal) -> Decimal:
    """Two decimals, half up: the same rounding as the IC note."""
    return value.quantize(TWO, ROUND_HALF_UP)


def _cr(rupees: Decimal | None) -> Decimal | None:
    return None if rupees is None else _two(rupees / CRORE)


def _source(facts: Facts, key: str, period: str = "") -> str:
    rec = facts.periodic.get((key, period)) if period else facts.static.get(key)
    return f"{rec.file_name}, PDF page {rec.pdf_page_index}" if rec is not None else ""


def _title(sheet: Worksheet, row: int, text: str) -> int:
    cell = sheet.cell(row, 1, text)
    cell.font = Font(bold=True, size=12, color=NAVY)
    return row + 1


def _header(sheet: Worksheet, row: int, titles: Sequence[str]) -> int:
    for column, title in enumerate(titles, start=1):
        cell = sheet.cell(row, column, title)
        cell.font = Font(bold=True, color="FFFFFF")
        cell.fill = HEAD_FILL
    return row + 1


def _put(sheet: Worksheet, row: int, values: Sequence[object], fmt: str = "") -> int:
    for column, value in enumerate(values, start=1):
        cell = sheet.cell(row, column, NOT_AVAILABLE if value is None else value)
        # No format given: the styling pass picks whole numbers or two decimals per value.
        if fmt and isinstance(value, Decimal) and column > 1:
            cell.number_format = fmt
    return row + 1


def _start(sheet: Worksheet) -> int:
    return sheet.max_row + 2 if sheet.max_row > 1 or sheet["A1"].value else 1


# ---------------------------------------------------------------- Summary


def _summary(book: Workbook, facts: Facts, metrics: Mapping[str, Decimal]) -> None:
    sheet = book["Summary"]
    floor = facts.num("issue.price_band_floor") or facts.num("issue.price_floor")
    cap = facts.num("issue.price_band_cap") or facts.num("issue.price_cap")
    row = _title(sheet, 4, "Key facts")
    row = _header(sheet, row, ("Item", "Value", "Unit", "Source or basis"))
    items: list[tuple[str, object, str, str]] = [
        ("Company", facts.text("issuer.legal_name"), "", _source(facts, "issuer.legal_name")),
        ("Industry", facts.text("issuer.industry"), "", _source(facts, "issuer.industry")),
        ("Price band, lower", floor, "₹ per share", _source(facts, "issue.price_band_floor")),
        ("Price band, upper", cap, "₹ per share", _source(facts, "issue.price_band_cap")),
        ("Bid lot", facts.num("issue.lot_size"), "shares", _source(facts, "issue.lot_size")),
        ("Offer for sale", facts.num("issue.ofs_shares"), "shares",
         _source(facts, "issue.ofs_shares")),
        ("Offer size at upper band", _cr(metrics.get("offer_size_upper")), "₹ crore",
         "Calculated (Issue and Offer sheet)"),
        ("Market capitalisation, upper band", _cr(metrics.get("market_cap")), "₹ crore",
         "Calculated (Valuation sheet)"),
        ("Market capitalisation, lower band", _cr(metrics.get("market_cap_lower")), "₹ crore",
         "Calculated (Valuation sheet)"),
        ("P/E at upper band", metrics.get("pe_ratio"), "times", "Calculated (Valuation sheet)"),
        ("P/E at lower band", metrics.get("pe_lower"), "times", "Calculated (Valuation sheet)"),
        ("Anchor book", _cr(facts.num("anchor.total_amount")), "₹ crore",
         _source(facts, "anchor.total_amount")),
        ("Credit rating", " ".join(filter(None, (facts.text("rating.agency"),
         facts.text("rating.grade"), facts.text("rating.outlook")))) or None, "",
         _source(facts, "rating.grade")),
        ("Bid period", _bid_period(facts), "", _source(facts, "issue.bid_open_date")),
    ]  # fmt: skip
    for label, value, unit, source in items:
        row = _put(sheet, row, (label, value, unit, source))
    row = _title(sheet, row + 1, "Sheets in this working")
    for name, what in (
        ("Issue and Offer", "Offer terms, offer size and the book split by category"),
        ("Financials", "Restated consolidated figures by year, ₹ crore"),
        ("Ratios", "Margins, growth and returns (live formulas)"),
        ("Valuation", "Market capitalisation, P/E and book value (live formulas)"),
        ("Anchor", "Anchor book size, concentration and investors"),
        ("Limits and Headroom", "Bank limits, use and headroom from the policy run"),
        ("Policy Tests", "Each policy rule with its clause and result"),
        ("Allocation", "Category amounts and application scenarios"),
        ("Sources", "Every accepted value with its file and page"),
        ("Exceptions", "Missing, conflicting, stale or unsupported items"),
    ):
        row = _put(sheet, row, (name, what))


def _bid_period(facts: Facts) -> str | None:
    start, end = facts.text("issue.bid_open_date"), facts.text("issue.bid_close_date")
    return f"{long_date(start)} to {long_date(end)}" if start and end else None


# ---------------------------------------------------------------- Issue and Offer


def _issue(book: Workbook, facts: Facts) -> None:
    sheet = book["Issue and Offer"]
    floor = facts.num("issue.price_band_floor") or facts.num("issue.price_floor")
    cap = facts.num("issue.price_band_cap") or facts.num("issue.price_cap")
    row = _title(sheet, _start(sheet), "Offer terms (accepted facts)")
    row = _header(sheet, row, ("Item", "Value", "Unit", "Source"))
    for label, key, unit in (
        ("Issue type", "issue.type", ""),
        ("Face value", "issue.face_value", "₹"),
        ("Price band, lower", "issue.price_band_floor", "₹ per share"),
        ("Price band, upper", "issue.price_band_cap", "₹ per share"),
        ("Bid lot", "issue.lot_size", "shares"),
        ("Fresh issue shares", "issue.fresh_shares", "shares"),
        ("Offer for sale shares", "issue.ofs_shares", "shares"),
        ("Employee reservation", "issue.employee_reservation_shares", "shares"),
        ("Employee discount", "issue.employee_discount_per_share", "₹ per share"),
        ("Shares before the offer", "issue.pre_offer_shares", "shares"),
        ("Shares after the offer", "issue.post_offer_shares", "shares"),
        ("QIB share of net offer", "issue.qib_pct", "%"),
        ("NII share of net offer", "issue.nii_pct", "%"),
        ("Retail share of net offer", "issue.retail_pct", "%"),
        ("Anchor share of QIB (maximum)", "issue.anchor_max_share_of_qib", "%"),
    ):
        value = facts.num(key)
        if value is not None:
            row = _put(
                sheet,
                row,
                (label, value, unit, _source(facts, key)),
                COUNT if unit == "shares" else AMOUNT,
            )
    for label, key in (
        ("Anchor bidding date", "issue.anchor_bidding_date"),
        ("Bid opens", "issue.bid_open_date"),
        ("Bid closes", "issue.bid_close_date"),
    ):
        text = facts.text(key)
        if text:
            row = _put(sheet, row, (label, long_date(text), "", _source(facts, key)))
    _book_split(sheet, row + 1, facts, floor, cap)


def _book_split(
    sheet: Worksheet, row: int, facts: Facts, floor: Decimal | None, cap: Decimal | None
) -> None:
    offered = (facts.num("issue.ofs_shares") or Decimal(0)) + (
        facts.num("issue.fresh_shares") or Decimal(0)
    )
    employees = facts.num("issue.employee_reservation_shares") or Decimal(0)
    shares = {k: facts.num(f"issue.{k}_pct") for k in ("qib", "nii", "retail")}
    if not offered or any(v is None for v in shares.values()):
        return
    net = offered - employees
    row = _title(sheet, row, "Book split by category (calculated)")
    row = _header(
        sheet,
        row,
        (
            "Category",
            "Share of net offer (%)",
            "Shares",
            "₹ crore at lower band",
            "₹ crore at upper band",
        ),
    )
    lines: list[tuple[str, Decimal | None, Decimal]] = []
    for label, key in (("QIB", "qib"), ("Non-institutional (NII)", "nii"), ("Retail", "retail")):
        pct = shares[key]
        assert pct is not None
        lines.append((label, pct, (net * pct / 100).to_integral_value(ROUND_FLOOR)))
    anchor = facts.num("anchor.total_shares")
    if anchor:
        lines.append(("of which anchor (allotted)", None, anchor))
    if employees:
        lines.append(("Employee reservation", None, employees))
    lines.append(("Total offer", None, offered))
    for label, pct, count in lines:
        row = _put(
            sheet,
            row,
            (
                label,
                pct if pct is not None else "",
                count,
                _cr(count * floor) if floor else None,
                _cr(count * cap) if cap else None,
            ),
        )
        sheet.cell(row - 1, 3).number_format = COUNT
    sheet.cell(
        row + 1,
        1,
        "Net offer = offered shares − employee reservation; category shares "
        "are rounded down to whole shares. Employee shares are shown before discount.",
    )


# ---------------------------------------------------------------- Financials and Anchor


_FIN = (
    ("Revenue from operations", "fin.revenue_from_operations"),
    ("Other income", "fin.other_income"),
    ("Total income", "fin.total_income"),
    ("Cost of materials", "fin.cost_of_materials"),
    ("Employee cost", "fin.employee_cost"),
    ("Other expenses", "fin.other_expenses"),
    ("Total expenses", "fin.total_expenses"),
    ("EBITDA (as disclosed)", "fin.ebitda_disclosed"),
    ("Finance costs", "fin.finance_costs"),
    ("Depreciation and amortisation", "fin.depreciation_amortisation"),
    ("Profit before tax", "fin.pbt"),
    ("Current tax", "fin.current_tax"),
    ("Deferred tax", "fin.deferred_tax"),
    ("Profit after tax", "fin.pat"),
)


def _financials(book: Workbook, facts: Facts) -> None:
    periods = facts.periods()
    if not periods:
        return
    sheet = book["Financials"]
    row = _title(sheet, _start(sheet), "Restated consolidated financials (₹ crore)")
    row = _header(sheet, row, ("Line item", *(period_label(p) for p in periods), "Source"))
    for label, key in _FIN:
        values = [facts.at(key, p, label) for p in periods]
        if all(v is None for v in values):
            continue
        source = next((_source(facts, key, p) for p in periods if (key, p) in facts.periodic), "")
        row = _put(sheet, row, (label, *(_cr(v) for v in values), source))
    for label, key in (("Basic EPS (₹)", "fin.eps_basic"), ("Diluted EPS (₹)", "fin.eps_diluted")):
        values = [facts.at(key, p, label) for p in periods]
        if any(v is not None for v in values):
            source = next(
                (_source(facts, key, p) for p in periods if (key, p) in facts.periodic), ""
            )
            row = _put(sheet, row, (label, *values, source))
    worth = [facts.at("fin.net_worth", "POINT:" + p.split(":", 1)[1], "Net worth") for p in periods]
    if any(v is not None for v in worth):
        row = _put(sheet, row, ("Net worth, period end", *(_cr(v) for v in worth), ""))
    sheet.cell(
        row + 1,
        1,
        "A blank or 'Not available' means the figure has not been accepted. "
        f"{period_label(periods[0])} is the latest period"
        + (" and is not annualised." if periods[0].startswith("STUB") else "."),
    )


def _anchor(book: Workbook, facts: Facts) -> None:
    amount = facts.num("anchor.total_amount")
    if amount is None:
        return
    sheet = book["Anchor"]
    row = _title(sheet, _start(sheet), "Anchor book (accepted facts)")
    row = _header(sheet, row, ("Item", "Value", "Unit", "Source"))
    for label, key, unit, scale in (
        ("Amount raised", "anchor.total_amount", "₹ crore", True),
        ("Shares allotted", "anchor.total_shares", "shares", False),
        ("Price", "anchor.price", "₹ per share", False),
        ("Investors", "anchor.num_investors", "count", False),
        ("Mutual funds", "anchor.mf_count", "count", False),
        ("Mutual fund schemes", "anchor.mf_scheme_count", "count", False),
        ("Mutual fund share", "anchor.mf_pct", "%", False),
        ("Insurer share", "anchor.insurer_pct", "%", False),
        ("Top 5 investors' share", "anchor.top5_pct", "%", False),
        ("Top 10 investors' share", "anchor.top10_pct", "%", False),
    ):
        value = facts.num(key)
        if value is None:
            continue
        shown = _cr(value) if scale else (_two(value) if unit == "%" else value)
        row = _put(
            sheet,
            row,
            (label, shown, unit, _source(facts, key)),
            COUNT if unit in {"shares", "count"} else AMOUNT,
        )
    when = facts.text("anchor.allotment_date")
    if when:
        row = _put(
            sheet,
            row,
            ("Allotment date", long_date(when), "", _source(facts, "anchor.allotment_date")),
        )
    investors = _investors(facts.text("anchor.investors"))
    if investors:
        row = _title(sheet, row + 1, "Anchor investors")
        row = _header(sheet, row, ("Investor", "Category", "Shares", "₹ crore", "% of anchor"))
        for name, category, shares, rupees in investors:
            row = _put(
                sheet,
                row,
                (name, category, shares, _cr(rupees), _two(rupees / amount * 100)),
            )
            sheet.cell(row - 1, 3).number_format = COUNT


def _investors(raw: str | None) -> list[tuple[str, str, Decimal, Decimal]]:
    try:
        items = json.loads(raw or "[]")
    except (TypeError, ValueError):
        return []
    out = []
    for item in items if isinstance(items, list) else []:
        try:
            out.append(
                (
                    " ".join(str(item["name"]).split()),
                    str(item.get("category") or ""),
                    Decimal(str(item["shares"])),
                    Decimal(str(item["amount"])),
                )
            )
        except (KeyError, InvalidOperation, TypeError):
            continue
    return sorted(out, key=lambda r: (-r[3], r[0]))


# ---------------------------------------------------------------- Exceptions and look


def _exceptions(book: Workbook, records: Sequence[ExceptionRecord]) -> None:
    sheet = book["Exceptions"]
    row = _title(sheet, _start(sheet), "Exceptions")
    if not records:
        sheet.cell(row, 1, "No exceptions: nothing is missing, conflicting, stale or in breach.")
        return
    row = _header(sheet, row, ("Type", "Field", "Detail", "Severity", "Status"))
    for record in records:
        row = _put(
            sheet,
            row,
            (
                type_name(record.category),
                field_name(record.field_key),
                describe(record),
                record.severity.title(),
                record.status.title(),
            ),
        )


_WHOLE, _TWO_DP = "#,##0", "#,##0.00"
_FORMULA_FORMATS = (("(₹)", _WHOLE), ("(x)", _TWO_DP), ("(%)", _TWO_DP), ("per share)", _TWO_DP))


def _number_formats(sheet: Worksheet) -> None:
    """Thousands separators, and two decimals where a value has a fraction. Display only."""
    for row in sheet.iter_rows(min_row=2):
        label = str(row[0].value or "")
        for cell in row:
            if cell.number_format != "General" or isinstance(cell.value, bool):
                continue
            if isinstance(cell.value, Number):
                whole = Decimal(str(cell.value)) == Decimal(str(cell.value)).to_integral_value()
                cell.number_format = _WHOLE if whole else _TWO_DP
            elif isinstance(cell.value, str) and cell.value.startswith("="):
                fmt = next((f for end, f in _FORMULA_FORMATS if label.endswith(end)), _TWO_DP)
                cell.number_format = fmt


def _style(book: Workbook) -> None:
    for sheet in book.worksheets:
        widths = {"A": 46, "B": 22, "C": 40, "D": 22, "E": 18, "F": 18, "G": 18}
        if sheet.title == "Sources":
            widths = {"A": 46, "B": 22, "C": 60}
        if sheet.title == "Exceptions":
            widths = {"A": 28, "B": 34, "C": 80, "D": 12, "E": 12}
        for column, width in widths.items():
            sheet.column_dimensions[column].width = width
        first = sheet[1]
        if sheet.title != "Summary" and any(c.value for c in first):
            for cell in first:
                if cell.value is not None:
                    cell.font = Font(bold=True, color="FFFFFF")
                    cell.fill = HEAD_FILL
            sheet.freeze_panes = "A2"
        if sheet.title != "Sources":
            _number_formats(sheet)
        for row in sheet.iter_rows(min_row=2):
            for cell in row:
                if isinstance(cell.value, str) and len(cell.value) > 40:
                    cell.alignment = Alignment(wrap_text=True, vertical="top")
    summary = book["Summary"]
    summary["A1"].font = Font(bold=True, size=16, color=NAVY)
    summary["A2"].font = Font(bold=True, color="B03A2E")


def fill_working_sheets(
    book: Workbook,
    records: Sequence[FactRecord],
    metrics: Mapping[str, Decimal],
    exceptions: Sequence[ExceptionRecord],
) -> None:
    """Write the reading sheets and style the whole working."""
    facts = Facts(records)
    _summary(book, facts, metrics)
    _issue(book, facts)
    _financials(book, facts)
    _anchor(book, facts)
    _exceptions(book, exceptions)
    _style(book)
