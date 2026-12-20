"""P2.8 / Annex D.5: row-label continuity when a statement runs across two pages.

The template below is SYNTHETIC: an ordered list of line items supplied by the caller. The reader
never invents a statement template; without one, only the geometric tests apply.
"""

from __future__ import annotations

import pytest
from app.reading.stitch import stitch_tables
from app.reading.table_reader import read_tables
from app.reading.types import Table
from tests.unit.reading.layout import PITCH, header, row

TEMPLATE = (  # SYNTHETIC
    "Revenue from Operations",
    "Other Income",
    "Total Income",
    "Changes in Inventories",
    "Exceptional items",
    "Profit before tax",
    "Tax expense",
)
VALUES = ["1.00", "2.00", "3.00", "4.00"]


def page(top: float, labels: list[str], *, with_header: bool, index: int) -> list[Table]:
    words = list(header(top)) if with_header else []
    y = top + (4 * PITCH if with_header else 0)
    for label in labels:
        words += row(y, label, VALUES)
        y += PITCH
    return read_tables(words, page_index=index, page_width=612, page_height=792)


@pytest.mark.unit
def test_next_expected_line_items_join_across_the_page_break() -> None:
    first = page(560.0, list(TEMPLATE[:3]), with_header=True, index=10)
    second = page(40.0, list(TEMPLATE[3:6]), with_header=False, index=11)

    groups = stitch_tables(first + second, page_height=792, template=TEMPLATE)

    assert len(groups) == 1 and groups[0].pages == (10, 11)
    assert [r.label for r in groups[0].rows] == list(TEMPLATE[:6])
    assert {r.pdf_page_index for r in groups[0].rows} == {10, 11}


@pytest.mark.unit
def test_rows_that_repeat_earlier_line_items_do_not_join() -> None:
    first = page(560.0, list(TEMPLATE[:3]), with_header=True, index=10)
    second = page(
        40.0,
        ["Other Income", "Total Income", "Changes in Inventories"],
        with_header=False,
        index=11,
    )

    groups = stitch_tables(first + second, page_height=792, template=TEMPLATE)

    assert len(groups) == 2  # geometry matches, but the line items go backwards


@pytest.mark.unit
def test_a_gap_larger_than_three_template_rows_does_not_join() -> None:
    template = (*TEMPLATE, "x1", "x2", "x3", "x4", "x5")
    first = page(560.0, list(template[:3]), with_header=True, index=10)
    second = page(40.0, list(template[7:10]), with_header=False, index=11)

    assert len(stitch_tables(first + second, page_height=792, template=template)) == 2


@pytest.mark.unit
def test_labels_outside_the_template_fall_back_to_geometry() -> None:
    first = page(560.0, ["Some other line"], with_header=True, index=10)
    second = page(40.0, ["Another line", "Third line", "Fourth line"], with_header=False, index=11)

    assert len(stitch_tables(first + second, page_height=792, template=TEMPLATE)) == 1


@pytest.mark.unit
def test_without_a_template_behaviour_is_unchanged() -> None:
    first = page(560.0, list(TEMPLATE[:3]), with_header=True, index=10)
    second = page(
        40.0,
        ["Other Income", "Total Income", "Tax expense"],
        with_header=False,
        index=11,
    )

    assert len(stitch_tables(first + second, page_height=792)) == 1
