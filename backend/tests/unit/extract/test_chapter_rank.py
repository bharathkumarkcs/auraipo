"""A fact is read first from the chapter that should hold it. SYNTHETIC pages."""

from __future__ import annotations

import pytest
from app.extract.chapter_rank import chapter_penalty
from app.extract.facts import _page_rank
from app.reading.sections import SectionIndex, SectionSpan


def _index() -> SectionIndex:
    return SectionIndex(
        spans=[
            SectionSpan(code="RISK_FACTORS", title="Risk Factors", start_page=5, end_page=19),
            SectionSpan(code="CAPITAL_STRUCTURE", title="Capital Structure", start_page=20,
                        end_page=29),
            SectionSpan(code="OBJECTS_OF_ISSUE", title="Objects", start_page=30, end_page=39),
        ]
    )  # fmt: skip


@pytest.mark.unit
def test_a_page_in_the_expected_chapter_has_no_penalty_and_another_has_one() -> None:
    index = _index()
    assert chapter_penalty("cap.pre_issue_shares", 22, index) == 0
    assert chapter_penalty("cap.pre_issue_shares", 8, index) > 0
    assert chapter_penalty("objects.purpose", 33, index) == 0


@pytest.mark.unit
def test_keys_without_an_expected_chapter_and_documents_without_an_index_are_not_penalised() -> (
    None
):
    assert chapter_penalty("issuer.legal_name", 8, _index()) == 0
    assert chapter_penalty("cap.pre_issue_shares", 8, None) == 0
    assert chapter_penalty("cap.pre_issue_shares", 3, SectionIndex(spans=[])) == 0


@pytest.mark.unit
def test_page_rank_puts_the_chapter_page_first() -> None:
    index = _index()
    risk = _page_rank("cap.pre_issue_shares", 8, "text", index)
    capital = _page_rank("cap.pre_issue_shares", 22, "text", index)
    assert capital < risk
    assert _page_rank("cap.pre_issue_shares", 8, "text") == _page_rank(
        "cap.pre_issue_shares", 22, "text"
    )
