"""Scoring candidates against verified answers: value, period and page must all match."""

from __future__ import annotations

import importlib.util
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.reading.pipeline import ExtractedCandidate

pytestmark = pytest.mark.unit
ROOT = Path(__file__).resolve().parents[4]
spec = importlib.util.spec_from_file_location(
    "score_verified", ROOT / "eval/extract/score_verified.py"
)
assert spec and spec.loader
mod = importlib.util.module_from_spec(spec)
sys.modules["score_verified"] = mod
spec.loader.exec_module(mod)


def _fin(key: str, value: str, page0: int, year: int = 2026) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key,
        kind="financial",
        status="FOUND",
        value_decimal=Decimal(value),
        value_text=None,
        period_key=f"FULL_YEAR:{year}-03-31",
        period_end=date(year, 3, 31),
        scope=None,
        unit_scale=None,
        page_index0=page0,
        box=None,
        excerpt="x",
        confidence=Decimal(0),
    )


def _fact(key: str, value: str, page0: int) -> ExtractedCandidate:
    return ExtractedCandidate(
        field_key=key,
        kind="fact",
        status="FOUND",
        value_decimal=None,
        value_text=value,
        period_key="STATIC",
        period_end=None,
        scope=None,
        unit_scale=None,
        page_index0=page0,
        box=None,
        excerpt="x",
        confidence=Decimal(0),
    )


def gold(key: str, period: str, value: str, pages: str) -> object:
    return mod.GoldRow("d", key, period, value, frozenset(int(p) for p in pages.split("|")), "t")


def test_value_period_and_page_all_matching_is_correct() -> None:
    out = mod.score_document(
        [gold("fin.pat", "2026-03-31", "508.80", "94|32")],
        [_fin("fin.pat", "508.8", 93)],
        {},
    )
    assert out[0].outcome == "CORRECT"


def test_right_value_on_another_page_is_wrong_page() -> None:
    out = mod.score_document(
        [gold("fin.pat", "2026-03-31", "508.80", "94")],
        [_fin("fin.pat", "508.80", 10)],
        {},
    )
    assert out[0].outcome == "WRONG_PAGE"


def test_a_different_value_for_the_same_year_is_wrong_value() -> None:
    out = mod.score_document(
        [gold("fin.pat", "2026-03-31", "508.80", "94")],
        [_fin("fin.pat", "1.00", 93)],
        {},
    )
    assert out[0].outcome == "WRONG_VALUE"


def test_another_year_does_not_count_as_the_asked_year() -> None:
    out = mod.score_document(
        [gold("fin.pat", "2026-03-31", "5", "94")], [_fin("fin.pat", "5", 93, 2025)], {}
    )
    assert out[0].outcome == "WRONG_PERIOD"


def test_alias_keys_and_bracketed_fact_periods_are_joined() -> None:
    cands = [_fact("fin.net_worth[2026-03-31]", "5531.59", 408)]
    out = mod.score_document([gold("fin.net_worth", "2026-03-31", "5531.59", "409")], cands, {})
    assert out[0].outcome == "CORRECT"
    out = mod.score_document(
        [gold("nw.alias", "2026-03-31", "5531.59", "409")],
        cands,
        {"fin.net_worth": "nw.alias"},
    )
    assert out[0].outcome == "CORRECT"


def test_static_text_fact_matches_by_value_text() -> None:
    out = mod.score_document(
        [gold("issue.type", "STATIC", "100% Book Built Offer", "1")],
        [_fact("issue.type", "100% Book Built Offer", 0)],
        {},
    )
    assert out[0].outcome == "CORRECT"


def test_accuracy_counts_correct_over_all_rows() -> None:
    rows = [gold("a", "STATIC", "1", "1"), gold("b", "STATIC", "2", "1")]
    out = mod.score_document(rows, [_fact("a", "1", 0)], {})
    assert mod.accuracy(out) == Decimal("0.5")


def test_nothing_shown_for_the_key_is_missing() -> None:
    out = mod.score_document([gold("fin.pat", "2026-03-31", "5", "94")], [], {})
    assert out[0].outcome == "MISSING"


def test_value_shifted_by_a_power_of_ten_is_wrong_scale() -> None:
    for shown in ("5088.0", "50.88", "508800"):
        out = mod.score_document(
            [gold("fin.pat", "2026-03-31", "508.80", "94")],
            [_fin("fin.pat", shown, 93)],
            {},
        )
        assert out[0].outcome == "WRONG_SCALE_SIGN", shown


def test_sign_flip_is_wrong_sign() -> None:
    out = mod.score_document(
        [gold("fin.cfo", "2026-03-31", "-12.5", "94")],
        [_fin("fin.cfo", "12.5", 93)],
        {},
    )
    assert out[0].outcome == "WRONG_SCALE_SIGN"


def test_a_near_value_is_wrong_value_not_scale() -> None:
    out = mod.score_document(
        [gold("fin.pat", "2026-03-31", "508.80", "94")],
        [_fin("fin.pat", "508.81", 93)],
        {},
    )
    assert out[0].outcome == "WRONG_VALUE"


def test_recall_counts_all_rows_and_precision_counts_shown_rows() -> None:
    rows = [
        gold("a", "STATIC", "1", "1"),
        gold("b", "STATIC", "2", "1"),
        gold("c", "STATIC", "3", "1"),
        gold("d", "STATIC", "4", "1"),
    ]
    cands = [
        _fact("a", "1", 0),
        _fact("b", "9", 0),
    ]  # one right, one wrong, two missing
    out = mod.score_document(rows, cands, {})
    assert mod.recall(out) == Decimal("0.25")
    assert mod.precision(out) == Decimal("0.5")


def test_precision_is_none_when_nothing_was_shown() -> None:
    out = mod.score_document([gold("a", "STATIC", "1", "1")], [], {})
    assert mod.precision(out) is None


def test_a_value_shown_on_a_blank_field_is_reported() -> None:
    cands = [_fact("issue.fresh_issue_amount", "100", 0)]
    hits = mod.shown_on_blank(
        [("issue.fresh_issue_amount", ""), ("issue.ofs_amount", "")], cands, {}
    )
    assert hits == ["issue.fresh_issue_amount"]


def test_names_match_without_case_punctuation_or_a_formerly_note() -> None:
    cands = [
        _fact(
            "issuer.registrar",
            "MUFG Intime India Private Limited (Formerly Link Intime India Private Limited)",
            0,
        )
    ]
    out = mod.score_document(
        [gold("issuer.registrar", "STATIC", "Mufg Intime India Private Limited", "1")],
        cands,
        {},
    )
    assert out[0].outcome == "CORRECT"


def test_a_list_of_names_matches_in_any_order_but_not_with_a_name_missing() -> None:
    cands = [_fact("issuer.brlm", "Beta Capital Limited; Alpha Advisory Limited", 0)]
    both = mod.score_document(
        [
            gold(
                "issuer.brlm",
                "STATIC",
                "Alpha Advisory Limited; Beta Capital Limited",
                "1",
            )
        ],
        cands,
        {},
    )
    one = mod.score_document(
        [gold("issuer.brlm", "STATIC", "Alpha Advisory Limited", "1")], cands, {}
    )
    assert both[0].outcome == "CORRECT"
    assert one[0].outcome == "WRONG_VALUE"


def test_unseen_w9_is_scored_once_and_refused_when_not_locked(tmp_path: Path) -> None:
    assert mod.ONCE_REPORTS["unseen_w9"].name == "accuracy_unseen_w9.md"
    refusal = mod.lock_refusal("unseen_w9", tmp_path / "missing.yaml", tmp_path)
    assert refusal is not None and refusal.startswith("refused: UNSEEN_W9")
