"""OCR hooks. The reader never imports an OCR engine directly: it takes an `OcrEngine`.

`RapidOcrEngine` (RapidOCR, Apache-2.0) is optional and imported lazily. `NullOcr` finds nothing,
so a page that needs OCR and has no engine becomes UNREADABLE and goes to review, never a guess.
Words come back in PDF points with a confidence, ready for the table reader.
"""

from __future__ import annotations

import importlib
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any, Protocol

import yaml
from pydantic import BaseModel, ConfigDict

from app.reading.router import PageClass
from app.reading.types import Word
from app.reading.words import group_lines

_DEVANAGARI = {ord("०") + i: str(i) for i in range(10)}
DEFAULT_MIN_CONFIDENCE = Decimal("0.50")
DEFAULT_MIN_LINE_CONFIDENCE = Decimal("0.75")
OCR_THRESHOLDS_PATH = Path(__file__).resolve().parents[3] / "fields" / "ocr_thresholds.yaml"


@lru_cache(maxsize=1)
def load_ocr_line_threshold(path: Path = OCR_THRESHOLDS_PATH) -> Decimal:
    if not path.is_file():
        return DEFAULT_MIN_LINE_CONFIDENCE
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return Decimal(str(data.get("min_line_confidence", DEFAULT_MIN_LINE_CONFIDENCE)))


class OcrUnavailableError(RuntimeError):
    """The optional OCR engine is not installed."""


class OcrWord(BaseModel):
    """A recognised word in image pixels."""

    model_config = ConfigDict(frozen=True)

    text: str
    x0: float
    top: float
    x1: float
    bottom: float
    conf: Decimal


class OcrEngine(Protocol):
    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]: ...


class NullOcr:
    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        return []


class OcrLine(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    confidence: Decimal
    min_word_confidence: Decimal
    top: float
    bottom: float
    flagged: bool = False
    flag_reason: str = ""


class OcrResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    page_class: PageClass
    words: list[Word]
    ocr_text: str = ""
    mean_confidence: Decimal | None = None
    lines: tuple[OcrLine, ...] = ()
    flagged_lines: tuple[OcrLine, ...] = ()

    @property
    def unreadable(self) -> bool:
        return self.page_class is PageClass.UNREADABLE


def convert_devanagari_digits(text: str) -> str:
    return text.translate(_DEVANAGARI)


def _has_known_box(word: OcrWord) -> bool:
    return word.x1 > word.x0 and word.bottom > word.top


def ocr_page(
    engine: OcrEngine,
    png: bytes,
    *,
    dpi: int,
    is_blank: bool = False,
    min_confidence: Decimal = DEFAULT_MIN_CONFIDENCE,
    min_line_confidence: Decimal | None = None,
) -> OcrResult:
    """Run OCR on a rendered page and return citable box words, line confidences, and text."""
    scale = 72.0 / dpi
    line_threshold = (
        load_ocr_line_threshold() if min_line_confidence is None else min_line_confidence
    )
    raw = [w for w in engine.recognise(png, dpi) if w.text.strip()]
    if not raw:
        return OcrResult(page_class=PageClass.BLANK if is_blank else PageClass.UNREADABLE, words=[])
    mean_conf = sum((w.conf for w in raw), Decimal(0)) / Decimal(len(raw))
    if mean_conf < min_confidence:
        return OcrResult(
            page_class=PageClass.UNREADABLE,
            words=[],
            ocr_text="",
            mean_confidence=mean_conf,
        )
    texts = [convert_devanagari_digits(w.text.strip()) for w in raw]
    words = [
        Word(
            text=convert_devanagari_digits(w.text),
            x0=w.x0 * scale,
            x1=w.x1 * scale,
            top=w.top * scale,
            bottom=w.bottom * scale,
            conf=w.conf,
        )
        for w in raw
        if _has_known_box(w)
    ]
    ocr_lines: list[OcrLine] = []
    for line_words in group_lines(words):
        confs = [w.conf for w in line_words if w.conf is not None]
        if confs:
            line_conf = (sum(confs, Decimal(0)) / Decimal(len(confs))).quantize(Decimal("0.0001"))
            min_w = min(confs)
        else:
            line_conf = mean_conf
            min_w = mean_conf
        flagged = line_conf < line_threshold
        ocr_lines.append(
            OcrLine(
                text=" ".join(w.text for w in line_words),
                confidence=line_conf,
                min_word_confidence=min_w,
                top=min(w.top for w in line_words),
                bottom=max(w.bottom for w in line_words),
                flagged=flagged,
                flag_reason="LOW_OCR_CONFIDENCE" if flagged else "",
            )
        )
    flagged_lines = tuple(ln for ln in ocr_lines if ln.flagged)
    return OcrResult(
        page_class=PageClass.OCR,
        words=words,
        ocr_text=" ".join(texts),
        mean_confidence=mean_conf,
        lines=tuple(ocr_lines),
        flagged_lines=flagged_lines,
    )


class RapidOcrEngine:
    """RapidOCR via onnxruntime. Pass `rec_model_path` for the Devanagari recognition model."""

    def __init__(self, rec_model_path: str | None = None) -> None:
        try:
            module = importlib.import_module("rapidocr_onnxruntime")
        except ImportError as exc:
            raise OcrUnavailableError("rapidocr-onnxruntime is not installed") from exc
        kwargs: dict[str, Any] = {"rec_model_path": rec_model_path} if rec_model_path else {}
        self._engine = module.RapidOCR(**kwargs)

    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        result, _ = self._engine(png)
        words: list[OcrWord] = []
        for box, text, score in result or []:
            xs, ys = [p[0] for p in box], [p[1] for p in box]
            words.append(
                OcrWord(
                    text=str(text),
                    x0=min(xs),
                    top=min(ys),
                    x1=max(xs),
                    bottom=max(ys),
                    conf=Decimal(str(round(float(score), 4))),
                )
            )
        return words
