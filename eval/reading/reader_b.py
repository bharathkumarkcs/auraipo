"""P2.9: Docling as Reader B on Tonbo RHP pages 93 and 333 only; compare with Reader A.

Writes the comparison into reports/bench/reader.json under "reader_b". Docling weights are
fetched from the Hugging Face hub into D:/aura-ipo-w/hf (set HF_HOME before running).
Run: python eval/reading/reader_b.py
"""

from __future__ import annotations

import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
os.environ.setdefault("HF_HOME", str(ROOT.parent / "dev-cache" / "hf"))
sys.path.insert(0, str(ROOT / "backend"))

import pypdfium2 as pdfium  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.reader_compare import RowB, compare_rows  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402

PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
OUT = ROOT / "reports" / "bench" / "reader.json"
PAGES = (93, 333)


def two_page_pdf(target: Path) -> None:
    source = pdfium.PdfDocument(str(PDF))
    subset = pdfium.PdfDocument.new()
    subset.import_pages(source, list(PAGES))
    subset.save(str(target))


def docling_rows(pdf_path: Path) -> dict[int, list[RowB]]:
    from docling.document_converter import DocumentConverter

    result = DocumentConverter().convert(str(pdf_path))
    by_page: dict[int, list[RowB]] = {}
    for table in result.document.tables:
        page = table.prov[0].page_no - 1  # 0 or 1 inside the subset file
        frame = table.export_to_dataframe(result.document)
        for _, series in frame.iterrows():
            cells = [str(x).strip() for x in series.tolist()]
            by_page.setdefault(page, []).append(RowB(cells[0], tuple(cells[1:])))
    return by_page


def value_matches(
    rows_a: list,
    b_rows: list[RowB],
    only_a: list[str],  # type: ignore[type-arg]
) -> list[dict[str, object]]:
    """For A rows whose label B did not match (wrapped labels): the B row with the same numbers."""
    found: list[dict[str, object]] = []
    for row in (r for r in rows_a if r.label in only_a):
        for b in b_rows:
            probe = compare_rows([row], [RowB(row.label, b.cells)])
            verdicts = [v.value for c in probe.cells for v in c.agreement]
            if verdicts and all(v == "AGREED" for v in verdicts) and any(row.values):
                found.append({"a_label": row.label, "a_raw": list(row.raw), "b_label": b.label,
                              "b_cells": list(b.cells), "numbers_agree": True})  # fmt: skip
                break
        else:
            found.append({"a_label": row.label, "a_raw": list(row.raw), "numbers_agree": False})
    return found


def main() -> None:
    reader_a = PlumberWords(str(PDF))
    tmp_root = Path(os.environ.get("TEMP") or tempfile.gettempdir())
    tmp_root.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=tmp_root) as tmp:
        subset = Path(tmp) / "pages_93_333.pdf"
        two_page_pdf(subset)
        started = time.perf_counter()
        b_rows = docling_rows(subset)
        seconds = time.perf_counter() - started
    report: dict[str, object] = {"seconds_incl_model_load": round(seconds, 1), "pages": {}}
    for offset, page in enumerate(PAGES):
        width, height = reader_a.page_size(page)
        tables = read_tables(
            reader_a.words(page), page_index=page, page_width=width, page_height=height
        )
        rows_a = [r for t in tables for r in t.rows]
        comparison = compare_rows(rows_a, b_rows.get(offset, []))
        b_page = b_rows.get(offset, [])
        report["pages"][str(page)] = {  # type: ignore[index]
            "unmatched_a_rows_found_by_values": value_matches(rows_a, b_page, comparison.only_a),
            "reader_a_rows": len(rows_a),
            "reader_b_rows": len(b_rows.get(offset, [])),
            "cells_agreed": comparison.agreed,
            "cells_disagree": comparison.disagree,
            "only_in_reader_a": comparison.only_a,
            "only_in_reader_b": comparison.only_b,
            "disagreements": [
                {
                    "label": c.label,
                    "a": list(c.a),
                    "b": list(c.b),
                    "verdicts": [v.value for v in c.agreement],
                }
                for c in comparison.cells
                if any(v.value != "AGREED" for v in c.agreement)
            ],
        }
    data = json.loads(OUT.read_text(encoding="utf-8")) if OUT.is_file() else {}
    data["reader_b"] = report
    OUT.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    print(json.dumps({k: v for k, v in report.items() if k != "pages"}))
    for page, info in report["pages"].items():  # type: ignore[attr-defined]
        print(page, {k: v for k, v in info.items() if not isinstance(v, list)})


if __name__ == "__main__":
    main()
