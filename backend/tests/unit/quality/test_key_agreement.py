"""Two-reviewer key matching (ADR-0056): format-only tolerance, never value tolerance. SYNTHETIC."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]
_PATH = ROOT / "eval" / "gold" / "key_agreement.py"
sys.path.insert(0, str(_PATH.parent))
_spec = importlib.util.spec_from_file_location("key_agreement_under_test", _PATH)
assert _spec is not None and _spec.loader is not None
ka = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = ka
_spec.loader.exec_module(ka)


def _row(kind: str, key: str, period: str, *values: str) -> object:
    return ka.SpecRow(kind, key, period, tuple(values), f"{kind} :: {key}")


def test_share_count_written_as_text_agrees() -> None:
    spec = [_row("static", "issue.ofs_shares", "STATIC", "500400")]
    judge = {
        "answers": {
            "issue.ofs_shares": [{"period_end": "STATIC", "value": "Up to 5,00,400 Equity Shares"}]
        }
    }
    keep, disputes = ka.compare(spec, judge)
    assert len(keep) == 1 and not disputes


def test_share_count_face_value_alone_does_not_agree() -> None:
    spec = [_row("static", "issue.fresh_shares", "STATIC", "10")]
    judge = {
        "answers": {
            "issue.fresh_shares": [
                {"period_end": "STATIC", "value": "[●] Equity Shares of face value of ₹10 each"}
            ]
        }
    }
    keep, _ = ka.compare(spec, judge)
    assert keep == []


def test_different_financial_value_still_disputed() -> None:
    spec = [_row("fact", "fin.contingent_liabilities", "2026-03-31", "261.92")]
    judge = {
        "answers": {"fin.contingent_liabilities": [{"period_end": "2026-03-31", "value": "44.42"}]}
    }
    keep, disputes = ka.compare(spec, judge)
    assert keep == [] and "disagree" in disputes[0]


def test_b_only_duplicate_of_agreed_value_is_not_listed() -> None:
    spec = [_row("fact", "fin.net_worth", "2026-03-31", "3870.21")]
    judge = {
        "answers": {
            "fin.net_worth": [
                {"period_end": "2026-03-31", "value": "3,870.21"},
                {"period_end": "2026", "value": "3870.21"},
            ]
        }
    }
    keep, disputes = ka.compare(spec, judge)
    assert len(keep) == 1 and disputes == []


def _fact(key: str, period: str, value: str, unit: str) -> object:
    line = f"fact :: {key} :: {period} :: {value} :: {unit} :: label :: evidence"
    return ka.SpecRow("fact", key, period, (value,), line)


def test_amount_with_currency_and_million_word_agrees_when_key_is_in_millions() -> None:
    spec = [_fact("fin.revenue_from_operations", "2026-03-31", "87087.90", "INR_MILLION")]
    row = {"period_end": "2026-03-31", "value": "₹87,087.90 million"}
    judge = {"answers": {"fin.revenue_from_operations": [row]}}
    keep, disputes = ka.compare(spec, judge)
    assert len(keep) == 1 and not disputes


def test_million_word_never_matches_a_key_in_lakh() -> None:
    spec = [_fact("fin.revenue_from_operations", "2026-03-31", "870.90", "INR_LAKH")]
    row = {"period_end": "2026-03-31", "value": "870.90 million"}
    judge = {"answers": {"fin.revenue_from_operations": [row]}}
    keep, _ = ka.compare(spec, judge)
    assert keep == []


def test_share_count_after_up_to_agrees_without_the_word_equity() -> None:
    spec = [_row("static", "issue.ofs_shares", "STATIC", "100000000")]
    row = {"period_end": "STATIC", "value": "Up to 100,000,000"}
    judge = {"answers": {"issue.ofs_shares": [row]}}
    keep, disputes = ka.compare(spec, judge)
    assert len(keep) == 1 and not disputes


def test_a_lost_sign_still_disagrees() -> None:
    spec = [_fact("fin.cfo", "2026-03-31", "-317.07", "INR_MILLION")]
    judge = {"answers": {"fin.cfo": [{"period_end": "2026-03-31", "value": "₹317.07 million"}]}}
    keep, _ = ka.compare(spec, judge)
    assert keep == []
