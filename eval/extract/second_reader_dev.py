"""Second reader on the DEV answer keys: a blind local model reads the key page (AI helper only).

Blind: the model sees one printed page and a field key, never the answer. The call goes through the
one gateway (`app.llm.router.Router`, local Ollama only, every call in the sink's audit list).
A model answer is kept only if its quote is on the page and contains the value (Reader B's check).
Values are compared on the printed number or the name set; the period is not checked here, so the
model column is a page-and-value result, and the report says so.

Usage (from backend/): python ../eval/extract/second_reader_dev.py --out reports/second_reader_dev.md
"""

from __future__ import annotations

import argparse
import csv
import re
import sys
from collections import defaultdict
from decimal import Decimal, InvalidOperation
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "eval" / "extract"))

import pypdfium2  # noqa: E402
from app.llm.contracts import (
    Mode,  # noqa: E402
    Role,  # noqa: E402
)
from app.llm.providers import ollama_provider  # noqa: E402
from app.llm.router import InMemorySink, Router, RouterSettings  # noqa: E402
from app.rag.reader_b import InMemoryCandidateStore, ReaderB  # noqa: E402
from score_verified import _name_set, dev_documents  # noqa: E402

MODEL = "qwen2.5:1.5b"
_NUM = re.compile(r"\(?-?[\d,]+(?:\.\d+)?\)?")


def _dec(text: str) -> Decimal | None:
    m = _NUM.search(text or "")
    if not m:
        return None
    raw = m.group(0)
    neg = raw.startswith("(") or raw.startswith("-")
    try:
        d = Decimal(re.sub(r"[^\d.]", "", raw))
    except InvalidOperation:
        return None
    return -d if neg else d


def same(model_value: str, key_value: str) -> bool:
    a, b = _dec(model_value), _dec(key_value)
    if a is not None and b is not None and re.search(r"\d", key_value):
        return abs(a) == abs(b)
    return _name_set(model_value) == _name_set(key_value)


def load_rows() -> list[dict[str, str]]:
    rows = []
    for path in sorted((ROOT / "eval" / "gold" / "verified").glob("*.csv")):
        with path.open(encoding="utf8", newline="") as fh:
            rows += [r for r in csv.DictReader(fh) if r["document"] in dev_documents()]
    return rows


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default="reports/second_reader_dev.md")
    parser.add_argument("--limit-pages", type=int, default=0)
    args = parser.parse_args()
    sink = InMemorySink()
    router = Router(
        [ollama_provider(MODEL, timeout_s=300.0)],
        RouterSettings(mode=Mode.LOCAL, chains={Role.EXTRACTION: ("ollama",)}),
        sink=sink,
    )
    store = InMemoryCandidateStore()
    reader = ReaderB(router, store)
    rows = load_rows()
    by_page: dict[tuple[str, int], list[dict[str, str]]] = defaultdict(list)
    for r in rows:
        by_page[(r["document"], int(r["pages"].split("|")[0]))].append(r)
    pdfs: dict[str, pypdfium2.PdfDocument] = {}
    results: dict[tuple[str, str, str, str], bool] = {}
    keys = sorted(by_page)
    if args.limit_pages:
        keys = keys[: args.limit_pages]
    for n, (doc, page) in enumerate(keys, 1):
        if doc not in pdfs:
            path = next((ROOT / "samples").rglob(doc))
            pdfs[doc] = pypdfium2.PdfDocument(str(path))
        text = pdfs[doc][page - 1].get_textpage().get_text_bounded()
        fields = sorted({r["key"] for r in by_page[(doc, page)]})
        out = reader.read_page(
            deal_id="dev", page_index=page, text=text, fields=fields, rule_candidates=0
        )
        print(n, len(keys), doc, page, len(out.proposed), out.skipped or "", flush=True)
        for r in by_page[(doc, page)]:
            hit = any(
                p.field_key == r["key"] and same(p.value_text, r["value"])
                for p in out.proposed
            )
            results[(doc, r["key"], r["period"], r["value"])] = hit
    ok = sum(results.values())
    lines = [
        "# Second reader on DEV (blind local model, page and value only)",
        "",
        f"Model: {MODEL} (local, Ollama). Answer-key reviewer: AI review, not a bank person.",
        f"Rows tried: {len(results)} (pages read: {len(keys)}). Model found the printed value with a quote on the page: {ok}.",
        f"Audit calls logged in the gateway sink: {len(sink.audits)}.",
        "",
        "doc | key | period | value | model",
    ]
    lines += [
        f"{d} | {k} | {p} | {v} | {'FOUND' if h else 'not found'}"
        for (d, k, p, v), h in sorted(results.items())
    ]
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
