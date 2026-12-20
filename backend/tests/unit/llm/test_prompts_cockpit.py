"""P8.7 prompt registry with goldens and replay; P8.8 cockpit data."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

import pytest
from app.llm.cockpit import build_snapshot
from app.llm.contracts import Mode, ResultMode, Role
from app.llm.prompts.catalog import build_registry
from app.llm.prompts.registry import (
    GoldenFixture,
    PromptError,
    PromptRegistry,
    PromptSpec,
    golden_replay_store,
    regression_report,
    render,
)
from app.llm.schemas import SentenceOut
from app.llm.structured import call_structured
from tests.unit.llm.fakes import make_request, three_tier

EXPECTED_PROMPTS = {
    "field.extract.financials",
    "field.extract.offer_terms",
    "narrative.risk",
    "narrative.litigation",
    "narrative.objects",
    "block.sentence",
    "doc.classify",
    "judge.entail",
    "conflict.explain",
}


@pytest.mark.unit
def test_catalog_has_every_spec_10_8_prompt_with_a_golden_fixture() -> None:
    registry = build_registry()

    assert set(registry.keys()) == EXPECTED_PROMPTS
    assert all(spec.golden for spec in registry.specs())


@pytest.mark.unit
def test_render_requires_the_exact_variable_set() -> None:
    spec = build_registry().get("judge.entail")

    with pytest.raises(PromptError):
        render(spec, {"sentence": "s"})
    with pytest.raises(PromptError):
        render(spec, {"sentence": "s", "quote": "q", "extra": "x"})
    request = render(spec, {"sentence": "S1", "quote": "Q1"})
    assert "S1" in request.user and request.prompt_key == "judge.entail"
    assert request.temperature == 0.0


@pytest.mark.unit
def test_document_braces_cannot_break_the_template() -> None:
    spec = build_registry().get("narrative.risk")

    request = render(spec, {"document": "<document>{not_a_variable} {0}</document>"})

    assert "{not_a_variable} {0}" in request.user


@pytest.mark.unit
def test_duplicate_version_is_refused_and_latest_version_wins() -> None:
    registry = PromptRegistry()
    base: dict[str, Any] = dict(
        role=Role.FAST,
        system="s",
        template="{x}",
        variables=("x",),
        response_model=SentenceOut,
    )
    registry.register(PromptSpec(key="k", version="1", **base))
    registry.register(PromptSpec(key="k", version="2", **base))

    with pytest.raises(PromptError):
        registry.register(PromptSpec(key="k", version="2", **base))
    assert registry.get("k").version == "2"
    assert registry.get("k", "1").version == "1"
    assert registry.pin() == {"k": "2"}
    with pytest.raises(PromptError):
        registry.get("missing")


@pytest.mark.unit
def test_replay_mode_serves_every_golden_and_matches_it() -> None:
    registry = build_registry()
    h = three_tier(mode=Mode.REPLAY, replay=golden_replay_store(registry))

    rows = regression_report(registry, h.router)

    assert rows and all(r.ok for r in rows), rows
    assert all(not p.requests for p in h.providers.values())


@pytest.mark.unit
def test_prompt_regression_flags_a_model_that_changes_an_answer() -> None:
    registry = build_registry()
    h = three_tier(mode=Mode.AUTO)
    h.providers["primary"].default = '{"supported": false, "missing": "everything"}'
    judge = PromptRegistry()
    judge.register(registry.get("judge.entail"))

    rows = regression_report(judge, h.router)

    assert [r.ok for r in rows] == [False]
    assert rows[0].detail == "answer differs"


@pytest.mark.unit
def test_changing_a_prompt_version_changes_the_cache_key_and_misses_replay() -> None:
    registry = build_registry()
    store = golden_replay_store(registry)
    spec = registry.get("judge.entail")
    golden = spec.golden[0]
    h = three_tier(mode=Mode.REPLAY, replay=store)

    hit = call_structured(h.router, render(spec, golden.variables), spec.response_model)
    v2 = PromptSpec(
        **{
            **spec.__dict__,
            "version": "2",
            "golden": (GoldenFixture(golden.variables, golden.response),),
        }
    )
    miss = call_structured(h.router, render(v2, golden.variables), spec.response_model)

    assert hit.parsed is not None
    assert miss.parsed is None and miss.result.reason == "REPLAY_MISS"


@pytest.mark.unit
def test_cockpit_reports_cost_cache_rate_states_and_events() -> None:
    h = three_tier()
    h.providers["primary"].cost = Decimal("0.0100")
    h.router.call(make_request(), validate=lambda t: None)
    h.router.call(make_request(), validate=lambda t: None)  # served from cache

    snap = build_snapshot(h.router, h.sink.calls, h.sink.failovers)

    assert snap.calls == 2
    assert snap.cache_hit_rate == Decimal("0.5000")
    assert snap.cost_by_role == {"EXTRACTION": Decimal("0.0100")}
    assert snap.cost_by_model["cloud-big"] == Decimal("0.0100")
    assert snap.provider_states["primary"] == "UP"
    assert snap.mode == "auto"
    assert snap.budget_spent_usd == Decimal("0.0100")
    assert h.sink.calls[-1].cache_hit and h.router.call(make_request()).mode is ResultMode.CACHE
