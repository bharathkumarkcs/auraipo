"""Reader B cross-check: synthetic cells only (no Docling run here)."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from decimal import Decimal

import pytest
from app.reading.cross_check import (
    MAX_PAGES,
    CrossCheckKind,
    Disagreement,
    cross_check,
)
from app.reading.reader_compare import RowB
from app.reading.types import Box, Row

pytestmark = pytest.mark.unit


def _row(label: str, *raw: str, page: int = 4) -> Row:
    values = tuple(Decimal(x.replace(",", "")) if x[:1].isdigit() else None for x in raw)
    return Row(
        label=label,
        values=values,
        raw=raw,
        pdf_page_index=page,
        top=0.0,
        bottom=1.0,
        box=Box(x0=0.0, top=0.0, x1=1.0, bottom=1.0),
        confidence=Decimal("1"),
    )


def _reader_b(rows: Mapping[int, Sequence[RowB]]):  # type: ignore[no-untyped-def]
    calls: list[tuple[int, ...]] = []

    def read(pages: Sequence[int]) -> dict[int, list[RowB]]:
        calls.append(tuple(pages))
        return {p: list(rows.get(p, [])) for p in pages}

    return read, calls


def _keys(page: int, label: str) -> str | None:
    assert page == 4
    return {"revenue from operations": "fin.revenue"}.get(label.lower())


def test_agreeing_cells_give_no_disagreement() -> None:
    a = {4: [_row("Revenue from operations", "1,200.50", "980.00")]}
    read, _ = _reader_b({4: [RowB("Revenue from operations", ("1,200.50", "980.00"))]})
    assert cross_check([4], a, read, key_of=_keys) == []


def test_differing_cell_is_reported_with_field_key_page_and_both_values() -> None:
    a = {4: [_row("Revenue from operations", "1,200.50", "980.00")]}
    read, _ = _reader_b({4: [RowB("Revenue from operations", ("1,200.50", "908.00"))]})
    result = cross_check([4], a, read, key_of=_keys)
    assert result == [
        Disagreement(
            kind=CrossCheckKind.VALUE_DIFFERS,
            field_key="fin.revenue",
            page=4,
            label="Revenue from operations",
            column=1,
            value_a="980.00",
            value_b="908.00",
        )
    ]


def test_unmapped_label_keeps_field_key_none() -> None:
    a = {4: [_row("Some other line", "5")]}
    read, _ = _reader_b({4: [RowB("Some other line", ("6",))]})
    [item] = cross_check([4], a, read, key_of=_keys)
    assert item.field_key is None
    assert (item.value_a, item.value_b) == ("5", "6")


def test_rows_only_one_reader_found_are_reported() -> None:
    a = {4: [_row("Revenue from operations", "10")]}
    read, _ = _reader_b({4: [RowB("Other income", ("2",))]})
    result = cross_check([4], a, read, key_of=_keys)
    kinds = {(d.kind, d.label) for d in result}
    assert kinds == {
        (CrossCheckKind.ONLY_A, "Revenue from operations"),
        (CrossCheckKind.ONLY_B, "Other income"),
    }
    only_a = next(d for d in result if d.kind is CrossCheckKind.ONLY_A)
    assert (only_a.field_key, only_a.value_a, only_a.value_b) == (
        "fin.revenue",
        "10",
        None,
    )


def test_extra_cell_from_one_reader_is_single_reader() -> None:
    a = {4: [_row("Revenue from operations", "10")]}
    read, _ = _reader_b({4: [RowB("Revenue from operations", ("3", "10"))]})
    # a leading extra B cell ("3", a Note column) is set aside; the value cells agree
    assert cross_check([4], a, read, key_of=_keys) == []
    a2 = {4: [_row("Revenue from operations", "10", "12")]}
    read2, _ = _reader_b({4: [RowB("Revenue from operations", ("10",))]})
    [item] = cross_check([4], a2, read2, key_of=_keys)
    assert item.kind is CrossCheckKind.SINGLE_READER
    assert (item.column, item.value_a, item.value_b) == (1, "12", None)


def test_reader_b_is_called_once_with_only_the_given_pages() -> None:
    a = {4: [_row("Revenue from operations", "10")], 9: []}
    read, calls = _reader_b({})
    cross_check([9, 4, 4], a, read, key_of=_keys)
    assert calls == [(4, 9)]


@pytest.mark.parametrize("pages", [[], list(range(MAX_PAGES + 1))])
def test_no_pages_or_too_many_pages_is_refused(pages: list[int]) -> None:
    read, calls = _reader_b({})
    with pytest.raises(ValueError):
        cross_check(pages, {}, read)
    assert calls == []


def test_heading_rows_without_any_number_are_not_disagreements() -> None:
    a = {4: [_row("Revenue from operations", "10"), _row("Income", "")]}
    read, _ = _reader_b(
        {4: [RowB("Revenue from operations", ("10",)), RowB("Expenses", ("", "nan"))]}
    )
    assert cross_check([4], a, read, key_of=_keys) == []
