"""T-PAGE / T-OCR: page router, page labels, sections, OCR hooks, stitching (D.1-D.5)."""

from __future__ import annotations

import contextlib
from decimal import Decimal
from pathlib import Path

import pytest
from app.reading.labels import find_toc_pages, footer_candidates, parse_toc, vote_labels
from app.reading.ocr import NullOcr, OcrWord, convert_devanagari_digits, ocr_page
from app.reading.pdf import PageEdges
from app.reading.router import PageClass, PageMetrics, classify_page, metrics_from_text
from app.reading.sections import index_sections, load_chapters
from app.reading.stitch import stitch_tables
from app.reading.table_reader import read_tables
from tests.unit.reading.layout import statement

# ---- page router ---------------------------------------------------------------------------

DIGITAL_TEXT = "Revenue from operations was higher in the year because of new orders. " * 5


@pytest.mark.unit
@pytest.mark.parametrize(
    ("text", "image", "blank", "expected"),
    [
        pytest.param(DIGITAL_TEXT, 0.0, False, PageClass.DIGITAL, id="T-OCR-01-digital"),
        pytest.param("", 0.9, False, PageClass.OCR, id="T-OCR-02-scanned-no-text"),
        pytest.param("ab", 0.8, False, PageClass.OCR, id="T-OCR-03-few-chars-big-image"),
        pytest.param(
            "�" * 20 + DIGITAL_TEXT[:100],
            0.0,
            False,
            PageClass.OCR,
            id="T-OCR-04-replacement-chars",
        ),
        pytest.param(
            "" * 20 + DIGITAL_TEXT[:100],
            0.0,
            False,
            PageClass.OCR,
            id="T-OCR-05-private-use-chars",
        ),
        pytest.param(
            " ".join("a b c d e f g h" * 6),
            0.0,
            False,
            PageClass.OCR,
            id="T-OCR-06-single-letter-words",
        ),
        pytest.param("", 0.0, True, PageClass.BLANK, id="T-OCR-07-blank-page"),
        pytest.param(
            "",
            0.0,
            False,
            PageClass.UNREADABLE,
            id="T-OCR-08-nothing-readable-not-blank",
        ),
        pytest.param("Page 5", 0.0, False, PageClass.DIGITAL, id="T-OCR-09-short-text-no-image"),
    ],
)
def test_page_router_rules(text: str, image: float, blank: bool, expected: PageClass) -> None:
    assert classify_page(metrics_from_text(text, image), is_blank=blank) is expected


@pytest.mark.unit
def test_metrics_report_the_d3_ratios() -> None:
    metrics = metrics_from_text("abc �� x", 0.25)

    assert isinstance(metrics, PageMetrics)
    assert metrics.chars == 8 and metrics.image_area == 0.25
    assert 0.24 < metrics.replacement_or_pua_ratio < 0.26
    assert metrics.single_char_word_ratio == pytest.approx(1 / 3)


# ---- OCR hooks -----------------------------------------------------------------------------


class FakeOcr:
    def __init__(self, words: list[OcrWord]) -> None:
        self.words = words
        self.calls = 0

    def recognise(self, png: bytes, dpi: int) -> list[OcrWord]:
        self.calls += 1
        return self.words


@pytest.mark.unit
def test_devanagari_digits_are_converted() -> None:
    assert convert_devanagari_digits("१२,३४५.६") == "12,345.6"


@pytest.mark.unit
def test_ocr_words_become_points_with_confidence_and_hindi_digits_converted() -> None:
    engine = FakeOcr([OcrWord(text="१२३", x0=72, top=144, x1=144, bottom=160, conf=Decimal("0.9"))])

    result = ocr_page(engine, b"png", dpi=144)

    assert result.page_class is PageClass.OCR and not result.unreadable
    word = result.words[0]
    assert word.text == "123" and (word.x0, word.top, word.x1, word.bottom) == (
        36.0,
        72.0,
        72.0,
        80.0,
    )
    assert word.conf == Decimal("0.9")


@pytest.mark.unit
def test_ocr_that_finds_nothing_on_a_non_blank_page_is_unreadable() -> None:
    result = ocr_page(FakeOcr([]), b"png", dpi=150, is_blank=False)

    assert result.unreadable and result.words == []


@pytest.mark.unit
def test_null_ocr_engine_means_unreadable_never_a_guess() -> None:
    assert NullOcr().recognise(b"x", 150) == []
    assert ocr_page(NullOcr(), b"x", dpi=150).unreadable


@pytest.mark.unit
def test_rapidocr_adapter_is_optional() -> None:
    from app.reading.ocr import OcrUnavailableError, RapidOcrEngine

    with contextlib.suppress(OcrUnavailableError):  # not installed: the clear error is expected
        RapidOcrEngine()


@pytest.mark.unit
def test_low_confidence_ocr_is_marked_unreadable() -> None:
    engine = FakeOcr(
        [OcrWord(text="blurred", x0=10, top=10, x1=80, bottom=30, conf=Decimal("0.20"))]
    )
    result = ocr_page(engine, b"png", dpi=150, is_blank=False)
    assert result.page_class is PageClass.UNREADABLE
    assert result.unreadable is True
    assert result.words == []


@pytest.mark.unit
def test_ocr_without_known_box_stays_in_ocr_text_not_table_cell_words() -> None:
    engine = FakeOcr(
        [
            OcrWord(text="plain", x0=0, top=0, x1=0, bottom=0, conf=Decimal("0.95")),
            OcrWord(text="४५", x0=10, top=10, x1=40, bottom=25, conf=Decimal("0.92")),
        ]
    )
    result = ocr_page(engine, b"png", dpi=150)
    assert result.page_class is PageClass.OCR
    assert result.ocr_text == "plain 45"
    assert [w.text for w in result.words] == ["45"]


@pytest.mark.unit
def test_synthetic_scanned_image_page_routes_to_ocr_and_noise_to_unreadable(
    tmp_path: Path,
) -> None:
    import io

    from app.reading.pdf import PdfFile
    from app.reading.router import classify_page, metrics_from_text
    from PIL import Image, ImageDraw

    pytest.importorskip("rapidocr_onnxruntime")
    from app.reading.ocr import RapidOcrEngine

    img = Image.new("RGB", (600, 200), color="white")
    draw = ImageDraw.Draw(img)
    draw.text((40, 80), "Revenue 1234.50 crore", fill="black")
    pdf_path = tmp_path / "scan.pdf"
    img.save(pdf_path, format="PDF", resolution=150.0)

    with PdfFile(pdf_path) as pdf:
        rendered = pdf.render_png(0, dpi=150)
        area = pdf.image_area_ratio(0)
        text_layer = pdf.page_text(0)

    assert (
        classify_page(metrics_from_text(text_layer, image_area=area), is_blank=False)
        is PageClass.OCR
    )

    ocr_out = ocr_page(RapidOcrEngine(), rendered, dpi=150)
    assert ocr_out.page_class is PageClass.OCR
    assert "1234" in ocr_out.ocr_text or any("1234" in w.text for w in ocr_out.words)

    blank_non_empty = Image.new("RGB", (200, 100), color="white")
    b_buf = io.BytesIO()
    blank_non_empty.save(b_buf, format="PNG")
    bad = ocr_page(RapidOcrEngine(), b_buf.getvalue(), dpi=150, is_blank=False)
    assert bad.page_class is PageClass.UNREADABLE


# ---- printed page labels -------------------------------------------------------------------


def edges(top: str = "", bottom: str = "") -> PageEdges:
    return PageEdges(top=top, bottom=bottom)


@pytest.mark.unit
def test_footer_candidates_accept_numbers_and_roman_only() -> None:
    cands = footer_candidates(
        edges(
            "GENERAL INFORMATION\nRegistered",
            "96\nMathew Cyriac\nii\n(iv)\n12345\n3 of 9",
        )
    )

    assert cands == ["96", "ii", "(iv)"]


TOC_PAGE = (
    "TABLE OF CONTENTS\n"
    + "\n".join(
        f"{title} {'.' * 60} {page}"
        for title, page in [
            ("SECTION I - GENERAL", 1),
            ("DEFINITIONS AND ABBREVIATIONS", 1),
            ("THE OFFER", 84),
            ("GENERAL INFORMATION", 96),
            ("CAPITAL STRUCTURE", 106),
            ("OBJECTS OF THE OFFER", 134),
        ]
    )
    + "\nMANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND \nRESULTS OF OPERATIONS "
    + "." * 40
    + " 405\n"
)


@pytest.mark.unit
def test_toc_pages_and_entries_are_parsed_including_wrapped_titles() -> None:
    assert find_toc_pages(["cover", TOC_PAGE, "body"]) == [1]

    entries = parse_toc([TOC_PAGE])

    assert ("GENERAL INFORMATION", 96) in [(e.title, e.printed_page) for e in entries]
    assert entries[-1].title.startswith(
        "MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS"
    )
    assert entries[-1].printed_page == 405


def synthetic_doc(offset: int = -4, n: int = 30) -> tuple[list[str], list[PageEdges]]:
    """PDF index i prints label i+offset at the bottom; headings sit at the top of their pages."""
    titles = {
        8: "THE OFFER",
        12: "GENERAL INFORMATION",
        16: "CAPITAL STRUCTURE",
        20: "OBJECTS OF THE OFFER",
    }
    texts, page_edges = [], []
    for i in range(n):
        head = titles.get(i, f"body text of page {i}")
        printed = str(i + offset) if i + offset >= 1 else ""
        texts.append(f"{head}\nsome text\n{printed}")
        page_edges.append(edges(head, f"{printed}\nfooter"))
    texts[1] = (
        TOC_PAGE.replace("84", "4").replace("96", "8").replace("106", "12").replace("134", "16")
    )
    return texts, page_edges


@pytest.mark.unit
def test_labels_are_voted_from_the_toc_and_agree_with_footers() -> None:
    texts, page_edges = synthetic_doc()

    result = vote_labels(texts, page_edges)

    assert result.offset == -4 and result.support >= 0.6 and result.trusted
    assert result.labels[12] == "8" and result.labels[29] == "25"


@pytest.mark.unit
def test_page_without_footer_gets_label_from_trusted_offset_else_null() -> None:
    texts, page_edges = synthetic_doc()
    page_edges[14] = edges("body", "")  # footer lost

    trusted = vote_labels(texts, page_edges)
    untrusted = vote_labels(["a", "b"], [edges(), edges()])

    assert trusted.labels[14] == "10"
    assert untrusted.labels == [None, None] and not untrusted.trusted


@pytest.mark.unit
def test_roman_front_matter_keeps_its_roman_label() -> None:
    texts, page_edges = synthetic_doc()
    page_edges[0] = edges("", "ii\nfooter")

    assert vote_labels(texts, page_edges).labels[0] == "ii"


@pytest.mark.unit
def test_wrong_footer_far_from_the_offset_is_ignored() -> None:
    texts, page_edges = synthetic_doc()
    page_edges[14] = edges("body", "999\nfooter")  # a stray number, not a page label

    assert vote_labels(texts, page_edges).labels[14] == "10"


# ---- sections ------------------------------------------------------------------------------


@pytest.mark.unit
def test_chapters_load_from_yaml_with_synonyms() -> None:
    chapters = load_chapters()

    assert len(chapters) >= 28
    by_code = {c.code: c for c in chapters}
    assert "Objects of the Offer" in by_code["OBJECTS_OF_ISSUE"].synonyms


@pytest.mark.unit
def test_sections_start_at_heading_pages_skip_the_toc_and_cover_to_the_next_chapter() -> None:
    texts, _ = synthetic_doc()
    texts[1] += "\nCAPITAL STRUCTURE ........ 12\n"  # the TOC must not start a chapter

    index = index_sections(texts, load_chapters())
    spans = {s.code: (s.start_page, s.end_page) for s in index.spans}

    assert spans["THE_OFFER"] == (8, 11) and spans["GENERAL_INFORMATION"] == (12, 15)
    assert spans["CAPITAL_STRUCTURE"] == (16, 19) and spans["OBJECTS_OF_ISSUE"] == (
        20,
        29,
    )
    assert index.section_of(13) == "GENERAL_INFORMATION" and index.section_of(3) is None


@pytest.mark.unit
def test_a_repeated_running_head_does_not_restart_a_chapter() -> None:
    texts, _ = synthetic_doc()
    texts[14] = "GENERAL INFORMATION\nrunning head again\n"

    spans = {s.code: s for s in index_sections(texts, load_chapters()).spans}

    assert spans["GENERAL_INFORMATION"].end_page == 15


@pytest.mark.unit
def test_heading_must_be_a_whole_line_near_the_top_not_a_mention() -> None:
    texts = ["x"] * 5
    texts[2] = "Intro text\nsee the chapter on CAPITAL STRUCTURE for more\nmore text"
    texts[4] = "page\nline\nline\nline\nline\nCAPITAL STRUCTURE\n"

    assert index_sections(texts, load_chapters()).spans == []


# ---- stitching -----------------------------------------------------------------------------


@pytest.mark.unit
def test_table_split_over_two_pages_is_stitched_and_rows_keep_their_page() -> None:
    first = read_tables(statement(top=560.0), page_index=10, page_width=612, page_height=792)
    second_words = [w for w in statement(top=40.0, with_header=False)]
    second = read_tables(second_words, page_index=11, page_width=612, page_height=792)

    groups = stitch_tables(first + second, page_height=792)

    assert len(groups) == 1 and groups[0].pages == (10, 11)
    assert {r.pdf_page_index for r in groups[0].rows} == {10, 11}
    assert len(groups[0].rows) == len(first[0].rows) + len(second[0].rows)


@pytest.mark.unit
def test_tables_that_do_not_continue_stay_separate() -> None:
    mid_page = read_tables(statement(top=200.0), page_index=10, page_width=612, page_height=792)
    next_page = read_tables(statement(top=40.0), page_index=11, page_width=612, page_height=792)

    assert (
        len(stitch_tables(mid_page + next_page, page_height=792)) == 2
    )  # A not at bottom; B has a new header
    far_page = read_tables(statement(top=560.0), page_index=14, page_width=612, page_height=792)
    assert len(stitch_tables(far_page + next_page, page_height=792)) == 2  # pages not adjacent


@pytest.mark.unit
def test_toc_page_check_rejects_an_earlier_mention_of_a_chapter_title() -> None:
    texts, page_edges = synthetic_doc()
    texts[6] = "GENERAL INFORMATION\na definitions-table row that only looks like a heading\n"
    labels = vote_labels(texts, page_edges).labels

    plain = {s.code: s for s in index_sections(texts, load_chapters()).spans}
    checked = {s.code: s for s in index_sections(texts, load_chapters(), labels).spans}

    assert plain["GENERAL_INFORMATION"].start_page == 6  # first heading wins without the check
    assert (
        checked["GENERAL_INFORMATION"].start_page == 12 and checked["GENERAL_INFORMATION"].verified
    )


@pytest.mark.unit
def test_a_title_wrapped_over_two_lines_is_still_a_heading() -> None:
    texts = ["x"] * 4
    texts[2] = (
        "12\nMANAGEMENT\u2019S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND\n"
        "RESULTS OF OPERATIONS\ntext"
    )

    spans = index_sections(texts, load_chapters()).spans

    assert [s.code for s in spans] == ["MDA"]
