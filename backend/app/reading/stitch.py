"""Table group stitching across pages (Annex D.5).

Adjacent tables join when: B has no header or the same periods as A; the column x-positions match;
A ends near the bottom of its page and B starts near the top of the next. Each row keeps its own
`pdf_page_index`. Row-label continuity: when the caller passes an ordered statement `template`
(the reader never invents one), B's first line item must come after A's last one, at most
`MAX_TEMPLATE_GAP` template rows later. Labels not in the template fall back to geometry alone.
"""

from __future__ import annotations

from collections.abc import Sequence

from pydantic import BaseModel, ConfigDict

from app.reading.types import Column, Row, Table

COLUMN_X_TOLERANCE = 6.0
BOTTOM_FRACTION = 0.7
TOP_FRACTION = 0.3
MAX_TEMPLATE_GAP = 3


class TableGroup(BaseModel):
    model_config = ConfigDict(frozen=True)

    pages: tuple[int, ...]
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    tables: tuple[Table, ...]


def _periods(table: Table) -> list[object]:
    return [(c.period_end, c.kind) for c in table.columns]


def _has_header(table: Table) -> bool:
    return any(c.period_end is not None for c in table.columns)


def _columns_match(a: Table, b: Table) -> bool:
    if len(a.columns) != len(b.columns):
        return False
    return all(
        abs(x.edge - y.edge) <= COLUMN_X_TOLERANCE
        for x, y in zip(a.columns, b.columns, strict=True)
    )


def _normal(label: str) -> str:
    return " ".join(label.lower().split())


def _labels_continue(a: Table, b: Table, template: Sequence[str]) -> bool:
    """True unless both labels are in the template and B does not follow A's last line item."""
    if not a.rows or not b.rows:
        return True
    order = {_normal(label): i for i, label in enumerate(template)}
    last, first = order.get(_normal(a.rows[-1].label)), order.get(_normal(b.rows[0].label))
    if last is None or first is None:
        return True
    return 0 < first - last <= MAX_TEMPLATE_GAP


def _continues(a: Table, b: Table, page_height: float, template: Sequence[str] | None) -> bool:
    if b.pages[0] != a.pages[-1] + 1 or not _columns_match(a, b):
        return False
    if a.bottom < BOTTOM_FRACTION * page_height or b.top > TOP_FRACTION * page_height:
        return False
    if _has_header(b) and _periods(a) != _periods(b):
        return False
    return template is None or _labels_continue(a, b, template)


def stitch_tables(
    tables: Sequence[Table], page_height: float, template: Sequence[str] | None = None
) -> list[TableGroup]:
    groups: list[list[Table]] = []
    for table in sorted(tables, key=lambda t: (t.pages[0], t.top)):
        if groups and _continues(groups[-1][-1], table, page_height, template):
            groups[-1].append(table)
        else:
            groups.append([table])
    return [
        TableGroup(
            pages=tuple(p for t in g for p in t.pages),
            columns=g[0].columns,
            rows=tuple(r for t in g for r in t.rows),
            tables=tuple(g),
        )
        for g in groups
    ]
