"""Task 1.6: the facts scorer matches a short gold peer name to the printed peer name.

The peer P/E rule reads each peer by the name printed in the table. A gold row carries a short
form of the name. The scorer treats the gold name as matching when it is a whole-word prefix of
exactly one printed name; two candidates, or a partial word, never match. Synthetic names only.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, cast

import pytest
from app.extract.facts_common import Fact

ROOT = Path(__file__).resolve().parents[4]
sys.path.insert(0, str(ROOT / "eval" / "extract"))
import score_facts as sf  # noqa: E402

pytestmark = pytest.mark.unit


def _row(key: str, value: str) -> dict[str, str]:
    return {
        "id": "ROW",
        "key": key,
        "value": value,
        "period": "",
        "pdf_page_index0": "7",
    }


def _score(rows: list[dict[str, str]], facts: list[Fact]) -> dict[str, Any]:
    return cast(dict[str, Any], sf.evaluate_rows(rows, facts, key_map={}))


def test_a_short_peer_name_matches_the_full_printed_name() -> None:
    facts = [Fact("peer.zeta_works_limited.pe", "12.50", 7, "Zeta Works Limited 12.50")]
    report = _score([_row("peer.zeta_works.pe", "12.50")], facts)
    assert report["hits"] == 1 and report["misses"] == []


def test_a_wrong_value_for_the_matched_peer_is_a_value_miss_not_a_missing_rule() -> None:
    facts = [Fact("peer.zeta_works_limited.pe", "12.50", 7, "Zeta Works Limited 12.50")]
    report = _score([_row("peer.zeta_works.pe", "99.99")], facts)
    assert [m["reason"] for m in report["misses"]] == ["VALUE_DIFFERS"]


def test_a_peer_absent_from_the_extraction_is_a_subject_miss() -> None:
    report = _score([_row("peer.eta_labs.pe", "5.00")], [])
    assert [m["reason"] for m in report["misses"]] == ["SUBJECT_NOT_FOUND"]


def test_a_partial_word_does_not_match() -> None:
    facts = [Fact("peer.zeta_workshop_limited.pe", "12.50", 7, "Zeta Workshop 12.50")]
    report = _score([_row("peer.zeta_works.pe", "12.50")], facts)
    assert report["hits"] == 0


def test_two_printed_names_with_the_same_prefix_never_match() -> None:
    facts = [
        Fact("peer.zeta_works_limited.pe", "12.50", 7, "Zeta Works Limited 12.50"),
        Fact(
            "peer.zeta_works_india_limited.pe",
            "12.50",
            7,
            "Zeta Works India Limited 12.50",
        ),
    ]
    report = _score([_row("peer.zeta_works.pe", "12.50")], facts)
    assert report["hits"] == 0


def test_an_exact_peer_key_still_matches() -> None:
    facts = [Fact("peer.zeta_works.pe", "12.50", 7, "Zeta Works 12.50")]
    assert _score([_row("peer.zeta_works.pe", "12.50")], facts)["hits"] == 1


def _holding(subject: str, value: str = "659700") -> Fact:
    return Fact(f"holding.pre_offer_shares[{subject}]", value, 7, f"{subject} {value}")


def test_a_gold_subject_with_a_trailing_parenthesis_matches_the_printed_name() -> None:
    report = _score(
        [_row("holding.pre_offer_shares[Acme Advisory LLP (Promoter Group)]", "659700")],
        [_holding("Acme Advisory LLP")],
    )
    assert report["hits"] == 1


def test_a_gold_subject_alias_in_parenthesis_matches_the_short_printed_name() -> None:
    facts = [
        _holding("Orbit Holdings Private Limited", "1"),
        _holding("Orbit India", "4998100"),
    ]
    report = _score(
        [
            _row(
                "holding.pre_offer_shares[Orbit Holdings Private Limited (Orbit India)]",
                "4998100",
            )
        ],
        facts,
    )
    assert report["hits"] == 1


def test_punctuation_in_a_total_label_is_ignored() -> None:
    report = _score(
        [_row("holding.pre_offer_shares[Total A+B+C+D]", "32422600")],
        [_holding("Total (A+B+C+D)", "32422600")],
    )
    assert report["hits"] == 1


def test_two_printed_subjects_that_both_match_never_resolve() -> None:
    facts = [_holding("Acme Advisory"), _holding("Acme-Advisory")]
    report = _score([_row("holding.pre_offer_shares[Acme Advisory (Group)]", "659700")], facts)
    assert report["hits"] == 0
