"""Policy clause locator: LOCATED, AMBIGUOUS, NOT_FOUND, TEXT_NOT_LOADED (SYNTHETIC text)."""

from __future__ import annotations

from pathlib import Path

import pytest
from app.policy.clause_check import (
    AMBIGUOUS,
    LOCATED,
    NOT_FOUND,
    TEXT_NOT_LOADED,
    check_sources,
    load_report_statuses,
    locate_quote,
    quote_review_fields,
    reported_quote_fields,
)

pytestmark = pytest.mark.unit
TEXT = (
    "Regulation 9. The cap on the price band shall be less than or equal to one hundred and "
    "twenty\n"
    "per cent. of the floor price. Regulation 12. A holder may keep up to ten per cent. of "
    "shares.\n"
    "Regulation 15. A holder may keep up to ten per cent. of shares."
)


def test_a_quote_present_once_is_located_even_across_a_line_break() -> None:
    quote = (
        "The cap on the price band shall be less than or equal to one hundred and twenty "
        "per cent. of the floor price."
    )
    assert locate_quote(quote, TEXT) == (LOCATED, 1)


def test_a_quote_present_twice_is_ambiguous() -> None:
    assert locate_quote("A holder may keep up to ten per cent. of shares.", TEXT) == (
        AMBIGUOUS,
        2,
    )


def test_a_changed_word_is_not_found() -> None:
    assert (
        locate_quote(
            "The cap on the price band shall be less than one hundred and twenty per cent.",
            TEXT,
        )[0]
        == NOT_FOUND
    )


def test_case_curly_quotes_and_dashes_are_ignored_but_words_are_not() -> None:
    assert locate_quote("THE CAP ON THE PRICE BAND SHALL BE", TEXT)[0] == LOCATED
    assert locate_quote("it’s", "It's here")[0] == LOCATED


def test_an_ellipsis_in_the_quote_skips_words_but_keeps_the_order() -> None:
    assert locate_quote("The cap on the price band ... of the floor price.", TEXT)[0] == LOCATED
    assert locate_quote("of the floor price. ... The cap on the price band", TEXT)[0] == NOT_FOUND


def test_sources_without_a_loaded_text_are_reported_as_such_not_as_found() -> None:
    sources = {
        "PUB.A": {"document": "DOC1", "quote": "cap on the price band"},
        "PUB.B": {"document": "DOC2", "quote": "anything"},
        "PUB.C": {"document": "DOC1", "quote": "not in the text at all"},
    }
    got = {c.source_id: c.status for c in check_sources(sources, {"DOC1": TEXT})}
    assert got == {"PUB.A": LOCATED, "PUB.B": TEXT_NOT_LOADED, "PUB.C": NOT_FOUND}


def test_quote_review_fields_flag_unverified_quotes_for_a_person() -> None:
    checks = check_sources(
        {
            "PUB.A": {"document": "DOC", "quote": "cap on the price band"},
            "PUB.B": {
                "document": "DOC",
                "quote": "A holder may keep up to ten per cent. of shares.",
            },
            "PUB.C": {"document": "DOC", "quote": "absent clause"},
        },
        {"DOC": TEXT},
    )
    fields = quote_review_fields(checks)
    assert fields["PUB.A"] == {
        "quote_status": "LOCATED",
        "quote_needs_person": False,
        "quote_review_message": "",
    }
    assert fields["PUB.B"]["quote_review_message"] == "quote needs a person to check"
    assert fields["PUB.C"]["quote_needs_person"] is True


def test_report_snapshot_statuses_are_parsed_without_quote_text(tmp_path: Path) -> None:
    report = tmp_path / "quote-report.md"
    report.write_text(
        "| Source | Clause | Status |\n|---|---|---|\n"
        "| PUB.A | SYNTHETIC clause | NOT_FOUND |\n"
        "| PUB.B | SYNTHETIC clause | LOCATED |\n",
        encoding="utf-8",
    )
    assert load_report_statuses(report) == {"PUB.A": "NOT_FOUND", "PUB.B": "LOCATED"}
    fields = reported_quote_fields(["PUB.A", "PUB.B", "PUB.C"], report)
    assert fields["PUB.A"]["quote_needs_person"] is True
    assert fields["PUB.B"]["quote_needs_person"] is False
    assert fields["PUB.C"]["quote_status"] == TEXT_NOT_LOADED


def test_strip_amendment_footnotes_removes_inline_markers() -> None:
    import sys

    root = Path(__file__).resolve().parents[4]
    if str(root) not in sys.path:
        sys.path.insert(0, str(root))
    from tools.check_policy_quotes import strip_amendment_footnotes

    raw = (
        "The minimum application size shall be 489[two lots] per application490[:] "
        "491[Provided that the minimum application size shall be above ₹2 lakhs.]"
    )
    cleaned = strip_amendment_footnotes(raw)
    assert (
        locate_quote(
            "The minimum application size shall be two lots per application: "
            "Provided that the minimum application size shall be above ₹2 lakhs.",
            cleaned,
        )[0]
        == LOCATED
    )
