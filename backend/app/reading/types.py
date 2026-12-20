"""Typed vocabulary of the reader. Layout numbers are PDF points (floats); money is Decimal."""

from __future__ import annotations

from datetime import date
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict

from app.reading.units import UnitInfo


class Word(BaseModel):
    """A word with its box in PDF points, origin top-left. `conf` is set for OCR words."""

    model_config = ConfigDict(frozen=True)

    text: str
    x0: float
    x1: float
    top: float
    bottom: float
    conf: Decimal | None = None

    @property
    def width(self) -> float:
        return self.x1 - self.x0

    @property
    def height(self) -> float:
        return self.bottom - self.top

    @property
    def center_y(self) -> float:
        return (self.top + self.bottom) / 2


class Box(BaseModel):
    model_config = ConfigDict(frozen=True)

    x0: float
    top: float
    x1: float
    bottom: float


class PeriodKind(StrEnum):
    FULL_YEAR = "FULL_YEAR"
    STUB = "STUB"
    POINT = "POINT"  # "as at" a date
    UNKNOWN = "UNKNOWN"


class Column(BaseModel):
    model_config = ConfigDict(frozen=True)

    index: int
    edge: float  # median right edge of the numbers in the column
    header: str = ""
    period_end: date | None = None
    kind: PeriodKind = PeriodKind.UNKNOWN


class Flag(BaseModel):
    model_config = ConfigDict(frozen=True)

    code: str  # for example ROW_ARITY_MISMATCH
    detail: str = ""


class Row(BaseModel):
    model_config = ConfigDict(frozen=True)

    label: str
    values: tuple[Decimal | None, ...]  # None is a dash or NIL: NULL, never zero
    raw: tuple[str, ...]
    pdf_page_index: int
    top: float
    bottom: float
    box: Box
    confidence: Decimal
    note_ref: str | None = None
    section_heading: str | None = None
    flags: tuple[Flag, ...] = ()


class Table(BaseModel):
    model_config = ConfigDict(frozen=True)

    pages: tuple[int, ...]
    columns: tuple[Column, ...]
    rows: tuple[Row, ...]
    unit: UnitInfo
    scope: str | None = None  # restated_consolidated, restated_standalone, consolidated, standalone
    flags: tuple[Flag, ...] = ()
    top: float = 0.0
    bottom: float = 0.0
    section: str | None = None
    caption: tuple[str, ...] = ()  # lines above the table, top down (heading, unit line)

    def row(self, label: str) -> Row | None:
        wanted = " ".join(label.lower().split())
        return next((r for r in self.rows if " ".join(r.label.lower().split()) == wanted), None)
