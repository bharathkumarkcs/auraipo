"""Named peer P/E from the positional table (synthetic words only; no real company names)."""

from __future__ import annotations

import pytest
from app.extract.facts_peers import peer_pe_facts
from app.reading.types import Word


def w(text: str, x0: float, top: float) -> Word:
    return Word(text=text, x0=x0, x1=x0 + 6.0 * len(text), top=top, bottom=top + 8.0)


def _header() -> list[Word]:
    return [
        w("Name", 40, 100), w("of", 70, 100), w("the", 85, 100), w("Company", 105, 100),
        w("Basis", 200, 100), w("Price", 260, 100), w("P/E", 320, 100), w("EPS", 380, 100),
    ]  # fmt: skip


def _row(name_lines: list[str], numbers: list[str], top: float) -> list[Word]:
    """Name wrapped on lines above; the figures sit on the last line (bottom-aligned)."""
    words: list[Word] = []
    for i, line in enumerate(name_lines[:-1]):
        words.append(w(line, 40, top - 10 * (len(name_lines) - 1 - i)))
    words.append(w(name_lines[-1], 40, top))
    for x, cell in zip((200, 260, 320, 380), numbers, strict=True):
        words.append(w(cell, x, top))
    return words


def test_reads_wrapped_names_and_pe_column() -> None:
    words = [
        *_header(),
        *_row(
            ["Alpha Widgets", "Limited"],
            ["Consolidated", "100.00", "45.70", "2.1"],
            140,
        ),
        *_row(["Beta Works Ltd"], ["Standalone", "250.00", "81.62", "3.0"], 170),
    ]
    got = {f.key: f.value for f in peer_pe_facts(words, 7)}
    assert got == {
        "peer.alpha_widgets_limited.pe": "45.70",
        "peer.beta_works_ltd.pe": "81.62",
    }


def test_not_applicable_skipped_and_blank_is_not_disclosed() -> None:
    words = [
        *_header(),
        *_row(["Our Company"], ["Consolidated", "NA", "NA", "2.1"], 140),
        *_row(["Gamma Co"], ["Standalone", "[●]", "[●]", "3.0"], 170),
        *_row(["Delta Co"], ["Standalone", "10.00", "12.50", "3.0"], 200),
    ]
    facts = {f.key: f for f in peer_pe_facts(words, 0)}
    assert "peer.our_company.pe" not in facts
    assert facts["peer.gamma_co.pe"].status == "NOT_DISCLOSED"
    assert facts["peer.gamma_co.pe"].value is None
    assert facts["peer.delta_co.pe"].value == "12.50"
    assert facts["peer.delta_co.pe"].page_index == 0


def test_footer_text_below_table_is_not_a_name() -> None:
    words = [
        *_header(),
        *_row(["Alpha Co"], ["Consolidated", "100.00", "45.70", "2.1"], 140),
        *_row(["Beta Co"], ["Consolidated", "100.00", "55.70", "2.1"], 170),
        w("Source:", 40, 200), w("Company", 90, 200), w("filings", 150, 200),
    ]  # fmt: skip
    got = {f.key for f in peer_pe_facts(words, 0)}
    assert got == {"peer.alpha_co.pe", "peer.beta_co.pe"}


def test_summary_rows_and_unrelated_pe_page_give_nothing() -> None:
    summary = [
        w("Particulars", 40, 100), w("P/E", 200, 100), w("Ratio", 230, 100),
        w("Lowest", 40, 120), w("45.70", 200, 120),
        w("Average", 40, 140), w("81.62", 200, 140),
        w("Highest", 40, 160), w("117.74", 200, 160),
    ]  # fmt: skip
    assert peer_pe_facts(summary, 0) == []


@pytest.mark.parametrize("words", [[], [w("P/E", 100, 10)]])
def test_degenerate_input_gives_nothing(words: list[Word]) -> None:
    assert peer_pe_facts(words, 0) == []


def test_extract_facts_uses_positioned_words_only_when_given() -> None:
    from app.extract.facts import extract_facts

    words = [
        *_header(),
        *_row(["Alpha Co"], ["Consolidated", "100.00", "45.70", "2.1"], 140),
        *_row(["Beta Co"], ["Consolidated", "100.00", "55.70", "2.1"], 170),
    ]
    pages = ["Comparison with listed industry peers P/E Name of the Company"]
    assert not [f for f in extract_facts(pages) if f.key.startswith("peer.")]
    got = {f.key: f.value for f in extract_facts(pages, lambda _i: words)}
    assert got["peer.alpha_co.pe"] == "45.70"
