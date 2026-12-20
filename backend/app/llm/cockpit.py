"""AI Cockpit data (Spec 10.9): cost per role and model, cache hit rate, provider states, events."""

from __future__ import annotations

from collections import defaultdict
from collections.abc import Sequence
from decimal import Decimal

from pydantic import BaseModel, ConfigDict

from app.llm.contracts import CallRecord, FailoverEvent
from app.llm.router import Router

CACHE_PROVIDER = "cache"


class CockpitSnapshot(BaseModel):
    model_config = ConfigDict(frozen=True)

    mode: str
    provider_states: dict[str, str]
    cost_by_role: dict[str, Decimal]
    cost_by_model: dict[str, Decimal]
    calls: int
    cache_hit_rate: Decimal
    failover_events: tuple[FailoverEvent, ...]
    budget_spent_usd: Decimal
    budget_warnings: tuple[str, ...]


def build_snapshot(
    router: Router, calls: Sequence[CallRecord], events: Sequence[FailoverEvent]
) -> CockpitSnapshot:
    by_role: dict[str, Decimal] = defaultdict(Decimal)
    by_model: dict[str, Decimal] = defaultdict(Decimal)
    hits = 0
    for call in calls:
        by_role[call.role.value] += call.cost_usd
        by_model[call.model] += call.cost_usd
        hits += 1 if call.cache_hit else 0
    total = len(calls)
    rate = (Decimal(hits) / Decimal(total)).quantize(Decimal("0.0001")) if total else Decimal(0)
    return CockpitSnapshot(
        mode=router.mode.value,
        provider_states={n: h.state.value for n, h in router.health.items()},
        cost_by_role=dict(by_role),
        cost_by_model=dict(by_model),
        calls=total,
        cache_hit_rate=rate,
        failover_events=tuple(events),
        budget_spent_usd=router.budget.monthly_spent,
        budget_warnings=tuple(router.budget.warnings),
    )
