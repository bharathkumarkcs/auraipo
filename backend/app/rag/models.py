"""Typed interface between the PDF reader (fills it later) and the chunker, plus chunk types."""

from __future__ import annotations

from collections.abc import Sequence
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class BlockKind(StrEnum):
    HEADING = "heading"
    PARAGRAPH = "paragraph"


class ChunkKind(StrEnum):
    TEXT = "text"
    TABLE = "table"


class Box(BaseModel):
    """Normalised page box, 0..1 on both axes (layout coordinates, not money)."""

    model_config = ConfigDict(frozen=True)

    x0: float
    y0: float
    x1: float
    y1: float


class Block(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    kind: BlockKind = BlockKind.PARAGRAPH
    box: Box | None = None


class TableInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    table_id: str
    rows: Sequence[Sequence[str | None]]
    header_rows: int | None = None  # None: detected from the rows
    after_block: int | None = None  # reading position; None means after the page's blocks
    box: Box | None = None


class PageInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    pdf_page_index: int  # 1-based position in the PDF
    printed_page: str | None = None
    blocks: Sequence[Block] = ()
    tables: Sequence[TableInput] = ()


class DocumentInput(BaseModel):
    model_config = ConfigDict(frozen=True)

    document_id: str
    doc_type: str = ""
    pages: Sequence[PageInput] = ()


class Chunk(BaseModel):
    """A retrievable piece of evidence. Candidate evidence only; never a value (Playbook 5.1)."""

    model_config = ConfigDict(frozen=True)

    chunk_id: str
    document_id: str
    pdf_page_index: int
    page_end: int
    printed_page: str | None
    section: str  # canonical code, for example RESTATED_FINANCIALS
    chapter: str  # heading text as printed
    kind: ChunkKind
    text: str
    token_count: int
    box_range: tuple[Box, Box] | None = None
    table_id: str | None = None
    part: int = 1
    parts: int = 1
    meta: dict[str, str] = Field(default_factory=dict)

    def covers_page(self, page: int) -> bool:
        return self.pdf_page_index <= page <= self.page_end


class Hit(BaseModel):
    model_config = ConfigDict(frozen=True)

    chunk: Chunk
    score: float
    vector_score: float
    bm25_score: float
    rank: int
