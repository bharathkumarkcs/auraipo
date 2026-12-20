"""P8.9 chunker: chapters, size, overlap, tables, numeric sentences, anchors."""

from __future__ import annotations

import pytest
from app.rag.chunker import ChunkerConfig, chunk_document, detect_header_rows
from app.rag.models import (
    Block,
    BlockKind,
    Box,
    ChunkKind,
    DocumentInput,
    PageInput,
    TableInput,
)
from app.rag.sections import canonical_section, is_chapter_title
from app.rag.tokens import count_tokens, split_sentences

SMALL = ChunkerConfig(target_min=40, target_max=80, overlap=15)


def para(n: int, tag: str = "alpha") -> str:
    """n short sentences, no digits."""
    return " ".join(
        f"The {tag} sentence number is {'x' * (i % 3 + 1)} and stands alone." for i in range(n)
    )


def doc(*pages: PageInput) -> DocumentInput:
    return DocumentInput(document_id="d1", pages=list(pages))


def heading(text: str) -> Block:
    return Block(text=text, kind=BlockKind.HEADING)


@pytest.mark.unit
def test_chunk_never_crosses_a_chapter_boundary() -> None:
    page1 = PageInput(pdf_page_index=1, blocks=[heading("OUR BUSINESS"), Block(text=para(2))])
    page2 = PageInput(
        pdf_page_index=2, blocks=[heading("RISK FACTORS"), Block(text=para(2, "beta"))]
    )

    chunks = chunk_document(doc(page1, page2), SMALL)

    assert [c.section for c in chunks] == ["OUR_BUSINESS", "RISK_FACTORS"]
    assert "alpha" in chunks[0].text and "beta" not in chunks[0].text
    assert chunks[1].chapter == "RISK FACTORS"


@pytest.mark.unit
def test_subheading_does_not_start_a_new_section() -> None:
    page = PageInput(
        pdf_page_index=1,
        blocks=[heading("OUR BUSINESS"), heading("C-101,"), Block(text=para(1))],
    )

    chunks = chunk_document(doc(page), SMALL)

    assert len(chunks) == 1 and chunks[0].section == "OUR_BUSINESS"


@pytest.mark.unit
def test_text_chunks_respect_the_size_limit_and_overlap_is_whole_sentences() -> None:
    page = PageInput(
        pdf_page_index=1,
        blocks=[heading("OUR BUSINESS")] + [Block(text=para(3, f"p{i}")) for i in range(8)],
    )

    chunks = [c for c in chunk_document(doc(page), SMALL) if c.kind is ChunkKind.TEXT]

    assert len(chunks) > 2
    assert all(c.token_count <= SMALL.target_max + SMALL.overlap for c in chunks)
    tail = split_sentences(chunks[0].text)[-1]
    assert chunks[1].text.startswith(tail)  # overlap carries the last whole sentence
    assert count_tokens(tail) <= SMALL.overlap


@pytest.mark.unit
def test_sentence_with_a_number_is_never_split_even_when_oversized() -> None:
    long_numeric = "Revenue was 362.65 crore " + "and the board noted growth " * 30 + "in the year."
    page = PageInput(pdf_page_index=1, blocks=[heading("OUR BUSINESS"), Block(text=long_numeric)])

    chunks = chunk_document(doc(page), SMALL)

    assert count_tokens(long_numeric) > SMALL.target_max
    assert len(chunks) == 1 and long_numeric in chunks[0].text


@pytest.mark.unit
def test_oversized_sentence_without_a_number_is_split_by_words() -> None:
    long_plain = "The board " + "noted continued growth " * 40 + "this year."
    page = PageInput(pdf_page_index=1, blocks=[heading("OUR BUSINESS"), Block(text=long_plain)])

    chunks = chunk_document(doc(page), SMALL)

    assert len(chunks) > 1


@pytest.mark.unit
def test_abbreviations_do_not_end_sentences() -> None:
    assert split_sentences("Paid Rs. 362.65 crore to Mr. Rao of Acme Pvt. Ltd. today. Next.") == [
        "Paid Rs. 362.65 crore to Mr. Rao of Acme Pvt. Ltd. today.",
        "Next.",
    ]


@pytest.mark.unit
def test_table_fitting_the_budget_is_one_chunk_with_no_text_mixed_in() -> None:
    rows = [
        ["Particulars", "FY26", "FY25"],
        ["Revenue from operations", "362.65", "298.10"],
    ]
    page = PageInput(
        pdf_page_index=5,
        printed_page="4",
        blocks=[heading("RESTATED FINANCIAL INFORMATION"), Block(text=para(1))],
        tables=[TableInput(table_id="t1", rows=rows, box=Box(x0=0.1, y0=0.2, x1=0.9, y1=0.5))],
    )

    chunks = chunk_document(doc(page), SMALL)
    table = [c for c in chunks if c.kind is ChunkKind.TABLE]

    assert len(table) == 1 and table[0].table_id == "t1"
    assert "Revenue from operations | 362.65 | 298.10" in table[0].text
    assert table[0].section == "RESTATED_FINANCIALS" and table[0].printed_page == "4"
    assert table[0].box_range is not None
    assert "alpha" not in table[0].text


@pytest.mark.unit
def test_big_table_splits_between_rows_and_repeats_the_header() -> None:
    header = ["Particulars", "FY26", "FY25"]
    body = [[f"Line item {i}", f"{i}.50", f"{i}.25"] for i in range(40)]
    page = PageInput(
        pdf_page_index=9,
        blocks=[heading("RESTATED FINANCIAL INFORMATION")],
        tables=[TableInput(table_id="big", rows=[header, *body])],
    )

    parts = [c for c in chunk_document(doc(page), SMALL) if c.kind is ChunkKind.TABLE]

    assert len(parts) > 1 and all(p.parts == len(parts) for p in parts)
    assert all(p.text.splitlines()[0] == "Particulars | FY26 | FY25" for p in parts)
    rebuilt = [ln for p in parts for ln in p.text.splitlines()[1:]]
    assert rebuilt == [
        f"Line item {i} | {i}.50 | {i}.25" for i in range(40)
    ]  # no row split, none lost
    assert all(p.token_count <= SMALL.target_max for p in parts)


@pytest.mark.unit
def test_header_detection_stops_at_the_first_labelled_numeric_row() -> None:
    rows = [
        ["", "", "As at or for the year ended"],
        ["", "March 31, 2025", "March 31, 2024"],
        ["Customer Franchise", "19.2", "15.8"],
        ["Branches", "1,771", "1,682"],
    ]

    assert detect_header_rows(rows) == 2


@pytest.mark.unit
def test_every_chunk_keeps_its_page_anchor_and_ids_are_unique() -> None:
    pages = [
        PageInput(
            pdf_page_index=i,
            printed_page=str(i - 2),
            blocks=[heading("OUR BUSINESS") if i == 3 else Block(text=para(2, f"q{i}"))],
        )
        for i in range(3, 9)
    ]

    chunks = chunk_document(doc(*pages), SMALL)

    assert len({c.chunk_id for c in chunks}) == len(chunks)
    assert all(
        c.document_id == "d1" and c.pdf_page_index >= 3 and c.page_end >= c.pdf_page_index
        for c in chunks
    )
    assert chunks[0].covers_page(chunks[0].pdf_page_index)


@pytest.mark.unit
def test_empty_blocks_and_empty_tables_produce_nothing() -> None:
    page = PageInput(
        pdf_page_index=1,
        blocks=[Block(text="  ")],
        tables=[TableInput(table_id="e", rows=[[None, ""], [" ", None]])],
    )

    assert chunk_document(doc(page), SMALL) == []


@pytest.mark.unit
@pytest.mark.parametrize(
    ("title", "code"),
    [
        ("RESTATED CONSOLIDATED FINANCIAL INFORMATION", "RESTATED_FINANCIALS"),
        (
            "SUMMARY OF RESTATED CONSOLIDATED FINANCIAL INFORMATION",
            "SUMMARY_FINANCIAL_INFO",
        ),
        ("Objects of the Offer", "OBJECTS_OF_ISSUE"),
        ("INTERNAL RISK FACTORS", "RISK_FACTORS"),
        ("Management’s Discussion and Analysis", "MDA"),
        ("OUTSTANDING LITIGATION AND MATERIAL DEVELOPMENTS", "LITIGATION"),
    ],
)
def test_chapter_titles_map_to_canonical_sections(title: str, code: str) -> None:
    assert canonical_section(title) == code and is_chapter_title(title)


@pytest.mark.unit
@pytest.mark.parametrize(
    "title",
    [
        "TOTAL ASSETS",
        "RESTATED CONSOLIDATED STATEMENT OF PROFIT AND LOSS",
        "C-101,",
        "",
    ],
)
def test_statements_and_noise_are_not_chapters(title: str) -> None:
    assert canonical_section(title) is None
