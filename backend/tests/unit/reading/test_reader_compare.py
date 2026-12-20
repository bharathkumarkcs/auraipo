"""P2.9 / Annex D.9: compare Reader A and Reader B rows. Decimal equality, no tolerance."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.reader_compare import Agreement, RowB, compare_rows
from app.reading.types import Box, Row


def row_a(label: str, values: list[str | None]) -> Row:
    box = Box(x0=0, top=0, x1=1, bottom=1)
    return Row(
        label=label, values=tuple(Decimal(v) if v else None for v in values),
        raw=tuple(v or "-" for v in values), pdf_page_index=1, top=0, bottom=1, box=box,
        confidence=Decimal("1"),
    )  # fmt: skip


@pytest.mark.unit
def test_equal_values_agree_and_differences_are_listed() -> None:
    a = [
        row_a("Revenue from Operations", ["360.08", "3626.48"]),
        row_a("Other Income", ["13.16", "72.91"]),
    ]
    b = [
        RowB("Revenue from Operations", ("360.08", "3,626.48")),
        RowB("Other income", ("13.16", "72.19")),
    ]

    result = compare_rows(a, b)

    by_label = {c.label: c for c in result.cells}
    assert by_label["Revenue from Operations"].agreement == [
        Agreement.AGREED,
        Agreement.AGREED,
    ]
    assert by_label["Other Income"].agreement == [Agreement.AGREED, Agreement.DISAGREE]
    assert result.agreed == 3 and result.disagree == 1


@pytest.mark.unit
def test_row_missing_in_one_reader_is_single_reader() -> None:
    a = [row_a("Only in A", ["1.00"])]
    b = [RowB("Only in B", ("2.00",))]

    result = compare_rows(a, b)

    assert sorted(result.only_a) == ["Only in A"] and sorted(result.only_b) == ["Only in B"]
    assert result.agreed == 0


@pytest.mark.unit
def test_dash_in_both_agrees_and_dash_against_number_disagrees() -> None:
    a = [row_a("Tax", [None, "5.00"])]
    b = [RowB("Tax", ("-", "NIL"))]

    result = compare_rows(a, b)

    assert result.cells[0].agreement == [Agreement.AGREED, Agreement.DISAGREE]


@pytest.mark.unit
def test_different_column_counts_are_reported_not_forced() -> None:
    result = compare_rows([row_a("X", ["1.00", "2.00"])], [RowB("X", ("1.00",))])

    assert result.cells[0].agreement == [Agreement.AGREED, Agreement.SINGLE_READER]


@pytest.mark.unit
def test_extra_leading_note_cell_in_reader_b_is_aligned_from_the_right() -> None:
    a = [row_a("Revenue", ["360.08", "3626.48"])]
    b = [RowB("Revenue", ("28", "360.08", "3,626.48"))]

    result = compare_rows(a, b)

    assert result.cells[0].agreement == [Agreement.AGREED, Agreement.AGREED]
    assert result.cells[0].extra_leading_b == ("28",)
