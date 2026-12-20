"""AI fallback reader: AI proposes, code verifies (SYNTHETIC pages, mocked provider, no network)."""

from __future__ import annotations

import json
import logging
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest
from app.llm.contracts import LLMRequest, Mode, ProviderError, ProviderResponse
from app.llm.providers import cloud_config
from app.llm.router import Router, RouterSettings
from app.reading.ai_fallback import (
    AI_FLAG,
    AI_SECOND_OPINION_FLAG,
    FallbackCache,
    FallbackSettings,
    Proposal,
    candidate_pages,
    run_ai_fallback,
    verify_proposal,
)
from app.reading.pipeline import FOUND, ExtractedCandidate

SENTINEL_KEY = "sk-SYNTHETIC-NEVER-LOG-1234567890"

# SYNTHETIC statement page (page index 2). Values are invented for the test.
PL_PAGE = "\n".join(
    [
        "SYNTHETIC Restated Consolidated Statement of Profit and Loss",
        "(₹ in million)",
        "Particulars Note March 31, 2026 March 31, 2025 March 31, 2024",
        "Revenue from operations 21 1,234.50 1,100.25 980.00",
        "Total income 1,250.00 1,110.00 990.00",
        "Profit before tax 300.10 260.20 200.30",
        "Profit for the year 210.40 190.10 150.00",
        "Diluted (₹) 4.21 3.80 3.00",
    ]
)
COVER_PAGE = "\n".join(
    [
        "SYNTHETIC DRAFT RED HERRING PROSPECTUS",
        "Fresh Issue of up to 12,345,678 Equity Shares aggregating up to ₹[●] million",
        "Offer for Sale of up to 2,000,000 Equity Shares by the Selling Shareholders",
    ]
)
FILLER = "SYNTHETIC filler page with no figures."
TEXTS = [COVER_PAGE, FILLER, PL_PAGE, FILLER]


def _cand(key: str, period: date | None, value: str, page: int, flags=()) -> ExtractedCandidate:
    kind = "financial" if period else "fact"
    return ExtractedCandidate(
        field_key=key,
        kind=kind,
        status=FOUND,
        value_decimal=Decimal(value),
        value_text=None,
        period_key=f"annual:{period.isoformat()}" if period else "STATIC",
        period_end=period,
        scope="consolidated" if period else None,
        unit_scale=6 if period else None,
        page_index0=page,
        box=None,
        excerpt="rule",
        confidence=Decimal("0"),
        flags=tuple(flags),
    )


# The rules found revenue for all years, so periods are known; PAT and EPS are empty.
RULE_CANDIDATES = (
    _cand("fin.revenue_from_operations", date(2026, 3, 31), "1234.50", 2),
    _cand("fin.revenue_from_operations", date(2025, 3, 31), "1100.25", 2),
    _cand("fin.revenue_from_operations", date(2024, 3, 31), "980.00", 2),
)


class FakeProvider:
    """Answers with canned JSON per field; records every request it was sent."""

    def __init__(self, answers: dict[str, list[dict]], cost: str = "0.001") -> None:
        self.config = cloud_config("openai", "openai/synthetic-mini")
        self.answers = answers
        self.cost = Decimal(cost)
        self.requests: list[LLMRequest] = []

    def complete(self, request: LLMRequest) -> ProviderResponse:
        self.requests.append(request)
        field = json.loads(request.user.split("\n", 1)[0])["field"]
        rows = self.answers.get(field, [])
        return ProviderResponse(
            text=json.dumps({"rows": rows}), input_tokens=100, output_tokens=20, cost_usd=self.cost
        )


class FailingProvider(FakeProvider):
    def complete(self, request: LLMRequest) -> ProviderResponse:
        self.requests.append(request)
        raise ProviderError(f"auth failed for key {SENTINEL_KEY}", status_code=401)


def _router(provider, mode: Mode = Mode.CLOUD) -> Router:
    return Router([provider], RouterSettings(mode=mode), sleep=lambda _s: None)


def _settings(**kw) -> FallbackSettings:
    base = {"per_doc_cap_usd": Decimal("0.25"), "fields": ("fin.pat", "fin.eps_diluted")}
    base.update(kw)
    return FallbackSettings(**base)


def _row(field, period, value, page, label, unit="INR_MILLION"):
    return {
        "field": field,
        "period_end": period,
        "value_as_printed": value,
        "unit": unit,
        "page": page,
        "label_as_printed": label,
    }


PAT_OK = [
    _row("fin.pat", "2026-03-31", "210.40", 3, "Profit for the year"),
    _row("fin.pat", "2025-03-31", "190.10", 3, "Profit for the year"),
]


def _run(provider, tmp_path: Path, **kw):
    return run_ai_fallback(
        RULE_CANDIDATES,
        TEXTS,
        doc_sha256="a" * 64,
        router=_router(provider, kw.pop("mode", Mode.CLOUD)),
        cache=FallbackCache(tmp_path / "cache"),
        settings=_settings(**kw),
    )


def _ai(outcome):
    return [c for c in outcome.candidates if AI_FLAG in c.flags]


def test_verified_value_is_added_with_lower_confidence_and_visible_flag(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK})
    outcome = _run(provider, tmp_path)
    ai = _ai(outcome)
    assert {(c.period_end, c.value_decimal) for c in ai} == {
        (date(2026, 3, 31), Decimal("210.40")),
        (date(2025, 3, 31), Decimal("190.10")),
    }
    assert all(c.page_index0 == 2 for c in ai)
    assert all(c.confidence < Decimal("0.90") for c in ai)  # below a rule reading
    assert all("AI-assisted" in c.excerpt for c in ai)
    # rule candidates untouched
    assert all(c in outcome.candidates for c in RULE_CANDIDATES)


def test_invented_number_is_rejected_and_logged(tmp_path):
    provider = FakeProvider(
        {"fin.pat": [_row("fin.pat", "2026-03-31", "999.99", 3, "Profit for the year")]}
    )
    outcome = _run(provider, tmp_path)
    assert _ai(outcome) == []
    assert any(e.reason == "NUMBER_NOT_ON_PAGE" for e in outcome.exceptions)


def test_wrong_page_is_rejected(tmp_path):
    provider = FakeProvider(
        {"fin.pat": [_row("fin.pat", "2026-03-31", "210.40", 2, "Profit for the year")]}
    )
    outcome = _run(provider, tmp_path)
    assert _ai(outcome) == []
    assert any(e.reason in {"PAGE_NOT_SENT", "NUMBER_NOT_ON_PAGE"} for e in outcome.exceptions)


def test_wrong_period_is_rejected(tmp_path):
    # 190.10 is printed in the 2025 column, not the 2026 column
    provider = FakeProvider(
        {"fin.pat": [_row("fin.pat", "2026-03-31", "190.10", 3, "Profit for the year")]}
    )
    outcome = _run(provider, tmp_path)
    assert _ai(outcome) == []
    assert any(e.reason == "PERIOD_COLUMN_MISMATCH" for e in outcome.exceptions)


def test_wrong_label_is_rejected(tmp_path):
    # profit before tax is not profit after tax, even though the number is on the page
    provider = FakeProvider(
        {"fin.pat": [_row("fin.pat", "2026-03-31", "300.10", 3, "Profit before tax")]}
    )
    outcome = _run(provider, tmp_path)
    assert _ai(outcome) == []
    assert any(e.reason == "LABEL_NOT_ALLOWED" for e in outcome.exceptions)


def test_unit_not_printed_on_page_is_rejected(tmp_path):
    provider = FakeProvider(
        {
            "fin.pat": [
                _row("fin.pat", "2026-03-31", "210.40", 3, "Profit for the year", unit="INR_LAKH")
            ]
        }
    )
    outcome = _run(provider, tmp_path)
    assert _ai(outcome) == []
    assert any(e.reason == "UNIT_NOT_SANE" for e in outcome.exceptions)


def test_cover_share_count_static_field(tmp_path):
    provider = FakeProvider(
        {
            "issue.fresh_shares": [
                _row("issue.fresh_shares", "", "12,345,678", 1, "Fresh Issue", unit="SHARES")
            ]
        }
    )
    outcome = _run(provider, tmp_path, fields=("issue.fresh_shares",))
    ai = _ai(outcome)
    assert len(ai) == 1 and ai[0].value_decimal == Decimal("12345678")
    assert ai[0].field_key == "issue.fresh_shares" and ai[0].period_end is None


def test_budget_stop_falls_back_to_deterministic(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK}, cost="0.30")
    outcome = _run(provider, tmp_path, per_doc_cap_usd=Decimal("0.25"))
    assert len(provider.requests) == 1  # second field never sent
    assert outcome.stopped == "PER_DOC_CAP"
    assert outcome.cost_usd == Decimal("0.30")


def test_cache_means_a_rerun_costs_nothing(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK})
    first = _run(provider, tmp_path)
    calls = len(provider.requests)
    second = _run(provider, tmp_path)
    assert len(provider.requests) == calls
    assert second.cost_usd == Decimal("0") and second.cache_hits >= 1
    assert {c.value_decimal for c in _ai(first)} == {c.value_decimal for c in _ai(second)}


def test_deterministic_mode_is_unchanged(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK})
    outcome = _run(provider, tmp_path, mode=Mode.OFF)
    assert outcome.candidates == RULE_CANDIDATES
    assert provider.requests == [] and outcome.cost_usd == Decimal("0")


def test_disabled_settings_make_no_call(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK})
    outcome = _run(provider, tmp_path, enabled=False)
    assert outcome.candidates == RULE_CANDIDATES and provider.requests == []


def test_filled_fields_trigger_no_call(tmp_path):
    provider = FakeProvider({})
    outcome = _run(provider, tmp_path, fields=("fin.revenue_from_operations",))
    assert provider.requests == [] and outcome.candidates == RULE_CANDIDATES


def test_only_candidate_pages_are_sent(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK})
    _run(provider, tmp_path, fields=("fin.pat",))
    sent = provider.requests[0].user
    assert "=== PAGE 3 ===" in sent
    assert sent.count("=== PAGE") <= 5
    assert provider.requests[0].temperature == 0.0
    assert "PAGE 2 ===" not in sent  # the filler page is never sent


def test_candidate_pages_rank_statement_page_first():
    pages = candidate_pages("fin.pat", TEXTS, RULE_CANDIDATES)
    assert pages[0] == 2 and len(pages) <= 5


def test_disagreement_gets_a_second_opinion_flag_not_a_new_value(tmp_path):
    disputed = _cand("fin.pat", date(2026, 3, 31), "210.40", 2, flags=("SECOND_READER_DISAGREE",))
    rules = (*RULE_CANDIDATES, disputed)
    provider = FakeProvider({"fin.pat": PAT_OK})
    outcome = run_ai_fallback(
        rules,
        TEXTS,
        doc_sha256="b" * 64,
        router=_router(provider),
        cache=FallbackCache(tmp_path / "c"),
        settings=_settings(fields=("fin.pat",)),
    )
    slot = [
        c
        for c in outcome.candidates
        if c.field_key == "fin.pat" and c.period_end == date(2026, 3, 31)
    ]
    assert len(slot) == 1  # no second value in a disputed slot
    assert AI_SECOND_OPINION_FLAG in slot[0].flags


def test_key_never_in_logs_exceptions_or_cache(tmp_path, monkeypatch, caplog):
    monkeypatch.setenv("OPENAI_API_KEY", SENTINEL_KEY)
    caplog.set_level(logging.DEBUG)
    provider = FailingProvider({})
    outcome = _run(provider, tmp_path)
    assert SENTINEL_KEY not in caplog.text
    assert all(SENTINEL_KEY not in repr(e) for e in outcome.exceptions)
    for path in (tmp_path / "cache").rglob("*"):
        if path.is_file():
            assert SENTINEL_KEY not in path.read_text(encoding="utf-8")
    assert _ai(outcome) == []


def test_non_public_document_is_never_sent(tmp_path):
    provider = FakeProvider({"fin.pat": PAT_OK})
    outcome = run_ai_fallback(
        RULE_CANDIDATES,
        TEXTS,
        doc_sha256="c" * 64,
        router=_router(provider),
        cache=FallbackCache(tmp_path / "c"),
        settings=_settings(),
        public_document=False,
    )
    assert provider.requests == [] and outcome.stopped == "NOT_PUBLIC"


def test_verify_proposal_accepts_fiscal_year_headers():
    page = "\n".join(
        [
            "(₹ in lakh)",
            "Particulars Fiscal 2026 Fiscal 2025",
            "Net cash flow from operating activities (A) (26.22) 23.63",
        ]
    )
    ok = verify_proposal(
        Proposal(
            "fin.cfo",
            "2026-03-31",
            "(26.22)",
            "INR_LAKH",
            1,
            "Net cash flow from operating activities",
        ),
        [page],
        sent_pages=(0,),
    )
    assert ok.accepted and ok.value == Decimal("-26.22")


@pytest.mark.parametrize("bad", ["not json", json.dumps({"rows": "x"}), json.dumps([1, 2])])
def test_malformed_ai_output_is_dropped(tmp_path, bad):
    class Raw(FakeProvider):
        def complete(self, request):
            self.requests.append(request)
            return ProviderResponse(text=bad, cost_usd=Decimal("0.001"))

    outcome = _run(Raw({}), tmp_path, fields=("fin.pat",))
    assert _ai(outcome) == []


def test_split_header_month_line_and_year_line():
    # SYNTHETIC: month-day groups on one line, the years on the next; year runs restart upward
    page = "\n".join(
        [
            "Contingent liabilities (₹ in million)",
            "Particulars As at September 30, As of March 31,",
            "2026 2025 2026 2025 2024",
            "Claims not acknowledged as debts 10.00 5.00 9.00 4.00 1.00",
            "Total 243.46 57.20 237.40 48.36 11.00",
        ]
    )
    ok = verify_proposal(
        Proposal("fin.contingent_liabilities", "2026-03-31", "237.40", "INR_MILLION", 1, "Total"),
        [page],
        sent_pages=(0,),
    )
    assert ok.accepted, ok.reason
    bad = verify_proposal(
        Proposal("fin.contingent_liabilities", "2025-03-31", "57.20", "INR_MILLION", 1, "Total"),
        [page],
        sent_pages=(0,),
    )
    assert bad.reason == "PERIOD_COLUMN_MISMATCH"
