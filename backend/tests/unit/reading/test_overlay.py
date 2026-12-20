"""P2.10: page-image request rules and normalised box overlay data (pure functions)."""

from __future__ import annotations

from decimal import Decimal

import pytest
from app.reading.overlay import (
    MAX_DPI,
    MIN_DPI,
    NormBox,
    clamp_dpi,
    image_cache_key,
    normalise_box,
    overlay_for_rows,
)
from app.reading.types import Box, Row


def make_row(label: str, box: Box, page: int = 3) -> Row:
    return Row(
        label=label, values=(Decimal("1"),), raw=("1",), pdf_page_index=page,
        top=box.top, bottom=box.bottom, box=box, confidence=Decimal("1"),
    )  # fmt: skip


@pytest.mark.unit
def test_box_is_normalised_to_page_fractions_with_decimals() -> None:
    box = Box(x0=61.2, top=79.2, x1=306.0, bottom=158.4)

    norm = normalise_box(box, page_width=612.0, page_height=792.0)

    assert norm == NormBox(
        x0=Decimal("0.100000"),
        y0=Decimal("0.100000"),
        x1=Decimal("0.500000"),
        y1=Decimal("0.200000"),
    )
    assert isinstance(norm.x0, Decimal)


@pytest.mark.unit
def test_box_outside_the_page_is_clamped_to_zero_one() -> None:
    norm = normalise_box(Box(x0=-5.0, top=-1.0, x1=700.0, bottom=900.0), 612.0, 792.0)

    assert (norm.x0, norm.y0, norm.x1, norm.y1) == (
        Decimal(0),
        Decimal(0),
        Decimal(1),
        Decimal(1),
    )


@pytest.mark.unit
def test_page_size_must_be_positive() -> None:
    with pytest.raises(ValueError):
        normalise_box(Box(x0=0, top=0, x1=1, bottom=1), 0.0, 792.0)


@pytest.mark.unit
def test_overlay_lists_each_row_with_its_page_and_label() -> None:
    rows = [
        make_row("Revenue", Box(x0=60, top=100, x1=560, bottom=108)),
        make_row("Other", Box(x0=60, top=111, x1=560, bottom=119)),
    ]

    items = overlay_for_rows(rows, 612.0, 792.0)

    assert [(i.page_index, i.label) for i in items] == [(3, "Revenue"), (3, "Other")]
    assert items[0].box.y0 < items[1].box.y0


@pytest.mark.unit
def test_dpi_is_clamped_and_cache_key_is_stable() -> None:
    assert clamp_dpi(10) == MIN_DPI and clamp_dpi(9999) == MAX_DPI and clamp_dpi(150) == 150
    assert image_cache_key("ab" * 32, 3, 150) == image_cache_key("ab" * 32, 3, 150)
    assert image_cache_key("ab" * 32, 3, 150) != image_cache_key("ab" * 32, 4, 150)
    with pytest.raises(ValueError):
        image_cache_key("not-a-hash", 3, 150)
