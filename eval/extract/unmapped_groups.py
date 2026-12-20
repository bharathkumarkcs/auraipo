"""Group the unmapped financial rows of a DRHP by structure (counts; labels only for the dev set).

Run: python eval/extract/unmapped_groups.py <pdf> <out.json> [--labels]
`--labels` writes the printed label text and is for the DEV set (HDB) only. Without it only
structure-class counts are written, which is all a hold-out or an unseen document may show.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.extract.financials import detect_statement, extract_financials  # noqa: E402
from app.extract.statements import (
    Statement,
    normalise_label,
    strip_enumerators,
)  # noqa: E402
from app.extract.statements import statement_pages as choose_pages  # noqa: E402
from app.reading.pdf import PdfFile  # noqa: E402
from app.reading.plumber_words import PlumberWords  # noqa: E402
from app.reading.table_reader import read_tables  # noqa: E402

LONG_LABEL = 90  # characters: longer than any printed line item is a merge of two lines
TOTAL = re.compile(r"^(total|sub total|subtotal)\b")
ADJUST = re.compile(
    r"^(add|less|net|adjustments?|changes? in|increase|decrease|movement)\b"
)
ASSET_LIKE = re.compile(
    r"\b(assets?|receivables?|investments?|loans?|deposits?|advances?)\b"
)
LIAB_LIKE = re.compile(
    r"\b(liabilit(y|ies)|payables?|borrowings?|provisions?|dues|reserves?)\b"
)


def structure_class(label: str) -> str:
    """One structural class per unmapped label: what kind of line it is, never which company."""
    text = strip_enumerators(normalise_label(label))
    if not text:
        return "LABELLESS_ROW"
    if len(label) > LONG_LABEL:
        return "MERGED_LINES"
    if TOTAL.match(text):
        return "TOTAL_OR_SUBTOTAL"
    if ADJUST.match(text):
        return "ADJUSTMENT_OR_MOVEMENT"
    if ASSET_LIKE.search(text):
        return "ASSET_LINE"
    if LIAB_LIKE.search(text):
        return "LIABILITY_LINE"
    return "OTHER_LINE"


def run(pdf_path: Path, with_labels: bool) -> dict[str, object]:
    with PdfFile(pdf_path) as pdf:
        texts = pdf.all_text()
    chosen = choose_pages(texts)
    reader = PlumberWords(str(pdf_path))
    tables = []
    for page in sorted(chosen):
        width, height = reader.page_size(page)
        tables += read_tables(
            reader.words(page), page_index=page, page_width=width, page_height=height
        )
    unmapped = extract_financials(tables).unmapped
    by_class = Counter((u.statement.value, structure_class(u.label)) for u in unmapped)
    out: dict[str, object] = {
        "file": pdf_path.name, "unmapped_rows": len(unmapped),
        "by_statement_and_class": {f"{s}/{c}": n for (s, c), n in sorted(by_class.items())},
    }  # fmt: skip
    if with_labels:
        labels = Counter(
            (u.statement.value, normalise_label(strip_enumerators(u.label)))
            for u in unmapped
        )
        out["labels_dev_set_only"] = [
            {"statement": s, "label": label, "rows": n}
            for (s, label), n in labels.most_common()
        ]
    return out


if __name__ == "__main__":
    result = run(Path(sys.argv[1]), "--labels" in sys.argv[3:])
    Path(sys.argv[2]).write_text(
        json.dumps(result, indent=1, ensure_ascii=False), encoding="utf-8"
    )
    print(result["unmapped_rows"], result["by_statement_and_class"])
