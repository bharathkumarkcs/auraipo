"""Parse-and-extract pipeline for one PDF: routing counts, text facts, financial tables.

No database and no network. It calls the extractors as they are (`app.extract`) and attaches
evidence to every candidate: 0-based page index and, for table rows, the row box in PDF points
(origin top-left). Text facts carry the page and the matched excerpt but no box yet (UNSURE).
The text layer is read first (`read_text_layer`); pages routed to OCR are read after, in a second
pass (`run_ocr_pass`) and only when an engine factory is given (FR-RD-10). OCR text goes through
the same fact rules and every candidate from it carries the `OCR_TEXT` flag for review. With no
engine, or when OCR finds nothing usable, the page is counted and never guessed.
Each stage is guarded; a failing stage is recorded as a `StageCrash` (stage and error class only:
no message, path or stack trace) and the other stages still run.
Statement-page detection is a title-plus-numbers rule copied from eval/extract/blind_run.py.
"""

from __future__ import annotations

import re
import time
from collections import Counter
from collections.abc import Callable, Sequence
from datetime import date
from decimal import Decimal
from functools import partial
from pathlib import Path
from typing import TypeVar

from pydantic import BaseModel, ConfigDict

from app.extract.crosscheck import check_cross_sections, values_from_candidates
from app.extract.crosscheck import failing_terms as cross_failing_terms
from app.extract.eps_text import eps_from_page
from app.extract.facts import extract_facts
from app.extract.financials import extract_financials
from app.extract.footing import FootingResult, check_footings, failing_terms
from app.reading.ocr import OcrEngine, ocr_page
from app.reading.pdf import PdfFile
from app.reading.plumber_words import PlumberWords
from app.reading.router import classify_page, metrics_from_text
from app.reading.second_reader import Disagreement, apply_second_reader
from app.reading.sections import index_sections, load_chapters
from app.reading.table_reader import read_tables
from app.reading.types import Box, Table, Word

EXTRACTOR_VERSION = "0.1.0"
STATEMENT_TITLE = re.compile(
    r"(profit\s+and\s+loss|balance\s+sheet|cash\s+flows?|assets\s+and\s+liabilities"
    r"|financial\s+position|summary\s+of\s+restated\s+(?:consolidated\s+|standalone\s+)?financial\s+information)",
    re.IGNORECASE,
)
# A key-indicator table is titled anywhere on its page (often under a paragraph of text).
KPI_TITLE = re.compile(
    r"key\s+(?:financial\s+)?performance\s+indicators|financial\s+(?:kpis?|snapshot|highlights)",
    re.IGNORECASE,
)
# A "Net worth" row with at least three amounts marks a ratio / key-figure table.
NET_WORTH_ROW = re.compile(
    r"^[ \t]*net\s*worth\b[^\n]*?(?:\d[\d,]*\.\d{2}[ \t]+){2,}\(?\d[\d,]*\.\d{2}",
    re.IGNORECASE | re.MULTILINE,
)
# A per-share block (accounting ratios, basis for issue price, EPS note): a Basic row and a Diluted
# row, each with at least two decimal amounts on the same line.
_EPS_LINE = (
    r"^[ \t]*(?:restated\s+)?%s\b[^\n]*?(?:\(?\d[\d,]*\.\d{1,2}\)?[ \t]+)+\(?\d[\d,]*\.\d{1,2}\)?"
)
EPS_BASIC_ROW = re.compile(_EPS_LINE % "basic", re.IGNORECASE | re.MULTILINE)
EPS_DILUTED_ROW = re.compile(_EPS_LINE % "diluted", re.IGNORECASE | re.MULTILINE)
# One merged row ("Basic/Diluted earnings per share 1.54 4.25 ..."); its label may wrap.
EPS_MERGED_ROW = re.compile(
    r"basic\s*(?:and\s+|/\s*|&\s*)diluted\s+(?:earnings|eps)[^\d]{0,40}?"
    r"(?:\(?\d[\d,]*\.\d{1,2}\)?\s+){2,}",
    re.IGNORECASE,
)
CONTINUATION_HEAD = re.compile(r"\bParticulars\b")
MIN_CONTINUATION_AMOUNTS = 8
HEAD_CHARS = 700
MIN_AMOUNTS = 10
# an amount has two decimals, or comma-grouped thousands (statements printed in whole millions)
AMOUNT = re.compile(r"\d[\d,]*\.\d{2}|\d{1,3}(?:,\d{2,3})+(?![\d,])")
NOT_DISCLOSED = "NOT_DISCLOSED"
NIL = "NIL"
FOUND = "FOUND"
_PLAIN_NUMBER = re.compile(r"^\d+(?:\.\d+)?$")
OCR_FLAG = "OCR_TEXT"
CALCULATED_FLAG = "CALCULATED_FOR_REVIEW"
DEFAULT_OCR_DPI = 200
OCR_CLASS = "OCR"

T = TypeVar("T")


class StageCrash(BaseModel):
    model_config = ConfigDict(frozen=True)

    stage: str
    error_type: str


class ExtractedCandidate(BaseModel):
    """One candidate with its evidence. `status` is FOUND, NIL or NOT_DISCLOSED."""

    model_config = ConfigDict(frozen=True)

    field_key: str
    kind: str  # "financial" | "fact"
    status: str
    value_decimal: Decimal | None
    value_text: str | None
    period_key: str
    period_end: date | None
    scope: str | None
    unit_scale: int | None
    page_index0: int
    box: Box | None
    excerpt: str
    confidence: Decimal
    flags: tuple[str, ...] = ()


class CrossFailure(BaseModel):
    """A failed cross-section check: shown to a person as an exception, never resolved here."""

    model_config = ConfigDict(frozen=True)

    identity: str
    period_end: date | None
    scope: str | None
    left: Decimal | None
    right: Decimal | None
    difference: Decimal | None
    reason: str
    terms: tuple[tuple[str, date | None, str | None], ...]


class PipelineResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    pdf_pages: int
    routing: dict[str, int]
    statement_pages: tuple[int, ...]
    candidates: tuple[ExtractedCandidate, ...]
    unmapped_rows: int
    crashes: tuple[StageCrash, ...]
    seconds: dict[str, float]
    ocr_pages: tuple[int, ...] = ()
    ocr_pages_read: int = 0
    ocr_pages_unreadable: int = 0
    footings: tuple[FootingResult, ...] = ()
    cross_failures: tuple[CrossFailure, ...] = ()
    second_reader: tuple[Disagreement, ...] = ()


def statement_pages(texts: list[str]) -> list[int]:
    """Pages with a statement title and many amounts, plus the untitled table pages that follow.

    A continuation page has a `Particulars` header near the top and at least
    MIN_CONTINUATION_AMOUNTS amounts, and directly follows a page already taken.
    """
    found: list[int] = []
    for i, text in enumerate(texts):
        amounts = len(AMOUNT.findall(text))
        titled = (
            STATEMENT_TITLE.search(text[:HEAD_CHARS])
            or KPI_TITLE.search(text)
            or NET_WORTH_ROW.search(text)
        ) and amounts >= MIN_AMOUNTS
        titled = titled or bool(
            (EPS_BASIC_ROW.search(text) and EPS_DILUTED_ROW.search(text))
            or EPS_MERGED_ROW.search(text)
        )
        continues = (
            bool(found)
            and found[-1] == i - 1
            and CONTINUATION_HEAD.search(text[:HEAD_CHARS])
            and amounts >= MIN_CONTINUATION_AMOUNTS
        )
        if titled or continues:
            found.append(i)
    return found


def _classes(pdf: PdfFile, texts: list[str]) -> list[str]:
    out: list[str] = []
    for index, text in enumerate(texts):
        metrics = metrics_from_text(text, pdf.image_area_ratio(index))
        blank = pdf.is_blank_image(index) if metrics.chars < 40 else False
        out.append(classify_page(metrics, is_blank=blank).value)
    return out


def _read_ocr_pages(
    run: _Run, pdf: PdfFile, pages: list[int], engine: OcrEngine, dpi: int
) -> tuple[dict[int, str], int]:
    """OCR text per readable page, and the number of pages OCR could not read."""
    read: dict[int, str] = {}
    unreadable = 0
    for page in pages:

        def one(p: int = page) -> str | None:
            result = ocr_page(engine, pdf.render_png(p, dpi=dpi), dpi=dpi)
            return None if result.unreadable or not result.ocr_text else result.ocr_text

        before = len(run.crashes)
        text = run.guard(f"ocr_p{page}", one, None, bucket="ocr")
        crashed = len(run.crashes) > before
        if text is not None:
            read[page] = text
        elif not crashed:
            unreadable += 1
    return read, unreadable


def _period_key(kind: str, period_end: date | None) -> str:
    return f"{kind}:{period_end.isoformat()}" if period_end else "STATIC"


def _row_boxes(tables: list[Table]) -> dict[tuple[int, str, str], Box]:
    return {
        (row.pdf_page_index, row.label, str(Decimal(str(row.top)))): row.box
        for table in tables
        for row in table.rows
    }


class _Run:
    def __init__(self) -> None:
        self.crashes: list[StageCrash] = []
        self.seconds: dict[str, float] = {}

    def guard(self, stage: str, fn: Callable[[], T], default: T, bucket: str | None = None) -> T:
        started = time.perf_counter()
        try:
            return fn()
        except Exception as exc:  # noqa: BLE001 - a failing stage is a result, not a crash
            self.crashes.append(StageCrash(stage=stage, error_type=type(exc).__name__))
            return default
        finally:
            key = bucket or stage
            self.seconds[key] = round(self.seconds.get(key, 0.0) + time.perf_counter() - started, 2)


def _fact_candidates(
    texts: list[str], page_words: Callable[[int], Sequence[Word]] | None = None
) -> list[ExtractedCandidate]:
    out: list[ExtractedCandidate] = []
    sections = index_sections(texts, load_chapters())
    for fact in extract_facts(texts, page_words, sections):
        disclosed = fact.status != NOT_DISCLOSED and fact.value is not None
        out.append(
            ExtractedCandidate(
                field_key=fact.key,
                kind="fact",
                status=FOUND if disclosed else NOT_DISCLOSED,
                value_decimal=(
                    Decimal(fact.value)
                    if fact.value is not None and _is_plain(fact.value)
                    else None
                ),
                value_text=fact.value if disclosed else None,
                period_key="STATIC",
                period_end=None,
                scope=None,
                unit_scale=None,
                page_index0=fact.page_index,
                box=None,
                excerpt=fact.evidence,
                confidence=Decimal("0"),  # regex rule: no score claimed
                flags=(CALCULATED_FLAG,) if fact.basis.startswith("calculated") else (),
            )
        )
    return out


_EPS_PAGE_HINT = re.compile(r"basic|diluted", re.IGNORECASE)
TEXT_LAYOUT_FLAG = "TEXT_LAYOUT"


def _eps_text_candidates(texts: list[str]) -> list[ExtractedCandidate]:
    """Per-share figures from the issue-price and accounting-ratio layouts (page text, no box)."""
    out: list[ExtractedCandidate] = []
    for index, text in enumerate(texts):
        if not _EPS_PAGE_HINT.search(text):
            continue
        for r in eps_from_page(text, index):
            out.append(
                ExtractedCandidate(
                    field_key=r.key,
                    kind="financial",
                    status=FOUND,
                    value_decimal=r.value,
                    value_text=None,
                    period_key=_period_key(r.kind.value, r.period_end),
                    period_end=r.period_end,
                    scope=None,
                    unit_scale=None,
                    page_index0=r.page_index,
                    box=None,
                    excerpt=r.excerpt[:128],
                    confidence=Decimal("0"),
                    flags=(TEXT_LAYOUT_FLAG, "BASIS_UNKNOWN"),
                )
            )
    return out


def _is_plain(value: str | None) -> bool:
    return value is not None and _PLAIN_NUMBER.match(value) is not None


FOOTING_FAIL = "FOOTING_FAIL"
CROSS_CHECK_FAIL = "CROSS_CHECK_FAIL"
CROSS_FAIL_CONFIDENCE_CAP = Decimal("0.30")


def apply_cross_check(
    candidates: Sequence[ExtractedCandidate],
) -> tuple[list[ExtractedCandidate], tuple[CrossFailure, ...]]:
    """Flag the candidates inside a failed cross-section check and cap their confidence.

    A value is never changed, replaced or dropped: the flag and the failure list let the job open an
    exception for a person to look at.
    """
    results = check_cross_sections(values_from_candidates(candidates))
    failing = cross_failing_terms(results)
    failures = tuple(
        CrossFailure(
            identity=r.identity, period_end=r.period_end, scope=r.scope, left=r.left,
            right=r.right, difference=r.difference, reason=r.reason, terms=r.terms,
        )
        for r in results
        if r.status == "FAIL"
    )  # fmt: skip
    flagged = [
        (
            c.model_copy(
                update={
                    "flags": (*c.flags, CROSS_CHECK_FAIL),
                    "confidence": min(c.confidence, CROSS_FAIL_CONFIDENCE_CAP),
                }
            )
            if (c.field_key.split("[", 1)[0], c.period_end, c.scope) in failing
            else c
        )
        for c in candidates
    ]
    return flagged, failures


def _financial_candidates(
    tables: list[Table],
) -> tuple[list[ExtractedCandidate], int, tuple[FootingResult, ...]]:
    extraction = extract_financials(tables)
    footings = tuple(check_footings(extraction.candidates))
    failing = failing_terms(footings)
    boxes = _row_boxes(tables)
    out: list[ExtractedCandidate] = []
    for c in extraction.candidates:
        out.append(
            ExtractedCandidate(
                field_key=c.key,
                kind="financial",
                status=NIL if c.is_nil else FOUND,
                value_decimal=c.value,
                value_text=NIL if c.is_nil else None,
                period_key=_period_key(c.period_kind.value, c.period_end),
                period_end=c.period_end,
                scope=c.scope,
                unit_scale=c.unit_scale,
                page_index0=c.page_index,
                box=boxes.get((c.page_index, c.label, str(c.row_top))),
                excerpt=c.raw[:128],
                confidence=Decimal("0"),
                flags=(
                    *(f.code for f in c.flags),
                    *((FOOTING_FAIL,) if (c.key, c.period_end, c.scope) in failing else ()),
                ),
            )
        )
    return out, len(extraction.unmapped), footings


def run_pipeline(
    pdf_path: Path,
    ocr_factory: Callable[[], OcrEngine] | None = None,
    ocr_dpi: int = DEFAULT_OCR_DPI,
) -> PipelineResult:
    """Read one PDF: the text layer first, then (with an engine) the pages routed to OCR."""
    digital = read_text_layer(pdf_path)
    if ocr_factory is None or not digital.ocr_pages:
        return digital
    return with_ocr(digital, run_ocr_pass(pdf_path, digital.ocr_pages, ocr_factory, ocr_dpi))


def _page_tables(reader: PlumberWords | None, page: int) -> list[Table]:
    assert reader is not None  # only called when the word reader opened
    width, height = reader.page_size(page)
    return read_tables(reader.words(page), page_index=page, page_width=width, page_height=height)


def _text_fill(candidates: list[ExtractedCandidate], texts: list[str]) -> list[ExtractedCandidate]:
    """Gap fillers after the table reader (app/reading/text_fill.py; lazy import avoids a cycle)."""
    from app.reading.text_fill import fill_from_text_lines, net_worth_fallback

    added = fill_from_text_lines(candidates, texts)
    return added + net_worth_fallback([*candidates, *added])


def read_text_layer(pdf_path: Path) -> PipelineResult:
    """Facts and tables from the text layer; pages routed to OCR are listed, not read."""
    run = _Run()
    candidates: list[ExtractedCandidate] = []
    unmapped = 0
    tables: list[Table] = []
    pages_found: list[int] = []
    with PdfFile(pdf_path) as pdf:
        total = len(pdf)
        texts: list[str] = run.guard("read_text", pdf.all_text, [])
        classes: list[str] = run.guard("routing", lambda: _classes(pdf, texts), [])
    reader: PlumberWords | None = run.guard("open_words", lambda: PlumberWords(pdf_path), None)
    words = reader.words if reader is not None else None
    try:
        # positioned words are read only for the pages that need them (the peer P/E table)
        candidates += run.guard("facts", lambda: _fact_candidates(texts, words), [])
        candidates += run.guard("eps_text", lambda: _eps_text_candidates(texts), [])
        pages_found = statement_pages(texts) if reader is not None else []
        for page in pages_found:
            tables += run.guard(
                f"tables_p{page}", partial(_page_tables, reader, page), [], "tables"
            )
    finally:
        if reader is not None:
            reader.close()
    empty: tuple[list[ExtractedCandidate], int, tuple[FootingResult, ...]] = ([], 0, ())
    found, unmapped, footings = run.guard(
        "financials", lambda: _financial_candidates(tables), empty
    )
    candidates += found
    cross_default: tuple[list[ExtractedCandidate], tuple[CrossFailure, ...]] = (
        candidates,
        (),
    )
    candidates, cross_failures = run.guard(
        "cross_check", lambda: apply_cross_check(candidates), cross_default
    )
    second_default: tuple[list[ExtractedCandidate], tuple[Disagreement, ...]] = (
        candidates,
        (),
    )
    candidates, second = run.guard(
        "second_reader", lambda: apply_second_reader(candidates, texts), second_default
    )
    candidates += run.guard("text_fill", lambda: _text_fill(candidates, texts), [])
    return PipelineResult(
        pdf_pages=total,
        routing=dict(Counter(classes)),
        statement_pages=tuple(pages_found),
        candidates=tuple(candidates),
        unmapped_rows=unmapped,
        crashes=tuple(run.crashes),
        seconds=run.seconds,
        ocr_pages=tuple(i for i, c in enumerate(classes) if c == OCR_CLASS),
        footings=footings,
        cross_failures=cross_failures,
        second_reader=second,
    )


class OcrPass(BaseModel):
    """What the OCR pass found: FOUND facts only, each flagged `OCR_TEXT`."""

    model_config = ConfigDict(frozen=True)

    candidates: tuple[ExtractedCandidate, ...]
    pages_read: int
    pages_unreadable: int
    crashes: tuple[StageCrash, ...]
    seconds: dict[str, float]


def run_ocr_pass(
    pdf_path: Path,
    pages: Sequence[int],
    ocr_factory: Callable[[], OcrEngine],
    dpi: int = DEFAULT_OCR_DPI,
) -> OcrPass:
    """OCR the given pages and run the fact rules on their text alone.

    Facts the rules do not find are left out: the text layer pass already reported them.
    """
    run = _Run()
    text: dict[int, str] = {}
    unreadable = 0
    engine = run.guard("ocr_engine", ocr_factory, None)
    if engine is not None and pages:
        with PdfFile(pdf_path) as pdf:
            total = len(pdf)
            text, unreadable = _read_ocr_pages(run, pdf, list(pages), engine, dpi)
        texts = [text.get(i, "") for i in range(total)]
        facts: list[ExtractedCandidate] = (
            run.guard("ocr_facts", lambda: _fact_candidates(texts), []) if text else []
        )
        found = [c for c in facts if c.status == FOUND and c.page_index0 in text]
        flagged = tuple(c.model_copy(update={"flags": (*c.flags, OCR_FLAG)}) for c in found)
    else:
        flagged = ()
    return OcrPass(
        candidates=flagged,
        pages_read=len(text),
        pages_unreadable=unreadable,
        crashes=tuple(run.crashes),
        seconds=run.seconds,
    )


def with_ocr(digital: PipelineResult, ocr: OcrPass) -> PipelineResult:
    return digital.model_copy(
        update={
            "candidates": digital.candidates + ocr.candidates,
            "crashes": digital.crashes + ocr.crashes,
            "seconds": {**digital.seconds, **ocr.seconds},
            "ocr_pages_read": ocr.pages_read,
            "ocr_pages_unreadable": ocr.pages_unreadable,
        }
    )
