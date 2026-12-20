"""Fetch the official texts named in the public source register and check every quoted clause.

Writes reports/policy_quote_check.md. Needs the backend virtual environment (pypdfium2, PyYAML) and
network access to the publishers named in policy/sources/public_regulatory_sources.yaml. TLS
certificates are verified. A document that cannot be fetched (network, certificate store, format) is
reported TEXT_NOT_LOADED with the reason, never guessed. You may also save a document's text as
policy/texts/<DOCUMENT_ID>.txt yourself; a saved file is used instead of the download.
Run from the repository root:  PYTHONPATH=backend python tools/check_policy_quotes.py
"""

from __future__ import annotations

import hashlib
import re
import sys
import urllib.request
from html.parser import HTMLParser
from pathlib import Path

import pypdfium2 as pdfium
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.policy.clause_check import check_sources

REGISTER = ROOT / "policy" / "sources" / "public_regulatory_sources.yaml"
TEXTS = ROOT / "policy" / "texts"
REPORT = ROOT / "reports" / "policy_quote_check.md"
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
RECORDED_SHA256 = {
    "RBI_CRM": "23e8c7eadf6e7e202d3946252f52fd456d44c70acd98a71dfe3267563bd358af",
}
_AMENDMENT_OPEN = re.compile(r"\d+\[")


def strip_amendment_footnotes(text: str) -> str:
    """Strip inline statutory amendment footnote markers such as '54[' or '490[:]'."""
    return _AMENDMENT_OPEN.sub("", text).replace("]", "")


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []
        self._skip = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._skip += tag in ("script", "style")

    def handle_endtag(self, tag: str) -> None:
        self._skip -= tag in ("script", "style") and self._skip > 0

    def handle_data(self, data: str) -> None:
        if not self._skip:
            self.parts.append(data)


def _fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(request, timeout=300) as response:
        return bytes(response.read())


def _text(data: bytes) -> str:
    if data[:5] == b"%PDF-":
        pdf = pdfium.PdfDocument(data)
        pages = []
        for index in range(len(pdf)):
            page = pdf[index]
            textpage = page.get_textpage()
            pages.append(textpage.get_text_bounded())
            textpage.close()
            page.close()
        return "\n".join(pages)
    parser = _Text()
    parser.feed(data.decode("utf-8", errors="replace"))
    return re.sub(r"\s+", " ", " ".join(parser.parts))


def _load(doc_id: str, doc: dict[str, str]) -> tuple[str | None, str]:
    saved = TEXTS / f"{doc_id}.txt"
    if saved.is_file():
        return strip_amendment_footnotes(saved.read_text(encoding="utf-8")), "saved text file used"
    try:
        data = _fetch(doc["url"])
    except (OSError, ValueError) as exc:  # network, TLS, format: a result, not a crash
        return None, f"not loaded: {type(exc).__name__}"
    digest = hashlib.sha256(data).hexdigest()
    want = doc.get("sha256") or RECORDED_SHA256.get(doc_id)
    note = (
        f"SHA-256 matches the register (`{digest}`)"
        if want == digest
        else (
            f"no SHA-256 in the register (`{digest}`)"
            if not want
            else f"SHA-256 DIFFERS from the register (got `{digest}`)"
        )
    )
    return strip_amendment_footnotes(_text(data)), note


def main() -> int:
    register = yaml.safe_load(REGISTER.read_text(encoding="utf-8"))
    texts: dict[str, str] = {}
    notes: dict[str, str] = {}
    for doc_id, doc in register["documents"].items():
        text, notes[doc_id] = _load(doc_id, doc)
        if text is not None:
            texts[doc_id] = text
    results = check_sources(register["sources"], texts)
    counts: dict[str, int] = {}
    for r in results:
        counts[r.status] = counts.get(r.status, 0) + 1
    lines = [
        "# Policy quote check",
        "",
        "Each quote in the public source register looked up, word for word, in the publisher's own text.",
        "",
        "| Document | Text |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in notes.items()),
        "",
        "| Status | Sources |",
        "|---|---|",
        *(f"| {k} | {v} |" for k, v in sorted(counts.items())),
        "",
        "| Source | Clause | Status |",
        "|---|---|---|",
        *(
            f"| {r.source_id} | {register['sources'][r.source_id]['clause']} | {r.status} |"
            for r in results
        ),
    ]
    REPORT.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[:20]))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
