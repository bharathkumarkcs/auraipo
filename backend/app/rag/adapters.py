"""Fill the typed chunker input from the processed JSON files (datasets/offer_documents_processed).

Those files have page text, text chunks tagged with a chapter, and tables with a page number but no
boxes or positions. A heading block is emitted wherever the chapter label changes, so the chunker's
own chapter logic decides what is a real chapter.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any

from app.rag.models import Block, BlockKind, DocumentInput, PageInput, TableInput

_PRINTED = re.compile(r"^(?:[ivxlcdm]+|\d{1,4})$", re.IGNORECASE)
MAX_PRINTED_LEN = 6


def _load(path: Path) -> list[dict[str, Any]]:
    data = json.loads(path.read_text(encoding="utf-8"))
    return data  # type: ignore[no-any-return]


def printed_page_of(page_text: str) -> str | None:
    """A bare number or roman numeral on the last non-empty line, if there is one."""
    for line in reversed([ln.strip() for ln in page_text.splitlines() if ln.strip()]):
        if _PRINTED.match(line) and len(line) <= MAX_PRINTED_LEN:
            return line
        return None
    return None


def load_processed_document(folder: Path, document_id: str) -> DocumentInput:
    pages_raw = _load(folder / "pages.json")
    chunks_raw = _load(folder / "text_chunks.json")
    tables_raw = _load(folder / "tables.json")
    doc_type = str(pages_raw[0].get("document_type", "")) if pages_raw else ""
    blocks_by_page: dict[int, list[Block]] = defaultdict(list)
    chapter = ""
    for chunk in chunks_raw:
        title = str(chunk.get("chapter") or "")
        page = int(chunk["page"])
        if title and title != chapter:
            blocks_by_page[page].append(Block(text=title, kind=BlockKind.HEADING))
            chapter = title
        blocks_by_page[page].append(Block(text=str(chunk["text"])))
    tables_by_page: dict[int, list[TableInput]] = defaultdict(list)
    for table in tables_raw:
        tables_by_page[int(table["page"])].append(
            TableInput(table_id=str(table["table_id"]), rows=table["rows"])
        )
    pages = [
        PageInput(
            pdf_page_index=int(p["page"]),
            printed_page=printed_page_of(str(p.get("text", ""))),
            blocks=blocks_by_page.get(int(p["page"]), []),
            tables=tables_by_page.get(int(p["page"]), []),
        )
        for p in pages_raw
    ]
    return DocumentInput(document_id=document_id, doc_type=doc_type, pages=pages)
