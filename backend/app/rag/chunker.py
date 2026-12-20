"""Section-aware, page-anchored chunker (Playbook 5.2).

Rules: a chunk never crosses a chapter; text chunks are about 400 to 700 tokens with a 60-token
overlap taken from whole trailing sentences; a sentence is never split unless it exceeds the
limit and contains no digit; a table is never split inside a row and repeats its header when
split.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field

from app.rag.models import (
    Block,
    BlockKind,
    Box,
    Chunk,
    ChunkKind,
    DocumentInput,
    PageInput,
    TableInput,
)
from app.rag.sections import UNKNOWN_SECTION, canonical_section
from app.rag.tokens import count_tokens, has_number, split_sentences

_NUMERIC_CELL = re.compile(r"^[\s(\-−]*[\d][\d,]*(\.\d+)?[\s)%]*$")
MAX_HEADER_ROWS = 3


@dataclass(frozen=True)
class ChunkerConfig:
    target_min: int = 400
    target_max: int = 700
    overlap: int = 60


@dataclass
class _Piece:
    text: str
    tokens: int
    page: int
    printed: str | None
    box: Box | None
    overlap: bool = False


@dataclass
class _State:
    doc_id: str
    cfg: ChunkerConfig
    chapter: str = ""
    section: str = UNKNOWN_SECTION
    buffer: list[_Piece] = field(default_factory=list)
    chunks: list[Chunk] = field(default_factory=list)
    counter: int = 0

    def next_id(self, page: int, kind: ChunkKind) -> str:
        self.counter += 1
        return f"{self.doc_id}:p{page}:{kind.value[0]}{self.counter}"


def chunk_document(doc: DocumentInput, cfg: ChunkerConfig | None = None) -> list[Chunk]:
    state = _State(doc.document_id, cfg or ChunkerConfig())
    for page in doc.pages:
        _process_page(state, page)
    _flush(state, carry_overlap=False)
    return state.chunks


def _process_page(state: _State, page: PageInput) -> None:
    tables = sorted(
        page.tables,
        key=lambda t: len(page.blocks) if t.after_block is None else t.after_block,
    )
    pending = list(tables)
    for index, block in enumerate(page.blocks):
        while pending and (pending[0].after_block is not None and pending[0].after_block <= index):
            _emit_table(state, page, pending.pop(0))
        _process_block(state, page, block)
    for table in pending:
        _emit_table(state, page, table)


def _process_block(state: _State, page: PageInput, block: Block) -> None:
    text = block.text.strip()
    if not text:
        return
    if block.kind is BlockKind.HEADING:
        code = canonical_section(text)
        if code is not None:  # a chapter start: nothing may cross it
            _flush(state, carry_overlap=False)
            state.chapter, state.section = text, code
        elif sum(p.tokens for p in state.buffer if not p.overlap) >= state.cfg.target_min:
            _flush(state, carry_overlap=True)  # split on headings once the chunk is big enough
    for sentence_group in _paragraph_pieces(text, state.cfg):
        piece = _Piece(
            sentence_group,
            count_tokens(sentence_group),
            page.pdf_page_index,
            page.printed_page,
            block.box,
        )
        _add_piece(state, piece)


def _paragraph_pieces(text: str, cfg: ChunkerConfig) -> list[str]:
    if count_tokens(text) <= cfg.target_max:
        return [text]
    pieces: list[str] = []
    for sentence in split_sentences(text):
        if count_tokens(sentence) <= cfg.target_max or has_number(sentence):
            pieces.append(sentence)  # a sentence with a number stays whole
        else:
            pieces.extend(_split_words(sentence, cfg.target_max))
    return pieces


def _split_words(sentence: str, limit: int) -> list[str]:
    words, parts, current = sentence.split(), [], []
    for word in words:
        current.append(word)
        if count_tokens(" ".join(current)) >= limit:
            parts.append(" ".join(current))
            current = []
    if current:
        parts.append(" ".join(current))
    return parts


def _add_piece(state: _State, piece: _Piece) -> None:
    used = sum(p.tokens for p in state.buffer)
    # a lone heading stays with an oversized sentence rather than becoming its own chunk
    lone_heading = used < state.cfg.overlap and piece.tokens > state.cfg.target_max
    over_budget = used + piece.tokens > state.cfg.target_max and not lone_heading
    if over_budget and any(not p.overlap for p in state.buffer):
        _flush(state, carry_overlap=True)
    state.buffer.append(piece)


def _flush(state: _State, carry_overlap: bool) -> None:
    fresh = [p for p in state.buffer if not p.overlap]
    if not fresh:
        state.buffer = []
        return
    pieces = state.buffer
    first = pieces[0]
    text = "\n".join(p.text for p in pieces)
    boxes = [p.box for p in pieces if p.box is not None]
    state.chunks.append(
        Chunk(
            chunk_id=state.next_id(first.page, ChunkKind.TEXT),
            document_id=state.doc_id,
            pdf_page_index=first.page,
            page_end=max(p.page for p in pieces),
            printed_page=first.printed,
            section=state.section,
            chapter=state.chapter,
            kind=ChunkKind.TEXT,
            text=text,
            token_count=count_tokens(text),
            box_range=(boxes[0], boxes[-1]) if boxes else None,
        )
    )
    state.buffer = _overlap_tail(fresh[-1], state.cfg) if carry_overlap else []


def _overlap_tail(last: _Piece, cfg: ChunkerConfig) -> list[_Piece]:
    """Whole trailing sentences of the last piece, at most `overlap` tokens."""
    kept: list[str] = []
    used = 0
    for sentence in reversed(split_sentences(last.text)):
        size = count_tokens(sentence)
        if used + size > cfg.overlap:
            break
        kept.insert(0, sentence)
        used += size
    if not kept:
        return []
    text = " ".join(kept)
    return [_Piece(text, used, last.page, last.printed, last.box, overlap=True)]


# -- tables ---------------------------------------------------------------------------------
def detect_header_rows(rows: list[list[str]]) -> int:
    """Leading rows whose first cell is empty or non-numeric and that hold no row label + number."""
    count = 0
    for row in rows[:MAX_HEADER_ROWS]:
        first = row[0].strip() if row else ""
        label_with_numbers = bool(first) and any(_NUMERIC_CELL.match(c) for c in row[1:] if c)
        if label_with_numbers:
            break
        count += 1
    return min(count, max(len(rows) - 1, 0))


def _clean_rows(table: TableInput) -> list[list[str]]:
    cleaned = [[(c or "").strip() for c in row] for row in table.rows]
    return [row for row in cleaned if any(row)]


def _row_text(row: list[str]) -> str:
    return " | ".join(cell for cell in row if cell)


def _emit_table(state: _State, page: PageInput, table: TableInput) -> None:
    rows = _clean_rows(table)
    if not rows:
        return
    _flush(state, carry_overlap=False)  # a table never shares a chunk with text
    n_header = table.header_rows if table.header_rows is not None else detect_header_rows(rows)
    header, body = rows[:n_header], rows[n_header:]
    head_lines = [_row_text(r) for r in header]
    body_lines = [_row_text(r) for r in body]
    groups = _group_rows(head_lines, body_lines, state.cfg.target_max)
    box = (table.box, table.box) if table.box else None
    for part, lines in enumerate(groups, start=1):
        text = "\n".join(head_lines + lines)
        state.chunks.append(
            Chunk(
                chunk_id=state.next_id(page.pdf_page_index, ChunkKind.TABLE),
                document_id=state.doc_id,
                pdf_page_index=page.pdf_page_index,
                page_end=page.pdf_page_index,
                printed_page=page.printed_page,
                section=state.section,
                chapter=state.chapter,
                kind=ChunkKind.TABLE,
                text=text,
                token_count=count_tokens(text),
                box_range=box,
                table_id=table.table_id,
                part=part,
                parts=len(groups),
            )
        )


def _group_rows(head: list[str], body: list[str], limit: int) -> list[list[str]]:
    """Group whole rows so that header + group fits `limit`; a single huge row stays whole."""
    head_tokens = sum(count_tokens(h) for h in head)
    groups: list[list[str]] = []
    current: list[str] = []
    used = head_tokens
    for line in body or [""]:
        size = count_tokens(line)
        if current and used + size > limit:
            groups.append(current)
            current, used = [], head_tokens
        current.append(line)
        used += size
    if current:
        groups.append(current)
    return [[ln for ln in g if ln] for g in groups]
