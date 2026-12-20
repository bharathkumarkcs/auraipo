"""Shared fakes for the AI router tests. No network, no database, no real keys."""

from __future__ import annotations

import json
import random
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path
from typing import Any

from app.llm.budget import BudgetTracker
from app.llm.cache import InMemoryReplayStore, InMemoryVerifiedCache
from app.llm.contracts import (
    LLMRequest,
    Mode,
    ProviderConfig,
    ProviderError,
    ProviderResponse,
    Role,
)
from app.llm.health import FailoverSettings
from app.llm.providers import cloud_config, local_config
from app.llm.router import InMemorySink, Router, RouterSettings

FIXTURES = Path(__file__).parent / "fixtures"
OK_JSON = '{"items": []}'


def load_error_fixtures() -> list[dict[str, Any]]:
    fixtures: list[dict[str, Any]] = json.loads(
        (FIXTURES / "provider_errors.json").read_text(encoding="utf-8")
    )["fixtures"]
    return fixtures


def error_from_fixture(fx: dict[str, Any]) -> ProviderError:
    return ProviderError(
        fx["message"],
        status_code=fx["status_code"],
        error_type=fx["error_type"],
        timed_out=fx.get("timed_out", False),
    )


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now

    def advance(self, seconds: float) -> None:
        self.now += seconds


class FakeProvider:
    """Scripted provider and transport spy. Each script item is a response text or an error."""

    def __init__(
        self,
        config: ProviderConfig,
        script: list[str | ProviderError] | None = None,
        default: str | ProviderError = OK_JSON,
        cost: str = "0",
    ) -> None:
        self.config = config
        self.script = list(script or [])
        self.default = default
        self.cost = Decimal(cost)
        self.requests: list[LLMRequest] = []
        self.on_call: Callable[[], object] | None = None

    def complete(self, request: LLMRequest) -> ProviderResponse:
        self.requests.append(request)
        if self.on_call:
            self.on_call()
        item = self.script.pop(0) if self.script else self.default
        if isinstance(item, ProviderError):
            raise item
        return ProviderResponse(text=item, input_tokens=10, output_tokens=5, cost_usd=self.cost)

    @property
    def real_calls(self) -> list[LLMRequest]:
        return [r for r in self.requests if r.prompt_key != "probe"]


def make_request(**over: object) -> LLMRequest:
    base: dict[str, Any] = {
        "role": Role.EXTRACTION,
        "prompt_key": "field.extract.test",
        "prompt_version": "1",
        "system": "sys",
        "user": "extract please",
    }
    base.update(over)
    return LLMRequest(**base)


class Harness:
    def __init__(
        self,
        providers: list[FakeProvider],
        *,
        mode: Mode = Mode.AUTO,
        failover: FailoverSettings | None = None,
        budget: BudgetTracker | None = None,
        cache: bool = True,
        replay: InMemoryReplayStore | None = None,
        locked: bool = False,
    ) -> None:
        self.clock = Clock()
        self.sleeps: list[float] = []
        self.sink = InMemorySink()
        self.providers = {p.config.name: p for p in providers}
        self.router = Router(
            providers,
            RouterSettings(mode=mode, mode_locked=locked, failover=failover or FailoverSettings()),
            clock=self.clock,
            sleep=self.sleeps.append,
            rng=random.Random(7),
            budget=budget,
            cache=InMemoryVerifiedCache(self.clock) if cache else None,
            replay=replay,
            sink=self.sink,
        )


def three_tier(**kw: object) -> Harness:
    """Primary cloud, second cloud, local model: the Spec 10.3 chain."""
    primary = FakeProvider(cloud_config("primary", "cloud-big"))
    second = FakeProvider(cloud_config("second", "cloud-other"))
    local = FakeProvider(local_config("local", "qwen-local"))
    return Harness([primary, second, local], **kw)  # type: ignore[arg-type]
