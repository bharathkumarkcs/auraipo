"""P2.3 to P2.5 on the real Tonbo RHP: router, printed labels, sections. Skips if the PDF is absent.

Not hand-checked: label agreement is measured against the printed footer numbers themselves and the
table of contents, which is a proxy for AC-RD-1 ("50 hand-checked pages"), not the gate itself.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from app.reading.labels import LabelResult, footer_candidates, vote_labels
from app.reading.pdf import PageEdges, PdfFile
from app.reading.router import PageClass, classify_page, metrics_from_text
from app.reading.sections import index_sections, load_chapters

PDF = (
    Path(__file__).resolve().parents[4] / "samples" / "tonbo_imaging" / "Tonbo_RHP_2026-10_BSE.pdf"
)
DocData = tuple[list[str], list[PageEdges], LabelResult, list[PageClass]]
pytestmark = pytest.mark.skipif(not PDF.is_file(), reason="Tonbo RHP not present")
EXPECTED_STARTS = {  # contents-page numbers from the RHP's own table of contents
    "THE_OFFER": 84,
    "SUMMARY_FINANCIAL_INFO": 86,
    "GENERAL_INFORMATION": 96,
    "CAPITAL_STRUCTURE": 106,
    "OBJECTS_OF_ISSUE": 134,
    "BASIS_FOR_PRICE": 138,
    "TAX_BENEFITS": 153,
    "INDUSTRY_OVERVIEW": 160,
    "OUR_BUSINESS": 245,
    "REGULATIONS": 282,
    "HISTORY": 290,
    "MANAGEMENT": 300,
    "PROMOTERS": 318,
    "DIVIDEND_POLICY": 321,
    "RESTATED_FINANCIALS": 322,
    "MDA": 405,
    "INDEBTEDNESS": 445,
    "LITIGATION": 447,
    "APPROVALS": 453,
    "TERMS_OF_OFFER": 471,
    "OFFER_STRUCTURE": 478,
    "OFFER_PROCEDURE": 483,
}


@pytest.fixture(scope="module")
def doc() -> DocData:
    with PdfFile(PDF) as pdf:
        texts = pdf.all_text()
        edges = [pdf.edges(i) for i in range(len(pdf))]
        classes = [
            classify_page(metrics_from_text(texts[i], pdf.image_area_ratio(i)))
            for i in range(len(pdf))
        ]
    labels = vote_labels(texts, edges)
    return texts, edges, labels, classes


@pytest.mark.unit
def test_labels_are_trusted_and_agree_with_every_footer(doc: DocData) -> None:
    _, edges, labels, _ = doc

    assert labels.trusted and labels.offset == -4 and labels.support >= 0.9
    checked = disagree = 0
    for index, edge in enumerate(edges):
        arabic = [int(c) for c in footer_candidates(edge) if c.isdigit()]
        if arabic and labels.labels[index]:
            checked += 1
            disagree += int(labels.labels[index] not in {str(n) for n in arabic})
    assert checked > 500 and disagree == 0
    assert labels.labels[93] == "89" and labels.labels[333] == "329"
    assert sum(1 for label in labels.labels if label is None) <= 10  # cover and front matter only


@pytest.mark.unit
def test_every_tonbo_chapter_in_the_contents_is_found_on_its_printed_page(
    doc: DocData,
) -> None:
    texts, _, labels, _ = doc

    spans = {s.code: s for s in index_sections(texts, load_chapters(), labels.labels).spans}

    missing = set(EXPECTED_STARTS) - set(spans)
    assert not missing, missing
    wrong = {
        c: (labels.labels[spans[c].start_page], p)
        for c, p in EXPECTED_STARTS.items()
        if labels.labels[spans[c].start_page] != str(p)
    }
    assert not wrong, wrong
    assert all(spans[c].verified for c in EXPECTED_STARTS)
    ordered = sorted(spans.values(), key=lambda s: s.start_page)
    assert all(a.end_page + 1 == b.start_page for a, b in zip(ordered, ordered[1:], strict=False))


@pytest.mark.unit
def test_router_calls_every_page_of_the_digital_rhp_digital(doc: DocData) -> None:
    _, _, _, classes = doc

    assert set(classes) == {PageClass.DIGITAL}
