"""Reader A on layouts found in the blind diagnosis (reports/bench/blind_diagnosis.md, F4 to F9).

All words are SYNTHETIC: short structures shaped like the printed layouts, no copied page.
"""

from __future__ import annotations

from datetime import date

import pytest
from app.reading.periods import parse_period
from app.reading.table_reader import read_tables
from app.reading.types import PeriodKind, Table, Word
from app.reading.words import merge_fragments
from tests.unit.reading.layout import CW, EDGES, PITCH, label_words, row, w

PERIOD_EDGES = EDGES[1:]  # three period columns at 420, 490, 560


def _read(words: list[Word]) -> list[Table]:
    return read_tables(words, page_index=3, page_width=612, page_height=792)


# F7: day-first and ordinal dates
@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "expected", "kind"),
    [
        ("31st March 2026", date(2026, 3, 31), PeriodKind.UNKNOWN),
        ("As at 31 March 2025", date(2025, 3, 31), PeriodKind.POINT),
        ("Year ended 31st March, 2024", date(2024, 3, 31), PeriodKind.FULL_YEAR),
        ("Period ended 30th September 2025", date(2025, 9, 30), PeriodKind.STUB),
    ],
)
def test_day_first_and_ordinal_dates_parse(text: str, expected: date, kind: PeriodKind) -> None:
    assert parse_period(text) == (expected, kind)


# F6: negatives split into "(" and "123.45)"
@pytest.mark.unit
def test_touching_open_bracket_joins_the_number() -> None:
    words = [w("(", 366.4, 100, x0=364.5), w("52,438.5)", 388.4, 100, x0=366.4)]

    assert [x.text for x in merge_fragments(words)] == ["(52,438.5)"]


@pytest.mark.unit
def test_left_aligned_open_bracket_joins_the_number_at_the_cell_edge() -> None:
    words = [*label_words("Trade receivables", 100), w("(", 447.4, 100, x0=445.0)]
    words.append(w("483.80)", 499.9, 100, x0=477.1))

    assert [x.text for x in merge_fragments(words)][-1] == "(483.80)"
    assert "(" not in [x.text for x in merge_fragments(words)]


# F4 and F5: note columns with dotted or lettered refs, enumerator columns, sub-total refs
def _notes_header(top: float) -> list[Word]:
    words = [w("Notes", 300.0, top)]
    for year, edge in zip(("2026", "2025", "2024"), PERIOD_EDGES, strict=True):
        words += label_words(f"31st March {year}", top, x0=edge - CW * 15)
    return words


def _noted_row(top: float, enum: str, label: str, note: str, values: list[str]) -> list[Word]:
    words = [w(enum, 16.0, top)] if enum else []
    words += label_words(label, top, x0=30.0)
    if note:
        words.append(w(note, 300.0, top))
    words += [w(v, e, top) for v, e in zip(values, PERIOD_EDGES, strict=True)]
    return words


@pytest.mark.unit
def test_note_column_with_dotted_and_lettered_refs_is_set_aside() -> None:
    lines = [
        ("1", "Property plant and equipment", "3.1", ["6,450", "6,301", "5,197"]),
        ("2", "Cost of materials consumed", "20(a)", ["5,820", "4,709", "3,845"]),
        ("3", "Other financial assets", "5.3A", ["16", "11", "10"]),
        ("4", "Deferred tax assets", "17.1", ["676", "542", "386"]),
        ("5", "Total income", "", ["19,118", "13,690", "10,982"]),
        ("6", "Total assets", "", ["30,001", "25,002", "20,003"]),
    ]
    words = _notes_header(100.0)
    for i, (enum, label, note, values) in enumerate(lines):
        words += _noted_row(100.0 + (i + 2) * PITCH, enum, label, note, values)

    (table,) = _read(words)

    assert len(table.columns) == 3
    assert not [f for f in table.flags if f.code == "ROW_ARITY_MISMATCH"]
    # The reader keeps a printed line number ("1 ..."); the extract layer strips enumerators.
    assert all(
        r.label.endswith(label) for r, (_, label, _, _) in zip(table.rows, lines, strict=True)
    )
    assert not any(n in r.label for r in table.rows for n in ("3.1", "20(a)", "5.3A", "17.1"))
    assert [r.note_ref for r in table.rows][:4] == ["3.1", "20(a)", "5.3A", "17.1"]
    assert [c.period_end for c in table.columns] == [
        date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31),
    ]  # fmt: skip


@pytest.mark.unit
def test_bracketed_subtotal_refs_after_labels_are_not_a_value_column() -> None:
    words = [x for x in _notes_header(100.0) if x.text != "Notes"]
    lines = [
        ("Share capital", "", ["100.00", "100.00", "100.00"]),
        ("Total Shareholder's Fund", "(1)", ["4,535.82", "3,914.40", "2,702.97"]),
        ("Long term borrowings", "", ["10.00", "20.00", "30.00"]),
        ("Total Non Current Liabilities", "(2)", ["50.00", "60.00", "70.00"]),
        ("Trade payables", "", ["1.00", "2.00", "3.00"]),
        ("Total Current Liabilities", "(3)", ["5.00", "6.00", "7.00"]),
    ]
    for i, (label, ref, values) in enumerate(lines):
        top = 100.0 + (i + 2) * PITCH
        words += label_words(label, top, x0=60.0)
        if ref:
            words.append(w(ref, 200.0, top))
        words += [w(v, e, top) for v, e in zip(values, PERIOD_EDGES, strict=True)]

    (table,) = _read(words)

    assert len(table.columns) == 3
    assert len(table.rows) == 6
    assert table.rows[1].values[0] is not None and table.rows[1].values[0] > 0


# F8: wrapped header words of neighbouring columns must not give a wrong or duplicate period
def _wrapped_header(top: float) -> list[Word]:
    e1, e2, e3 = PERIOD_EDGES
    return [
        *label_words("As at", top, x0=e1 - CW * 6),
        *label_words("March 31,", top + PITCH, x0=e1 - CW * 10),
        *label_words("March 31,", top + PITCH, x0=e2 - CW * 10),
        *label_words("March 31, 2024", top + PITCH, x0=e3 - CW * 15),
        w("2026", e1, top + 2 * PITCH),
        w("2025", e2, top + 2 * PITCH),
    ]


@pytest.mark.unit
def test_wrapped_header_words_are_assigned_one_column_each() -> None:
    words = _wrapped_header(100.0)
    for i, label in enumerate(["Inventories", "Trade receivables", "Total assets"]):
        words += row(100.0 + (i + 4) * PITCH, label, ["1.00", "2.00", "3.00"], PERIOD_EDGES)

    (table,) = _read(words)

    assert [c.period_end for c in table.columns] == [
        date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31),
    ]  # fmt: skip


@pytest.mark.unit
def test_a_period_printed_twice_is_dropped_and_flagged_not_kept() -> None:
    e1, e2, e3 = PERIOD_EDGES
    words = [
        *label_words("March 31, 2025", 100.0, x0=e1 - CW * 15),
        *label_words("March 31, 2025", 100.0, x0=e2 - CW * 15),
        *label_words("March 31, 2024", 100.0, x0=e3 - CW * 15),
    ]
    for i, label in enumerate(["Inventories", "Trade receivables", "Total assets"]):
        words += row(100.0 + (i + 2) * PITCH, label, ["1.00", "2.00", "3.00"], PERIOD_EDGES)

    (table,) = _read(words)

    assert [c.period_end for c in table.columns] == [None, None, date(2024, 3, 31)]
    assert "PERIOD_DUPLICATE" in {f.code for f in table.flags}


# F9: the unit line sits above a tall header block
@pytest.mark.unit
def test_unit_line_above_a_tall_header_is_found() -> None:
    words = label_words("(All amounts in INR Lakhs, unless otherwise stated)", 60.0)
    e1, e2, e3 = PERIOD_EDGES
    top = 60.0 + PITCH
    for i, text in enumerate(["Period", "ended", "September", "30,", "2025"] * 2):
        words.append(w(text, e1, top + i * PITCH))
    words += [w("2025", e2, top + 9 * PITCH), w("2024", e3, top + 9 * PITCH)]
    y = top + 11 * PITCH
    for i, label in enumerate(["Inventories", "Trade receivables", "Total assets"]):
        words += row(y + i * PITCH, label, ["1.00", "2.00", "3.00"], PERIOD_EDGES)

    (table,) = _read(words)

    assert table.unit.scale is not None and int(table.unit.scale) == 100_000


@pytest.mark.unit
def test_long_labels_reaching_the_note_column_do_not_hide_it() -> None:
    words = _notes_header(100.0)
    lines = [
        ("Revenue from operations", "18", ["18,487", "13,448", "10,859"]),
        ("Other income", "19.1", ["631", "242", "123"]),
        ("Changes in inventories of finished goods and work in progress and stock", "20(b)",
         ["(356)", "(743)", "(415)"]),
        ("Employee benefits expense", "21", ["1,750", "1,435", "1,207"]),
        ("Total income", "", ["19,118", "13,690", "10,982"]),
    ]  # fmt: skip
    for i, (label, note, values) in enumerate(lines):
        words += _noted_row(100.0 + (i + 2) * PITCH, "", label, note, values)
    # a footer-like strong line whose non-digit word ("&") falls inside the Notes x range
    words += [
        *label_words("Notes 1", 100.0 + 9 * PITCH),
        w("&", 294.0, 100.0 + 9 * PITCH),
    ]
    words += [w("2", 300.0, 100.0 + 9 * PITCH), w("3", 420.0, 100.0 + 9 * PITCH)]

    tables = _read(words)
    table = tables[0]

    assert len(table.columns) == 3
    assert len(table.rows) == 5
    assert table.rows[0].note_ref == "18"


@pytest.mark.unit
@pytest.mark.parametrize("section", ["(1) Shareholder's fund", "1 Financial Assets"])
def test_header_is_found_above_an_enumerated_section_line(section: str) -> None:
    words: list[Word] = []
    for year, edge in zip(("2026", "2025", "2024"), PERIOD_EDGES, strict=True):
        words += label_words(f"March 31, {year}", 100.0, x0=edge - CW * 15)
    words += label_words(section, 100.0 + PITCH)
    for i, label in enumerate(["Share capital", "Reserves and surplus", "Total equity"]):
        words += row(100.0 + (i + 2) * PITCH, label, ["1.00", "2.00", "3.00"], PERIOD_EDGES)

    (table,) = _read(words)

    assert [c.period_end for c in table.columns] == [
        date(2026, 3, 31), date(2025, 3, 31), date(2024, 3, 31),
    ]  # fmt: skip


# Headers centred over narrow columns overlap the neighbour's zone (positions as printed in a
# restated statement with a quarter column). The quarter must stay a quarter.
_CENTRED_HEADER = (
    ("For the three", 295.9, 157.1), ("For the year", 358.7, 157.1),
    ("For the year", 422.9, 157.1), ("For the year", 488.8, 157.1),
    ("months ended", 292.9, 167.3), ("ended", 368.6, 167.3),
    ("ended", 432.8, 167.3), ("ended", 498.7, 167.3),
    ("June 30,2026", 294.0, 177.5), ("March 31,2026", 357.0, 177.5),
    ("March 31,2025", 421.0, 177.5), ("March 31,2024", 487.0, 177.5),
)  # fmt: skip
_CENTRED_EDGES = (342.8, 409.1, 471.1, 536.3)


@pytest.mark.unit
def test_centred_headers_keep_the_quarter_column_a_quarter() -> None:
    words: list[Word] = []
    for text, x0, top in _CENTRED_HEADER:
        words += label_words(text, top, x0=x0)
    for i, label in enumerate(["Revenue from operations", "Other income", "Total income"]):
        words += row(200.0 + i * PITCH, label, ["1.00", "2.00", "3.00", "4.00"], _CENTRED_EDGES)

    (table,) = _read(words)

    assert [(c.period_end, c.kind) for c in table.columns] == [
        (date(2026, 6, 30), PeriodKind.STUB),
        (date(2026, 3, 31), PeriodKind.FULL_YEAR),
        (date(2025, 3, 31), PeriodKind.FULL_YEAR),
        (date(2024, 3, 31), PeriodKind.FULL_YEAR),
    ]
