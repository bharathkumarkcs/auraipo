"""T-TBL: Reader A (Annex D.4) on synthetic layouts, plus stitching (D.5) and fragment rejoin."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from typing import Any

import pytest
from app.reading.table_reader import read_tables
from app.reading.types import PeriodKind, Table, Word
from app.reading.words import group_lines, merge_fragments
from tests.unit.reading.layout import EDGES, LH, PITCH, label_words, row, statement, w


def only_table(words: list[Word], **kw: Any) -> Table:
    tables = read_tables(words, page_index=7, page_width=612, page_height=792, **kw)
    assert len(tables) == 1, [t.rows for t in tables]
    return tables[0]


@pytest.mark.unit
def test_t_tbl_01_rows_have_decimal_values_per_column() -> None:
    table = only_table(statement())

    revenue = table.row("Revenue from Operations")
    assert revenue is not None
    assert revenue.values == (
        Decimal("360.08"),
        Decimal("3626.48"),
        Decimal("4690.80"),
        Decimal("4281.89"),
    )
    assert all(isinstance(v, Decimal) for v in revenue.values if v is not None)


@pytest.mark.unit
def test_t_tbl_02_bracket_negatives_and_dash_as_null() -> None:
    table = only_table(statement())

    assert table.row("Changes in Inventories").values[0] == Decimal("-610.32")  # type: ignore[union-attr]
    exceptional = table.row("Exceptional items")
    assert exceptional is not None and exceptional.values == (
        None,
        None,
        Decimal("7.76"),
        Decimal("4.05"),
    )


@pytest.mark.unit
def test_t_tbl_03_columns_are_mapped_to_periods() -> None:
    table = only_table(statement())

    kinds = [(c.period_end, c.kind) for c in table.columns]
    assert kinds == [
        (date(2026, 6, 30), PeriodKind.STUB),
        (date(2026, 3, 31), PeriodKind.FULL_YEAR),
        (date(2025, 3, 31), PeriodKind.FULL_YEAR),
        (date(2024, 3, 31), PeriodKind.FULL_YEAR),
    ]


@pytest.mark.unit
def test_t_tbl_04_every_row_keeps_page_and_box() -> None:
    table = only_table(statement())

    assert all(r.pdf_page_index == 7 and r.box.x1 > r.box.x0 for r in table.rows)
    assert table.pages == (7,)


@pytest.mark.unit
def test_t_tbl_05_unit_and_scope_come_from_the_text_above_never_defaulted() -> None:
    caption = label_words("RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS", 60.0)
    caption += label_words("(in ₹ million, unless otherwise stated)", 71.0)

    with_caption = only_table(caption + statement(top=90.0))
    without = only_table(statement())

    assert with_caption.unit.scale == Decimal(1_000_000) and with_caption.unit.source == "caption"
    assert with_caption.scope == "restated_consolidated"
    assert without.unit.scale is None and without.unit.flag == "UNIT_UNKNOWN"


@pytest.mark.unit
def test_t_tbl_06_split_digits_are_rejoined_by_adjacency() -> None:
    words = statement()
    y = next(x.top for x in words if x.text == "3,626.48")
    words = [x for x in words if x.text != "3,626.48"]
    edge = EDGES[1]
    words += [
        Word(text="3,", x0=edge - 28.0, x1=edge - 23.9, top=y, bottom=y + LH),
        Word(text="626.48", x0=edge - 23.8, x1=edge, top=y, bottom=y + LH),
    ]

    table = only_table(words)

    assert table.row("Revenue from Operations").values[1] == Decimal("3626.48")  # type: ignore[union-attr]


@pytest.mark.unit
def test_t_tbl_07_split_label_letters_are_rejoined() -> None:
    words = [
        Word(text="T", x0=60.0, x1=66.0, top=300.0, bottom=308.0),
        Word(text="otal", x0=65.2, x1=80.0, top=300.0, bottom=308.0),
    ]

    merged = merge_fragments(words)

    assert [m.text for m in merged] == ["Total"]


@pytest.mark.unit
def test_t_tbl_08_normal_words_are_not_merged() -> None:
    words = [
        Word(text="a", x0=60.0, x1=64.0, top=300.0, bottom=308.0),
        Word(text="loss", x0=66.5, x1=82.0, top=300.0, bottom=308.0),
    ]

    assert [m.text for m in merge_fragments(words)] == ["a", "loss"]


@pytest.mark.unit
def test_t_tbl_09_wrapped_label_is_joined_with_its_values() -> None:
    words = statement()
    y = 100.0 + 4 * PITCH + 5 * PITCH
    words += label_words("Profit / (Loss) before exceptional and", y)
    words += row(
        y + PITCH,
        "extraordinary items and tax",
        ["(237.48)", "699.59", "1,000.41", "949.55"],
    )

    table = only_table(words)

    wrapped = table.row("Profit / (Loss) before exceptional and extraordinary items and tax")
    assert wrapped is not None and wrapped.values[0] == Decimal("-237.48")


@pytest.mark.unit
def test_t_tbl_10_values_split_over_two_lines_are_merged_by_column() -> None:
    words = statement()
    y = 100.0 + 4 * PITCH + 5 * PITCH
    words += row(y, "Tax relating to remeasurement of defined", ["(0.16)"], edges=(EDGES[0],))
    words += row(y + PITCH, "", ["0.65", "0.10", "(0.36)"], edges=EDGES[1:])
    words += label_words("benefit plans", y + 2 * PITCH)

    table = only_table(words)

    merged = table.row("Tax relating to remeasurement of defined benefit plans")
    assert merged is not None
    assert merged.values == (
        Decimal("-0.16"),
        Decimal("0.65"),
        Decimal("0.10"),
        Decimal("-0.36"),
    )


@pytest.mark.unit
def test_t_tbl_11_row_with_wrong_number_of_values_is_flagged_not_kept() -> None:
    words = statement()
    y = 100.0 + 4 * PITCH + 5 * PITCH
    words += row(y, "Odd row", ["1.00", "2.00"], edges=EDGES[1:3])

    table = only_table(words)

    assert table.row("Odd row") is None
    assert any(f.code == "ROW_ARITY_MISMATCH" and "Odd row" in f.detail for f in table.flags)


@pytest.mark.unit
def test_t_tbl_12_heading_lines_without_values_are_not_rows() -> None:
    words = statement()
    y = 100.0 + 4 * PITCH + 5 * PITCH
    words += label_words("Expenses", y)

    table = only_table(words)

    assert table.row("Expenses") is None and not any(
        f.code == "ROW_ARITY_MISMATCH" for f in table.flags
    )


@pytest.mark.unit
def test_t_tbl_13_notes_column_is_separated_from_period_columns() -> None:
    words: list[Word] = []
    words += label_words("Notes", 100.0, x0=250.0) + label_words("No.", 111.0, x0=250.0)
    words += [
        w("March 31, 2026", EDGES[1], 111.0),
        w("March 31, 2025", EDGES[2], 111.0),
    ]
    y = 130.0
    for i, (label, note, vals) in enumerate(
        [
            ("Revenue", "28", ["10.00", "20.00"]),
            ("Other income", "29", ["1.00", "2.00"]),
            ("Finance costs", "33", ["3.00", "4.00"]),
        ]
    ):
        words += label_words(label, y + i * PITCH)
        words.append(w(note, 290.0, y + i * PITCH))
        words += [w(v, e, y + i * PITCH) for v, e in zip(vals, EDGES[1:3], strict=True)]

    table = only_table(words)

    assert len(table.columns) == 2
    revenue = table.row("Revenue")
    assert (
        revenue is not None
        and revenue.values == (Decimal("10.00"), Decimal("20.00"))
        and revenue.note_ref == "28"
    )


@pytest.mark.unit
def test_t_tbl_14_prose_page_yields_no_table() -> None:
    words = []
    for i in range(12):
        words += label_words(
            f"This is ordinary prose line number {i} with no columns", 100.0 + i * PITCH
        )

    assert read_tables(words, page_index=1, page_width=612, page_height=792) == []


@pytest.mark.unit
def test_t_tbl_15_line_grouping_uses_vertical_overlap() -> None:
    words = [
        Word(text="a", x0=10, x1=14, top=100.0, bottom=108.0),
        Word(text="b", x0=20, x1=24, top=101.5, bottom=109.5),
        Word(text="c", x0=10, x1=14, top=112.0, bottom=120.0),
    ]

    lines = group_lines(words)

    assert [[x.text for x in ln] for ln in lines] == [["a", "b"], ["c"]]


@pytest.mark.unit
def test_t_tbl_16_two_tables_on_one_page_are_separated_by_their_headers() -> None:
    first = statement(top=100.0)
    second = statement(top=400.0)

    tables = read_tables(first + second, page_index=3, page_width=612, page_height=792)

    assert len(tables) == 2 and tables[0].rows[0].top < tables[1].rows[0].top


@pytest.mark.unit
def test_t_tbl_17_structural_confidence_is_between_zero_and_one() -> None:
    table = only_table(statement())

    assert all(Decimal(0) <= r.confidence <= Decimal(1) for r in table.rows)
    assert all(isinstance(r.confidence, Decimal) for r in table.rows)


@pytest.mark.unit
def test_row_of_dashes_with_one_number_is_kept_when_it_opens_the_table() -> None:
    from tests.unit.reading.layout import PITCH, header, row

    words = list(header(100.0))
    y = 100.0 + 4 * PITCH
    words += row(y, "Long Term Borrowings", ["-", "-", "-", "152.72"])
    words += row(y + PITCH, "Long Term Lease Liabilities", ["63.54", "68.54", "87.83", "83.75"])
    for n, name in enumerate(("Provisions", "Other items", "Total items")):
        words += row(y + (2 + n) * PITCH, name, ["1.00", "2.00", "3.00", "4.00"])

    tables = read_tables(words, page_index=1, page_width=612, page_height=792)

    first = tables[0].rows[0]
    assert first.label == "Long Term Borrowings"
    assert first.values == (None, None, None, Decimal("152.72"))
    assert first.raw[:3] == ("-", "-", "-")


@pytest.mark.unit
def test_label_printed_just_below_its_numbers_stays_on_that_row() -> None:
    # SYNTHETIC layout: each amount line sits about half a line above its own label, so the
    # label overlaps the amounts vertically; it must not slide onto the next row of amounts.
    words = statement()
    y = 100.0 + 4 * PITCH + 5 * PITCH
    words += label_words("Earnings per equity share", y)
    words += row(y + 12.0, "", ["5.67", "7.06", "3.57", "0.96"])
    words += label_words("- Basic", y + 16.0, x0=150.0)
    words += row(y + 32.0, "", ["5.67", "2.83", "1.43", "0.38"])
    words += label_words("- - Diluted", y + 36.0, x0=120.0)
    table = only_table(words)

    labels = {r.label: r.values[1] for r in table.rows}
    basic = [v for k, v in labels.items() if k.endswith("Basic")]
    diluted = [v for k, v in labels.items() if k.endswith("Diluted")]
    assert basic == [Decimal("7.06")], labels
    assert diluted == [Decimal("2.83")], labels
