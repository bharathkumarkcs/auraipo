"""Benchmark permissive PDF reading stack (pypdfium2 + pdfplumber) on Tonbo RHP."""
from __future__ import annotations

import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
OUT = ROOT / "reports" / "bench" / "pdf_bench.json"


def main() -> int:
    if not PDF.is_file():
        print(f"Tonbo RHP not found: {PDF}", file=sys.stderr)
        return 1

    import pdfplumber
    import pypdfium2 as pdfium

    doc = pdfium.PdfDocument(str(PDF))
    num_pages = len(doc)

    t0 = time.perf_counter()
    texts = [doc[i].get_textpage().get_text_range() for i in range(num_pages)]
    text_s = time.perf_counter() - t0

    sample_pages = list(range(0, num_pages, 28))
    t0 = time.perf_counter()
    for i in sample_pages:
        doc[i].render(scale=150 / 72).to_pil()
    render_s_per_page = (time.perf_counter() - t0) / len(sample_pages)

    word_sample = list(range(100, min(120, num_pages)))
    with pdfplumber.open(str(PDF)) as pl:
        t0 = time.perf_counter()
        word_count = sum(len(pl.pages[i].extract_words()) for i in word_sample)
        words_s_per_page = (time.perf_counter() - t0) / len(word_sample)

    res = {
        "pdf": "samples/tonbo_imaging/Tonbo_RHP_2026-10_BSE.pdf",
        "pages": num_pages,
        "pypdfium2_text_s": round(text_s, 3),
        "pypdfium2_render_s_per_page": round(render_s_per_page, 4),
        "pdfplumber_words_s_per_page": round(words_s_per_page, 4),
        "pdfplumber_words_20_pages": word_count,
        "non_empty_text_pages": sum(1 for t in texts if t.strip()),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(res, indent=2), encoding="utf-8")
    print(json.dumps(res, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
