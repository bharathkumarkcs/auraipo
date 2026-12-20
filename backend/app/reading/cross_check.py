"""Reader B cross-check (Annex D.9): Reader A rows against a second reader on chosen pages.

Optional and not mounted on any route. Reader B (Docling) is slow, so it only ever runs on an
explicit, short page list (at most MAX_PAGES pages), never on a whole document. The result is a
list of structured disagreements; agreeing cells are not listed. Values stay as printed text: this
module decides nothing, it only reports where the two readers differ.
"""

from __future__ import annotations

import tempfile
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import StrEnum
from pathlib import Path

from app.reading.numbers import parse_number
from app.reading.reader_compare import Agreement, RowB, compare_rows
from app.reading.types import Row

MAX_PAGES = 10  # a cross-check, not a second full read

ReaderB = Callable[[Sequence[int]], Mapping[int, Sequence[RowB]]]
KeyOf = Callable[[int, str], str | None]  # (page, printed label) -> field key


class CrossCheckKind(StrEnum):
    VALUE_DIFFERS = "VALUE_DIFFERS"
    SINGLE_READER = "SINGLE_READER"  # the row matched but only one reader has this cell
    ONLY_A = "ONLY_A"  # Reader B has no row with this label on the page
    ONLY_B = "ONLY_B"


@dataclass(frozen=True)
class Disagreement:
    kind: CrossCheckKind
    field_key: str | None  # None when the label has no mapping
    page: int  # 0-based PDF page index
    label: str
    column: int | None  # 0-based value column; None for a whole-row item
    value_a: str | None
    value_b: str | None


def _pages(pages: Sequence[int]) -> tuple[int, ...]:
    chosen = tuple(sorted(set(pages)))
    if not chosen:
        raise ValueError("cross_check needs at least one page")
    if len(chosen) > MAX_PAGES:
        raise ValueError(f"cross_check runs on at most {MAX_PAGES} pages, got {len(chosen)}")
    return chosen


def _has_number(cells: Sequence[str]) -> bool:
    """A heading row ("Expenses", "Other Comprehensive Income") has no number in any cell."""
    return any(parse_number(cell) is not None for cell in cells)


def _page_items(
    page: int, rows_a: Sequence[Row], rows_b: Sequence[RowB], key_of: KeyOf
) -> list[Disagreement]:
    comparison = compare_rows(rows_a, rows_b)
    items: list[Disagreement] = []
    for cell in comparison.cells:
        key = key_of(page, cell.label)
        for column, verdict in enumerate(cell.agreement):
            if verdict is Agreement.AGREED:
                continue
            kind = (
                CrossCheckKind.VALUE_DIFFERS
                if verdict is Agreement.DISAGREE
                else CrossCheckKind.SINGLE_READER
            )
            value_a = cell.a[column] if column < len(cell.a) else None
            value_b = cell.b[column] if column < len(cell.b) else None
            items.append(Disagreement(kind, key, page, cell.label, column, value_a, value_b))
    raw_a = {row.label: row.raw for row in rows_a}
    for label in (x for x in comparison.only_a if _has_number(raw_a[x])):
        first = raw_a[label][0] if raw_a[label] else None
        items.append(
            Disagreement(
                CrossCheckKind.ONLY_A,
                key_of(page, label),
                page,
                label,
                None,
                first,
                None,
            )
        )
    cells_b = {row.label: row.cells for row in rows_b}
    for label in (x for x in comparison.only_b if _has_number(cells_b[x])):
        first = cells_b[label][0] if cells_b[label] else None
        items.append(
            Disagreement(
                CrossCheckKind.ONLY_B,
                key_of(page, label),
                page,
                label,
                None,
                None,
                first,
            )
        )
    return items


def cross_check(
    pages: Sequence[int],
    rows_a: Mapping[int, Sequence[Row]],
    reader_b: ReaderB,
    key_of: KeyOf | None = None,
) -> list[Disagreement]:
    """Disagreements between Reader A rows and Reader B rows on the given pages only."""
    chosen = _pages(pages)
    mapper: KeyOf = key_of or (lambda _page, _label: None)
    rows_b = reader_b(chosen)
    items: list[Disagreement] = []
    for page in chosen:
        items += _page_items(page, rows_a.get(page, ()), rows_b.get(page, ()), mapper)
    return items


def docling_reader(pdf_path: str | Path, work_dir: str | Path) -> ReaderB:  # pragma: no cover
    """A ReaderB that copies only the requested pages into a small PDF and runs Docling on it.

    Exercised by eval/reading/reader_b_cross_check.py (real run), not by unit tests: Docling
    loads models and takes tens of seconds.
    """

    def read(pages: Sequence[int]) -> dict[int, list[RowB]]:
        import pypdfium2 as pdfium
        from docling.document_converter import DocumentConverter

        chosen = _pages(pages)
        with tempfile.TemporaryDirectory(dir=str(work_dir)) as tmp:
            subset_path = Path(tmp) / "cross_check_pages.pdf"
            source = pdfium.PdfDocument(str(pdf_path))
            subset = pdfium.PdfDocument.new()
            subset.import_pages(source, list(chosen))
            subset.save(str(subset_path))
            result = DocumentConverter().convert(str(subset_path))
        by_page: dict[int, list[RowB]] = {}
        for table in result.document.tables:
            page = chosen[table.prov[0].page_no - 1]  # subset page back to the source page
            frame = table.export_to_dataframe(result.document)
            for _, series in frame.iterrows():
                cells = [str(x).strip() for x in series.tolist()]
                if cells:
                    by_page.setdefault(page, []).append(RowB(cells[0], tuple(cells[1:])))
        return by_page

    return read
