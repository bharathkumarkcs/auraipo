"""Deterministic extractor for restated financial tables (P3.2). No AI.

Takes tables from the table reader, decides the statement type, resolves column periods, maps
printed labels to field keys with the rules in fields/label_rules_financials.yaml, and returns
one candidate per row and period. Unmapped rows are listed, never guessed. A dash or NIL cell is
a candidate with value None and `is_nil` True (never zero).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from functools import lru_cache
from pathlib import Path

import yaml
from pydantic import BaseModel, ConfigDict

from app.extract.statements import (
    Statement,
    detect_statement,
    normalise_label,
    strip_enumerators,
)
from app.reading.types import Column, Flag, PeriodKind, Row, Table

__all__ = [
    "NO_MAPPING",
    "Statement",
    "detect_statement",
    "extract_financials",
    "map_label",
    "map_labels",
    "normalise_label",
]

RULES_PATH = Path(__file__).resolve().parents[3] / "fields" / "label_rules_financials.yaml"
COLUMN_X_TOLERANCE = 6  # points
NO_MAPPING = "NO_MAPPING"
# "(₹ in Lakhs)", "(Rs. million)" inside a printed label is a unit note, not part of the name.
_UNIT_PARENS = re.compile(
    r"\(\s*(?:₹|rs\.?|inr)[^)]*\)"
    r"|\(\s*in\s+(?:₹|rs\.?|inr)[^)]*\)"
    r"|(?:₹|\brs\.?|\binr)\s*(?:in\s+)?(?:millions?|lakhs?|lacs?|crores?)\b",
    re.I,
)
# Column-reference letters Schedule III filings print after a label: "(E = A/C)", "(D=A/B)".
_NOTE_FORMULA = re.compile(r"\(\s*[A-Za-z]\s*=[^)]*\)")
# "Basic and Diluted", "Basic / Diluted": one printed figure serves both per-share lines.
_MERGED_EPS = re.compile(r"(?:^|.* )basic (?:and |/ ?)?diluted(?: .*)?$")
_EPS_BASIC = "fin.eps_basic"
_EPS_DILUTED = "fin.eps_diluted"
NIL_TOKENS = frozenset({"-", "–", "—", "nil", "NIL", "Nil"})
YEAR = re.compile(r"(?<!\d)(20\d{2})(?!\d)")


class Candidate(BaseModel):
    model_config = ConfigDict(frozen=True)

    key: str
    label: str
    value: Decimal | None
    is_nil: bool
    period_end: date | None
    period_kind: PeriodKind
    page_index: int
    row_top: Decimal
    unit_scale: int | None
    scope: str | None
    statement: Statement
    raw: str
    flags: tuple[Flag, ...] = ()
    bbox: tuple[Decimal, Decimal, Decimal, Decimal] | None = None  # x0, top, x1, bottom, PDF points
    unit: str = ""
    period: str = ""
    basis: str = ""
    cell: str = ""
    confidence: Decimal = Decimal("0.90")
    confidence_basis: str = "rule"


class Unmapped(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    page_index: int
    statement: Statement
    status: str = NO_MAPPING  # no rule maps this printed label: listed, never guessed


class Extraction(BaseModel):
    model_config = ConfigDict(frozen=True)

    candidates: tuple[Candidate, ...]
    unmapped: tuple[Unmapped, ...]


@dataclass(frozen=True)
class _Rule:
    key: str
    exact: tuple[str, ...]
    prefix: tuple[str, ...]
    pattern: tuple[re.Pattern[str], ...]

    def matches(self, text: str) -> bool:
        return (
            text in self.exact
            or any(text.startswith(p) for p in self.prefix)
            or any(p.fullmatch(text) for p in self.pattern)
        )


@lru_cache(maxsize=1)
def load_rules() -> dict[Statement, list[_Rule]]:
    raw = yaml.safe_load(RULES_PATH.read_text(encoding="utf-8"))
    return {
        Statement(statement): [
            _Rule(
                key,
                tuple(rule.get("exact", ())),
                tuple(rule.get("prefix", ())),
                tuple(re.compile(p) for p in rule.get("pattern", ())),
            )
            for key, rule in rules.items()
        ]
        for statement, rules in raw.items()
    }


def _clean(label: str) -> str:
    return normalise_label(_NOTE_FORMULA.sub(" ", _UNIT_PARENS.sub(" ", label)))


def map_label(label: str, statement: Statement) -> str | None:
    """The field key for a printed label, or None (NO_MAPPING). The printed form is tried first,
    then the form without item enumerators ("(a)", "VI", "1", trailing "(A)")."""
    text = _clean(label)
    stripped = strip_enumerators(text)
    for candidate in dict.fromkeys((text, stripped)):
        for rule in load_rules().get(statement, []):
            if candidate and rule.matches(candidate):
                return rule.key
    if statement in (Statement.PNL, Statement.BS):
        return _key_figure(text, stripped)
    return None


def map_labels(label: str, statement: Statement) -> list[str]:
    """Every field key a printed label stands for: a merged "Basic and Diluted" row gives both
    per-share keys (the one printed figure is read once for each); any other label gives one."""
    key = map_label(label, statement)
    if key is None:
        return []
    if key == _EPS_DILUTED and _MERGED_EPS.match(_clean(label)):
        return [_EPS_BASIC, _EPS_DILUTED]
    return [key]


_KEY_FIGURES = frozenset({"fin.net_worth", "fin.ebitda_disclosed", "fin.pat"})


def _key_figure(*candidates: str) -> str | None:
    """Key-figure rows (EBITDA, PAT, net worth) printed inside an income or balance table.

    Only the exact summary labels count, so a longer line of prose or a ratio never maps.
    """
    for rule in load_rules().get(Statement.SUMMARY, []):
        if rule.key in _KEY_FIGURES and any(c in rule.exact for c in candidates if c):
            return rule.key
    return None


def _repair_year_only(columns: tuple[Column, ...]) -> tuple[Column, ...]:
    """A column with a year but no date takes its left neighbour's day and month."""
    fixed: list[Column] = []
    for column in columns:
        left = fixed[-1] if fixed else None
        year = YEAR.findall(column.header)
        if column.period_end is None and left and left.period_end and year:
            try:
                end = date(int(year[-1]), left.period_end.month, left.period_end.day)
            except ValueError:
                end = None
            if end and end < left.period_end:
                column = column.model_copy(update={"period_end": end, "kind": left.kind})
        fixed.append(column)
    return tuple(fixed)


def _complete(table: Table) -> bool:
    return bool(table.columns) and all(c.period_end for c in table.columns)


def _edges_match(a: Table, b: Table) -> bool:
    return len(a.columns) == len(b.columns) and all(
        abs(x.edge - y.edge) <= COLUMN_X_TOLERANCE
        for x, y in zip(a.columns, b.columns, strict=True)
    )


def _same_scope(a: Table, b: Table) -> bool:
    return not (a.scope and b.scope and a.scope != b.scope)


def _is_continuation(reference: Table | None, table: Table) -> bool:
    if reference is None:
        return False
    page_gap = table.pages[0] - reference.pages[-1]
    return 0 <= page_gap <= 2 and _same_scope(reference, table) and _edges_match(reference, table)


def resolve_periods(tables: list[Table]) -> list[Table]:
    """Fill missing column periods, scope and unit from an adjacent same-scope continuation."""
    resolved: list[Table] = []
    reference: Table | None = None
    for table in sorted(tables, key=lambda t: (t.pages[0], t.top)):
        table = table.model_copy(update={"columns": _repair_year_only(table.columns)})
        if not _complete(table) and _is_continuation(reference, table):
            assert reference is not None
            table = table.model_copy(
                update={
                    "columns": tuple(
                        c.model_copy(update={"period_end": r.period_end, "kind": r.kind})
                        for c, r in zip(table.columns, reference.columns, strict=True)
                    ),
                    "scope": table.scope or reference.scope,
                    "unit": (table.unit if table.unit and table.unit.scale else reference.unit),
                }
            )
        elif _complete(table) and not table.unit.scale and _is_continuation(reference, table):
            assert reference is not None
            # a continuation that repeats the column header but not the unit line
            table = table.model_copy(
                update={"unit": reference.unit, "scope": table.scope or reference.scope}
            )
        if _complete(table):
            reference = table
        resolved.append(table)
    return resolved


def _decimal_box(row: Row) -> tuple[Decimal, Decimal, Decimal, Decimal]:
    box = row.box
    return (
        Decimal(str(box.x0)),
        Decimal(str(box.top)),
        Decimal(str(box.x1)),
        Decimal(str(box.bottom)),
    )


_SCALE_UNITS = {
    1: "INR",
    1000: "INR thousand",
    100000: "INR lakh",
    1000000: "INR million",
    10000000: "INR crore",
}
_PER_SHARE_KEYS = frozenset({"fin.eps_basic", "fin.eps_diluted"})
_SCOPE_BASIS = {
    "restated_consolidated": "Restated Consolidated",
    "restated_standalone": "Restated Standalone",
    "consolidated": "Consolidated",
    "standalone": "Standalone",
}


def _unit_label(key: str, scale: Decimal | None) -> str:
    if key in _PER_SHARE_KEYS:
        return "INR per share"
    if scale is None:
        return ""
    return _SCALE_UNITS.get(int(scale), "")


def _period_label(period_end: date | None, kind: PeriodKind) -> str:
    if period_end is None:
        return ""
    if kind is PeriodKind.UNKNOWN:
        return period_end.isoformat()
    return f"{period_end.isoformat()} ({kind.value})"


def _basis_label(scope: str | None) -> str:
    if not scope:
        return ""
    return _SCOPE_BASIS.get(scope, scope.replace("_", " ").title())


_SECTION_SUBTOTAL_KEYS = {
    "financial assets": "fin.total_financial_assets",
    "non financial assets": "fin.total_non_financial_assets",
    "financial liabilities": "fin.total_financial_liabilities",
    "non financial liabilities": "fin.total_non_financial_liabilities",
    "equity": "bs.total_equity",
    "current assets": "bs.total_current_assets",
    "non current assets": "bs.total_non_current_assets",
    "current liabilities": "bs.total_current_liabilities",
    "non current liabilities": "bs.total_non_current_liabilities",
}
_SUMMARY_BREAK_KEYS = frozenset(
    {"bs.total_assets", "bs.total_liabilities", "bs.total_equity_and_liabilities"}
)


def _decimals(value: Decimal) -> int:
    exponent = value.as_tuple().exponent
    return -exponent if isinstance(exponent, int) and exponent < 0 else 0


def _section_subtotal_key(
    table: Table, row_index: int, row: Row, statement: Statement
) -> str | None:
    """Resolve an unlabelled BS subtotal only when a nearby heading and column sum both agree."""
    if statement is not Statement.BS or row.label.strip() or not row.section_heading:
        return None
    heading_key = strip_enumerators(normalise_label(row.section_heading))
    target_key = _SECTION_SUBTOTAL_KEYS.get(heading_key)
    if target_key is None:
        return None
    component_rows: list[Row] = []
    for idx in range(row_index - 1, -1, -1):
        prev = table.rows[idx]
        if prev.section_heading != row.section_heading or not prev.label.strip():
            break
        mapped_prev = map_label(prev.label, statement)
        if mapped_prev in _SUMMARY_BREAK_KEYS:
            break
        component_rows.append(prev)
    if not component_rows:
        return None
    checked_cols = 0
    for col_idx, total_val in enumerate(row.values):
        if total_val is None:
            continue
        col_items: list[Decimal] = []
        for prev in component_rows:
            if col_idx < len(prev.values):
                cell_val = prev.values[col_idx]
                if cell_val is not None:
                    col_items.append(cell_val)
        if not col_items:
            return None
        col_sum = sum(col_items, Decimal(0))
        places = max([_decimals(total_val), *(_decimals(v) for v in col_items)])
        tolerance = Decimal(1).scaleb(-places)
        if abs(col_sum - total_val) > tolerance:
            return None
        checked_cols += 1
    return target_key if checked_cols > 0 else None


def _summary_kinds(columns: tuple[Column, ...]) -> tuple[Column, ...]:
    """A summary table mixes a stub and fiscal years; the shared day and month is the year end."""
    ends = [(c.period_end.month, c.period_end.day) for c in columns if c.period_end]
    if not ends:
        return columns
    year_end = max(set(ends), key=ends.count)
    return tuple(
        (
            c.model_copy(
                update={
                    "kind": (
                        PeriodKind.FULL_YEAR
                        if (c.period_end.month, c.period_end.day) == year_end
                        else PeriodKind.STUB
                    )
                }
            )
            if c.period_end
            else c
        )
        for c in columns
    )


def flow_period_kinds(columns: tuple[Column, ...], statement: Statement) -> tuple[Column, ...]:
    """A profit and loss or cash flow covers a period; an "as at" heading over it is a print quirk.

    The date shared by most columns (the year end) makes those columns full years; any other date
    is a stub. Balance sheets keep their point-in-time columns.
    """
    if statement is Statement.SUMMARY:
        return _summary_kinds(columns)
    if statement is Statement.BS or not any(c.kind is PeriodKind.POINT for c in columns):
        return columns
    ends = [(c.period_end.month, c.period_end.day) for c in columns if c.period_end]
    if not ends:
        return columns
    year_end = max(set(ends), key=ends.count)
    out: list[Column] = []
    for c in columns:
        if c.kind is not PeriodKind.POINT or c.period_end is None:
            out.append(c)
            continue
        same = (c.period_end.month, c.period_end.day) == year_end
        out.append(c.model_copy(update={"kind": PeriodKind.FULL_YEAR if same else PeriodKind.STUB}))
    return tuple(out)


_POINT_KEYS = frozenset({"fin.net_worth"})


def _point_columns(columns: tuple[Column, ...]) -> tuple[Column, ...]:
    return tuple(c.model_copy(update={"kind": PeriodKind.POINT}) for c in columns)


def _candidates(
    table: Table, statement: Statement, table_index: int = 0
) -> tuple[list[Candidate], list[Unmapped]]:
    found: list[Candidate] = []
    missed: list[Unmapped] = []
    scale = table.unit.scale if table.unit else None
    columns = flow_period_kinds(table.columns, statement)
    for row_index, row in enumerate(table.rows):
        keys = map_labels(row.label, statement)
        conf_basis = "rule"
        if not keys:
            subtotal = _section_subtotal_key(table, row_index, row, statement)
            keys = [subtotal] if subtotal is not None else []
            conf_basis = "table_validation"
        if not keys:
            missed.append(
                Unmapped(label=row.label, page_index=row.pdf_page_index, statement=statement)
            )
            continue
        for key in keys:
            found += _row_candidates(
                table, statement, (table_index, row_index), row, key, conf_basis,
                columns, scale,
            )  # fmt: skip
    return found, missed


def _row_flags(table: Table, row: Row, key: str, scale: Decimal | None) -> list[Flag]:
    flags: list[Flag] = list(row.flags)
    if scale is None and key not in _PER_SHARE_KEYS:
        flags.append(Flag(code="UNIT_UNKNOWN", detail="no unit statement on table"))
    if not table.scope:
        flags.append(Flag(code="BASIS_UNKNOWN", detail="no scope heading on table"))
    return flags


def _row_confidence(flags: list[Flag], conf_basis: str) -> Decimal:
    if any(f.code == "LOW_OCR_CONFIDENCE" for f in flags):
        return Decimal("0.55")
    if conf_basis == "table_validation":
        return Decimal("0.95")
    return Decimal("0.90") if not flags else Decimal("0.75")


def _row_candidates(
    table: Table,
    statement: Statement,
    position: tuple[int, int],
    row: Row,
    key: str,
    conf_basis: str,
    columns: tuple[Column, ...],
    scale: Decimal | None,
) -> list[Candidate]:
    table_index, row_index = position
    basis = _basis_label(table.scope)
    unit = _unit_label(key, scale)
    row_columns = _point_columns(columns) if key in _POINT_KEYS else columns
    base_flags = _row_flags(table, row, key, scale)
    row_conf = _row_confidence(base_flags, conf_basis)
    found: list[Candidate] = []
    for col_index, (column, value, raw) in enumerate(
        zip(row_columns, row.values, row.raw, strict=False)
    ):
        row_flags = list(base_flags)
        if column.period_end is None:
            row_flags.append(Flag(code="PERIOD_UNKNOWN", detail="no period on column"))
        found.append(
            Candidate(
                key=key,
                label=row.label,
                value=value,
                is_nil=value is None and raw in NIL_TOKENS,
                period_end=column.period_end,
                period_kind=column.kind,
                page_index=row.pdf_page_index,
                row_top=Decimal(str(row.top)),
                unit_scale=int(scale) if scale else None,
                scope=table.scope,
                statement=statement,
                raw=raw,
                flags=tuple(row_flags),
                bbox=_decimal_box(row),
                unit=unit,
                period=_period_label(column.period_end, column.kind),
                basis=basis,
                cell=f"t{table_index}:r{row_index}:c{col_index}",
                confidence=row_conf,
                confidence_basis=conf_basis,
            )
        )
    return found


def _flag_duplicates(candidates: list[Candidate]) -> list[Candidate]:
    seen: dict[tuple[str, date | None, int], int] = {}
    for c in candidates:
        seen[(c.key, c.period_end, c.page_index)] = (
            seen.get((c.key, c.period_end, c.page_index), 0) + 1
        )
    flag = Flag(code="DUPLICATE_LABEL", detail="two rows map to one field in one table")
    return [
        (
            c.model_copy(update={"flags": (*c.flags, flag)})
            if seen[(c.key, c.period_end, c.page_index)] > 1
            else c
        )
        for c in candidates
    ]


def extract_financials(tables: list[Table]) -> Extraction:
    candidates: list[Candidate] = []
    unmapped: list[Unmapped] = []
    last = Statement.UNKNOWN
    for table_index, table in enumerate(resolve_periods(tables)):
        statement = detect_statement(table)
        if statement is Statement.UNKNOWN:
            statement = last  # a continuation table without its own marker rows
        last = statement
        found, missed = _candidates(table, statement, table_index)
        candidates += found
        unmapped += missed
    return Extraction(candidates=tuple(_flag_duplicates(candidates)), unmapped=tuple(unmapped))
