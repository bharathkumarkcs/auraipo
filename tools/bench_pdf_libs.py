"""Benchmark PDF libraries on the Tonbo RHP (554 pages) and write docs/benchmarks/pdf_libs_result.json.

Usage (in a throwaway virtual environment, never your main Python):
    python -m venv .bench && .bench/Scripts/pip install pymupdf pypdfium2 pdfplumber pdfminer.six pypdf
    .bench/Scripts/python tools/bench_pdf_libs.py

PyMuPDF is installed ONLY to give a speed and accuracy baseline. It is not a dependency of the product
(AGPL or commercial licence; see Annex N.2 of the specification).
Measures: time to read all text, word boxes, page render, a number-recall proxy, and table extraction on
the restated profit-and-loss pages. Results depend on the machine; run it on the target machine in Phase 0.
"""
import json
import os
import re
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PDF = os.path.join(ROOT, "samples", "tonbo_imaging", "Tonbo_RHP_2026-10_BSE.pdf")
OUT = os.path.join(ROOT, "docs", "benchmarks", "pdf_libs_result.json")
NUM = re.compile(r"\d[\d,]*\.?\d*")


def nums(text):
    return {x for x in NUM.findall(text) if len(x) >= 4}


def main():
    if not os.path.isfile(PDF):
        sys.exit("Tonbo RHP not found: run tools/fetch_samples.py first")
    res = {"pdf": "samples/tonbo_imaging/Tonbo_RHP_2026-10_BSE.pdf", "python": sys.version.split()[0]}
    import pymupdf  # baseline only
    d = pymupdf.open(PDF)
    n = len(d)
    t0 = time.time()
    txt = [p.get_text() for p in d]
    pm_text = time.time() - t0
    t0 = time.time()
    words = sum(len(p.get_text("words")) for p in d)
    pm_words = time.time() - t0
    step = list(range(0, n, 28))
    t0 = time.time()
    for i in step:
        d[i].get_pixmap(dpi=150)
    pm_render = (time.time() - t0) / len(step)
    base = nums(" ".join(txt))
    res["pymupdf_baseline"] = {"pages": n, "text_s": round(pm_text, 2), "words_s": round(pm_words, 2),
                               "words": words, "render_s_per_page": round(pm_render, 3), "numeric_tokens": len(base)}

    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(PDF)
    t0 = time.time()
    tp = [pdf[i].get_textpage().get_text_range() for i in range(len(pdf))]
    t_text = time.time() - t0
    t0 = time.time()
    for i in step:
        pdf[i].render(scale=150 / 72).to_pil()
    t_render = (time.time() - t0) / len(step)
    res["pypdfium2"] = {"text_s": round(t_text, 2), "render_s_per_page": round(t_render, 3),
                        "number_recall_vs_baseline": round(len(nums(" ".join(tp)) & base) / len(base), 4)}

    import pypdf
    t0 = time.time()
    tq = [p.extract_text() for p in pypdf.PdfReader(PDF).pages]
    res["pypdf"] = {"text_s": round(time.time() - t0, 2),
                    "number_recall_vs_baseline": round(len(nums(" ".join(tq)) & base) / len(base), 4)}

    import pdfplumber
    from pdfminer.high_level import extract_text
    sample = list(range(100, 120))
    t0 = time.time()
    for i in sample:
        extract_text(PDF, page_numbers=[i])
    pdfminer_pp = (time.time() - t0) / len(sample)
    pl = pdfplumber.open(PDF)
    t0 = time.time()
    wc_pl = sum(len(pl.pages[i].extract_words()) for i in sample)
    plumber_pp = (time.time() - t0) / len(sample)
    wc_pm = sum(len(d[i].get_text("words")) for i in sample)
    res["pdfminer_six"] = {"s_per_page": round(pdfminer_pp, 3), "extrapolated_minutes_554": round(pdfminer_pp * n / 60, 1)}
    res["pdfplumber"] = {"words_s_per_page": round(plumber_pp, 3), "extrapolated_minutes_554": round(plumber_pp * n / 60, 1),
                         "words_20_pages": wc_pl, "pymupdf_words_20_pages": wc_pm}

    hits = [i for i in range(n) if re.search(r"statement of profit and loss", txt[i], re.I)
            and re.search(r"revenue from operations", txt[i], re.I) and re.search(r"total income", txt[i], re.I)]
    tables = []
    for p in hits[:2]:
        t0 = time.time()
        tb = d[p].find_tables()
        pm_s = time.time() - t0
        pm_rows = len(tb.tables[0].extract()) if tb.tables else 0
        pg = pl.pages[p]
        lines = pg.extract_tables()
        text = pg.extract_tables({"vertical_strategy": "text", "horizontal_strategy": "text"})
        tables.append({"page_index": p, "pymupdf_find_tables_s": round(pm_s, 2), "pymupdf_rows": pm_rows,
                       "pdfplumber_lines_tables": len(lines), "pdfplumber_lines_rows": len(lines[0]) if lines else 0,
                       "pdfplumber_text_rows": len(text[0]) if text else 0})
    res["table_test_pages"] = tables
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w", encoding="utf-8") as f:
        json.dump(res, f, indent=1)
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
