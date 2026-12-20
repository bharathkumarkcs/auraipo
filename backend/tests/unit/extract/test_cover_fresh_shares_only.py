"""Cover fresh-issue share count without a million amount (SYNTHETIC covers)."""

from __future__ import annotations

import pytest
from app.extract.facts import extract_facts

pytestmark = pytest.mark.unit


def _fresh(pages: list[str]) -> list[str]:
    return [f.value for f in extract_facts(pages) if f.key == "issue.fresh_shares"]


@pytest.mark.parametrize(
    "cover",
    [
        "SYNTHETIC LIMITED\nType Fresh Issue Size\nFresh Issue Up to 54,00,000 \n"
        "Equity Shares \naggregating up to ₹ [●] Lakhs",
        "SYNTHETIC LIMITED\nTYPE FRESH ISSUE SIZE\nFresh Issue\nUp to 38,46,000 Equity Shares \n",
    ],
)
def test_wrapped_sme_cover_gives_the_share_count(cover: str) -> None:
    assert _fresh([cover]) in (["5400000"], ["3846000"])


def test_share_count_deep_in_the_document_is_not_taken_as_the_cover() -> None:
    pages = ["SYNTHETIC LIMITED cover without an offer table"] * 12
    pages.append("A past Fresh Issue of 1,00,000 Equity Shares was made in 2019.")
    assert _fresh(pages) == []


def test_upto_written_as_one_word_gives_the_share_count() -> None:
    cover = "SYNTHETIC LIMITED\nFresh Issue Upto 55,00,000 Equity Shares of face value of ₹ 10 each"
    assert _fresh([cover]) == ["5500000"]
