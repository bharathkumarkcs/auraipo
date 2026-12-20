"""Public snapshot importer for saved PDF, HTML, and XLSX portal captures (Task A17, CONTRACTS 8.4).

Never fetches web pages. Never uses upload time as `captured_at`: missing access timestamps stay
empty and attach the `TIMESTAMP_MISSING` flag. Grey market premium values always carry the
caveat text "unofficial, volatile, not for reliance".
"""

from __future__ import annotations

import json
import re
from collections.abc import Sequence
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation
from html.parser import HTMLParser
from pathlib import Path

import openpyxl

from app.extract.companion_documents import CompanionCandidate, _iso_date
from app.extract.facts_common import FOUND
from app.reading.pdf import PdfFile
from app.vault.registry import DEFAULT_TIERS, DocType

GMP_CAVEAT = "unofficial, volatile, not for reliance"
TIMESTAMP_MISSING_FLAG = "TIMESTAMP_MISSING"

_SOURCE_NAME_RE = re.compile(r"^(?:Source(?:\s+Name)?|Portal)\s*[:|\t]\s*(.+)$", re.I)
_SOURCE_URL_RE = re.compile(r"^(?:Source\s+URL|URL)\s*[:|\t]\s*(https?://\S+)", re.I)
_CAPTURED_RE = re.compile(
    r"^(?:Captured\s+At|Access(?:ed)?\s+(?:At|Time|Date)|As\s+(?:on|at)\s+Snapshot)"
    r"\s*[:|\t]\s*(.+)$",
    re.I,
)
_LOT_RE = re.compile(r"(?:Lot\s+Size|Bid\s+Lot)\s*[:|\t]?\s*([\d,]+)", re.I)
_OPEN_RE = re.compile(
    r"(?:Issue\s+Open(?:s|ing)?\s+Date|Open\s+Date|Bid\s*/\s*Offer\s+Opens?\s+On)\s*[:|\t]\s*(.+)$",
    re.I,
)
_CLOSE_RE = re.compile(
    r"(?:Issue\s+Clos(?:e|es|ing)?\s+Date|Close\s+Date|Bid\s*/\s*Offer\s+Closes?\s+On)"
    r"\s*[:|\t]\s*(.+)$",
    re.I,
)
_GMP_RE = re.compile(
    r"(?:Grey\s+Market\s+Premium(?:\s*\(GMP\))?|GMP)\s*[:|\t]\s*(?:₹|Rs\.?|INR)?\s*([\d,]+(?:\.\d+)?)",
    re.I,
)
_SUB_RULES: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "qib",
        re.compile(r"(?:Subscription\s+QIB|QIB\s+Subscription)\s*[:|\t]\s*([\d,.]+)x?", re.I),
    ),
    (
        "nii",
        re.compile(r"(?:Subscription\s+NII|NII\s+Subscription)\s*[:|\t]\s*([\d,.]+)x?", re.I),
    ),
    (
        "retail",
        re.compile(
            r"(?:Subscription\s+Retail|Retail\s+Subscription)\s*[:|\t]\s*([\d,.]+)x?",
            re.I,
        ),
    ),
    (
        "employee",
        re.compile(
            r"(?:Subscription\s+Employee|Employee\s+Subscription)\s*[:|\t]\s*([\d,.]+)x?",
            re.I,
        ),
    ),
    (
        "total",
        re.compile(
            r"(?:Subscription\s+Total|Total\s+Subscription)\s*[:|\t]\s*([\d,.]+)x?",
            re.I,
        ),
    ),
)


@dataclass(frozen=True)
class SnapshotMetadata:
    source_name: str
    source_url: str
    captured_at: str
    caveat: str


@dataclass(frozen=True)
class SnapshotImportResult:
    doc_type: DocType
    source_rank: int
    metadata: SnapshotMetadata
    candidates: tuple[CompanionCandidate, ...]


class _HtmlRowExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self._skip_depth = 0
        self._in_cell = False
        self._current_row: list[str] = []
        self._current_cell: list[str] = []
        self.lines: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        del attrs
        low = tag.lower()
        if low in {"script", "style"}:
            self._skip_depth += 1
        elif low == "tr":
            self._current_row = []
        elif low in {"td", "th"}:
            self._in_cell = True
            self._current_cell = []

    def handle_endtag(self, tag: str) -> None:
        low = tag.lower()
        if low in {"script", "style"} and self._skip_depth > 0:
            self._skip_depth -= 1
        elif low in {"td", "th"} and self._in_cell:
            cell = " ".join("".join(self._current_cell).split())
            if cell:
                self._current_row.append(cell)
            self._in_cell = False
        elif low == "tr" and self._current_row:
            self.lines.append(" | ".join(self._current_row))
            self._current_row = []

    def handle_data(self, data: str) -> None:
        if self._skip_depth > 0:
            return
        text = " ".join(data.split())
        if not text:
            return
        if self._in_cell:
            self._current_cell.append(text)
        else:
            self.lines.append(text)


def _to_decimal(raw: str) -> Decimal | None:
    cleaned = raw.replace(",", "").strip()
    if not cleaned:
        return None
    try:
        val = Decimal(cleaned)
    except InvalidOperation:
        return None
    return val if val.is_finite() else None


def _read_pages(path: Path) -> list[str]:
    suffix = path.suffix.lower()
    if suffix == ".pdf":
        with PdfFile(path) as pdf:
            return pdf.all_text()
    if suffix in {".html", ".htm", ".mhtml"}:
        parser = _HtmlRowExtractor()
        parser.feed(path.read_text(encoding="utf-8", errors="replace"))
        return ["\n".join(parser.lines)]
    if suffix == ".xlsx":
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        try:
            pages: list[str] = []
            for ws in wb.worksheets:
                rows = [
                    " | ".join(
                        str(cell).strip() for cell in row if cell is not None and str(cell).strip()
                    )
                    for row in ws.iter_rows(values_only=True)
                ]
                pages.append("\n".join(r for r in rows if r))
            return pages or [""]
        finally:
            wb.close()
    raise ValueError(f"unsupported public snapshot format: {suffix}")


def parse_snapshot_pages(
    pages: Sequence[str], *, document_id: str = "", source_rank: int | None = None
) -> SnapshotImportResult:
    """Extract metadata and field candidates from snapshot page texts."""
    rank = DEFAULT_TIERS[DocType.PUBLIC_SNAPSHOT] if source_rank is None else source_rank
    source_name = ""
    source_url = ""
    captured_at = ""
    for text in pages:
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not source_name and (m := _SOURCE_NAME_RE.match(line)):
                source_name = m.group(1).strip()
            if not source_url and (m := _SOURCE_URL_RE.match(line)):
                source_url = m.group(1).strip()
            if not captured_at and (m := _CAPTURED_RE.match(line)):
                captured_at = m.group(1).strip()

    flags = (TIMESTAMP_MISSING_FLAG,) if not captured_at else ()
    raw_cands: list[CompanionCandidate] = []
    subs: dict[str, str] = {}
    sub_quotes: list[str] = []
    sub_page = 0
    seen_keys: set[str] = set()
    has_gmp = False

    for page_idx, text in enumerate(pages):
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            if "issue.lot_size" not in seen_keys and (m := _LOT_RE.search(line)):
                dec = _to_decimal(m.group(1))
                if dec is not None:
                    seen_keys.add("issue.lot_size")
                    raw_cands.append(
                        CompanionCandidate(
                            key="issue.lot_size",
                            value=str(int(dec)),
                            decimal_value=dec,
                            page_index=page_idx,
                            quote=line[:300],
                            doc_type=DocType.PUBLIC_SNAPSHOT,
                            source_rank=rank,
                            document_id=document_id,
                            status=FOUND,
                            unit="shares",
                            flags=flags,
                        )
                    )
            if "issue.open_date" not in seen_keys and (m := _OPEN_RE.search(line)):
                iso = _iso_date(m.group(1))
                if iso:
                    seen_keys.add("issue.open_date")
                    raw_cands.append(
                        CompanionCandidate(
                            key="issue.open_date",
                            value=iso,
                            page_index=page_idx,
                            quote=line[:300],
                            doc_type=DocType.PUBLIC_SNAPSHOT,
                            source_rank=rank,
                            document_id=document_id,
                            status=FOUND,
                            flags=flags,
                        )
                    )
            if "issue.close_date" not in seen_keys and (m := _CLOSE_RE.search(line)):
                iso = _iso_date(m.group(1))
                if iso:
                    seen_keys.add("issue.close_date")
                    raw_cands.append(
                        CompanionCandidate(
                            key="issue.close_date",
                            value=iso,
                            page_index=page_idx,
                            quote=line[:300],
                            doc_type=DocType.PUBLIC_SNAPSHOT,
                            source_rank=rank,
                            document_id=document_id,
                            status=FOUND,
                            flags=flags,
                        )
                    )
            if "mkt.gmp_value" not in seen_keys and (m := _GMP_RE.search(line)):
                dec = _to_decimal(m.group(1))
                if dec is not None:
                    seen_keys.add("mkt.gmp_value")
                    has_gmp = True
                    raw_cands.append(
                        CompanionCandidate(
                            key="mkt.gmp_value",
                            value=m.group(1).replace(",", "").strip(),
                            decimal_value=dec,
                            page_index=page_idx,
                            quote=line[:300],
                            doc_type=DocType.PUBLIC_SNAPSHOT,
                            source_rank=rank,
                            document_id=document_id,
                            status=FOUND,
                            unit="INR per share",
                            caveat=GMP_CAVEAT,
                            flags=flags,
                        )
                    )
            for cat, pat in _SUB_RULES:
                if cat not in subs and (m := pat.search(line)):
                    dec = _to_decimal(m.group(1))
                    if dec is not None:
                        subs[cat] = m.group(1).replace(",", "").strip()
                        sub_quotes.append(line)
                        sub_page = page_idx

    if subs:
        raw_cands.append(
            CompanionCandidate(
                key="mkt.subscription_snapshot",
                value=json.dumps(subs),
                page_index=sub_page,
                quote="; ".join(sub_quotes)[:300],
                doc_type=DocType.PUBLIC_SNAPSHOT,
                source_rank=rank,
                document_id=document_id,
                status=FOUND,
                flags=flags,
            )
        )

    meta = SnapshotMetadata(
        source_name=source_name,
        source_url=source_url,
        captured_at=captured_at,
        caveat=GMP_CAVEAT if has_gmp else "",
    )
    return SnapshotImportResult(
        doc_type=DocType.PUBLIC_SNAPSHOT,
        source_rank=rank,
        metadata=meta,
        candidates=tuple(raw_cands),
    )


def import_public_snapshot(
    path: Path, *, document_id: str = "", source_rank: int | None = None
) -> SnapshotImportResult:
    """Import a saved public snapshot file (PDF, HTML, or XLSX)."""
    return parse_snapshot_pages(
        _read_pages(path),
        document_id=document_id or path.name,
        source_rank=source_rank,
    )
