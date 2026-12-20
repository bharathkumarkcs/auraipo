"""Section indexer against each train document's printed contents page (no hold-out document).

For each train document: how many chapters of the contents page the indexer found, and how many of
those sit on the page the contents promises (verified). Hold-out and validation files are refused.
"""

from __future__ import annotations

import sys
from pathlib import Path

import pypdfium2 as pdfium
import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.reading.labels import find_toc_pages  # noqa: E402
from app.reading.sections import index_sections, load_chapters  # noqa: E402


def train_paths() -> list[Path]:
    split = yaml.safe_load(
        (ROOT / "datasets" / "HOLDOUT.yaml").read_text(encoding="utf-8")
    )
    return [
        ROOT / item["path"]
        for item in split["train"]
        if item["doc_type"] in {"RHP", "DRHP"}
    ]


def page_texts(path: Path) -> list[str]:
    pdf = pdfium.PdfDocument(str(path))
    return [pdf[i].get_textpage().get_text_bounded() for i in range(len(pdf))]


def measure(path: Path) -> dict[str, object]:
    texts = page_texts(path)
    chapters = load_chapters()
    index = index_sections(texts, chapters)
    toc_pages = find_toc_pages(texts)
    return {
        "document": path.name,
        "pages": len(texts),
        "toc_pages": len(toc_pages),
        "chapters_found": len(index.spans),
        "verified": sum(span.verified for span in index.spans),
        "of_chapters": len(chapters),
    }


if __name__ == "__main__":
    for doc in train_paths():
        print(measure(doc), flush=True)
