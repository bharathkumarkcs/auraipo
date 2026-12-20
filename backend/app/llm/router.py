"""The one place that calls a model (Spec 10; Annex D.14).

Modules ask for a role, never a model name. A call never raises to the caller: when every
step of the chain fails the result has `mode == deterministic` and a reason, and the caller
routes the item to review. No database, no network of its own: providers, cache, clock and
sinks are injected.
"""

from __future__ import annotations

import random
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from decimal import Decimal
from typing import Protocol

from app.llm.budget import BudgetTracker
from app.llm.cache import AnswerStore, request_hash
from app.llm.contracts import (
    CallRecord,
    ErrorClass,
    FailoverEvent,
    LLMRequest,
    LLMResult,
    Mode,
    ProviderError,
    ProviderKind,
    ProviderResponse,
    ProviderState,
    ResultMode,
    Role,
)
from app.llm.errors import classify_error
from app.llm.health import FailoverSettings, ProviderHealth
from app.llm.privacy import label_allowed
from app.llm.providers import Provider

Validator = Callable[[str], str | None]
"""Returns None when the text is valid, otherwise the error text for the repair attempt."""

BANNER_MODEL = "Running on {model}. More items will go to review."
BANNER_NONE = "AI is unavailable. All items will go to review."
PROBE_REQUEST = LLMRequest(
    role=Role.FAST, prompt_key="probe", prompt_version="1", user="ping", json_mode=False
)
ZERO = Decimal("0")
BACKOFF_BASE_S = 0.5
BACKOFF_CAP_S = 8.0


class ModeLockedError(Exception):
    """The mode is fixed by the organisation (environment lock)."""


class EventSink(Protocol):
    def on_failover(self, event: FailoverEvent) -> None: ...
    def on_audit(self, kind: str, detail: Mapping[str, str]) -> None: ...
    def on_call(self, record: CallRecord) -> None: ...


@dataclass
class InMemorySink:
    failovers: list[FailoverEvent] = field(default_factory=list)
    audits: list[tuple[str, dict[str, str]]] = field(default_factory=list)
    calls: list[CallRecord] = field(default_factory=list)

    def on_failover(self, event: FailoverEvent) -> None:
        self.failovers.append(event)

    def on_audit(self, kind: str, detail: Mapping[str, str]) -> None:
        self.audits.append((kind, dict(detail)))

    def on_call(self, record: CallRecord) -> None:
        self.calls.append(record)


@dataclass(frozen=True)
class RouterSettings:
    mode: Mode = Mode.AUTO
    mode_locked: bool = False
    chains: Mapping[Role, tuple[str, ...]] = field(default_factory=dict)
    failover: FailoverSettings = field(default_factory=FailoverSettings)


@dataclass
class _Failed:
    reason: str


class Router:
    def __init__(
        self,
        providers: Sequence[Provider],
        settings: RouterSettings,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        rng: random.Random | None = None,
        budget: BudgetTracker | None = None,
        cache: AnswerStore | None = None,
        replay: AnswerStore | None = None,
        replay_recorder: AnswerStore | None = None,
        sink: EventSink | None = None,
    ) -> None:
        self.settings = settings
        self._providers = {p.config.name: p for p in providers}
        self._order = [p.config.name for p in providers]
        self._clock = clock
        self._sleep = sleep
        self._rng = rng or random.Random()
        self.budget = budget or BudgetTracker()
        self._cache = cache
        self._replay = replay
        self._recorder = replay_recorder
        self.sink: EventSink = sink or InMemorySink()
        self._mode = settings.mode
        self._killed = False
        self.health = {name: ProviderHealth(name, settings.failover, clock) for name in self._order}

    # -- mode and kill switch (Spec 10.2, 10.10) ---------------------------------
    @property
    def mode(self) -> Mode:
        return Mode.OFF if self._killed else self._mode

    def set_mode(self, mode: Mode, actor: str) -> None:
        if self.settings.mode_locked:
            raise ModeLockedError("mode is locked by the organisation")
        self._mode = mode
        self.sink.on_audit("ai.mode_changed", {"mode": mode.value, "actor": actor})

    def engage_kill_switch(self, actor: str) -> None:
        self._killed = True
        self.sink.on_audit("ai.kill_switch_on", {"actor": actor})

    def release_kill_switch(self, actor: str) -> None:
        self._killed = False
        self.sink.on_audit("ai.kill_switch_off", {"actor": actor})

    # -- the call ---------------------------------------------------------------
    def call(self, request: LLMRequest, validate: Validator | None = None) -> LLMResult:
        mode = self.mode
        if mode is Mode.OFF:
            return _deterministic("MODE_OFF")
        key = request_hash(request)
        if mode is Mode.REPLAY:
            return self._from_replay(key)
        self.run_probes()
        cached = self._cache_get(key, request)
        if cached is not None:
            self._log_cache_hit(request)
            return LLMResult(mode=ResultMode.CACHE, text=cached, reason="verified cache")
        full_chain = self._mode_chain(request.role, mode)
        chain, skipped = self._eligible(full_chain, request)
        if not chain:
            reason = "NO_ELIGIBLE_PROVIDER" if full_chain else "NO_PROVIDER_FOR_MODE"
            return _deterministic(reason, attempts=tuple(skipped), banner=BANNER_NONE)
        return self._run_chain(request, validate, key, full_chain, chain, skipped)

    def _run_chain(
        self,
        request: LLMRequest,
        validate: Validator | None,
        key: str,
        full_chain: list[str],
        chain: list[str],
        skipped: list[str],
    ) -> LLMResult:
        attempts = list(skipped)
        switched = False
        for index, name in enumerate(chain):
            nxt = chain[index + 1] if index + 1 < len(chain) else None
            outcome = self._try_provider(name, request, validate, nxt)
            if isinstance(outcome, _Failed):
                attempts.append(f"{name}:{outcome.reason}")
                switched = True
                continue
            provider = self._providers[name]
            self._store_verified(key, request, outcome, validate)
            off_top = switched or name != full_chain[0]
            return LLMResult(
                mode=ResultMode.MODEL,
                text=outcome,
                provider=name,
                model=provider.config.model,
                attempts=tuple(attempts),
                banner=(BANNER_MODEL.format(model=provider.config.model) if off_top else ""),
            )
        return _deterministic("ALL_PROVIDERS_FAILED", attempts=tuple(attempts), banner=BANNER_NONE)

    # -- chain building ---------------------------------------------------------
    def _mode_chain(self, role: Role, mode: Mode) -> list[str]:
        names = self.settings.chains.get(role) or tuple(self._order)
        configured = [n for n in names if n in self._providers]
        clouds = [n for n in configured if self._providers[n].config.kind is ProviderKind.CLOUD]
        locals_ = [n for n in configured if self._providers[n].config.kind is ProviderKind.LOCAL]
        if mode is Mode.CLOUD:
            return clouds
        if mode is Mode.LOCAL:
            return locals_
        if mode is Mode.HYBRID:
            return locals_ + clouds
        return clouds + locals_  # AUTO: primary cloud, second cloud, offline

    def _eligible(self, names: list[str], request: LLMRequest) -> tuple[list[str], list[str]]:
        spend_ok = self.budget.can_spend()
        chain: list[str] = []
        skipped: list[str] = []
        for name in names:
            config = self._providers[name].config
            health = self.health[name]
            if config.kind is ProviderKind.CLOUD and not spend_ok:
                self._emit(health.mark_budget_out(), None)
            if not label_allowed(config, request.label):
                skipped.append(f"{name}:PRIVACY_{request.label.value}")
            elif config.kind is ProviderKind.CLOUD and not config.has_key:
                skipped.append(f"{name}:NO_KEY")
            elif not health.is_callable():
                skipped.append(f"{name}:{health.state.value}")
            else:
                chain.append(name)
        return chain, skipped

    # -- one provider -----------------------------------------------------------
    def _try_provider(
        self,
        name: str,
        request: LLMRequest,
        validate: Validator | None,
        nxt: str | None,
    ) -> str | _Failed:
        health = self.health[name]
        max_retries = self.settings.failover.max_retries
        for attempt in range(max_retries + 1):
            started = self._clock()
            try:
                response = self._providers[name].complete(request)
            except ProviderError as error:
                error_class = classify_error(error)
                self._emit(health.record_failure(error_class, error.message), nxt)
                self._log(name, request, None, started, f"error:{error_class.value}")
                if self._stop_retrying(error_class, health, attempt, max_retries):
                    return _Failed(error_class.value)
                self._sleep(self._backoff(attempt))
                continue
            return self._accept(name, request, response, started, validate, nxt)
        return _Failed("RETRIES_EXHAUSTED")

    @staticmethod
    def _stop_retrying(
        error_class: ErrorClass, health: ProviderHealth, attempt: int, max_retries: int
    ) -> bool:
        if error_class in (ErrorClass.BAD_KEY, ErrorClass.QUOTA):
            return True
        return health.state is ProviderState.OPEN or attempt >= max_retries

    def _accept(
        self,
        name: str,
        request: LLMRequest,
        response: ProviderResponse,
        started: float,
        validate: Validator | None,
        nxt: str | None,
    ) -> str | _Failed:
        health = self.health[name]
        self._charge(name, response)
        self._log(name, request, response, started, "ok")
        self._emit(health.record_success(), None)
        text = response.text
        error = validate(text) if validate else None
        if error is None:
            return text
        repaired = self._repair(name, request, error, validate)
        if repaired is not None:
            return repaired
        self._emit_validation_switch(name, error, nxt)
        return _Failed("VALIDATION_FAIL")

    def _repair(
        self, name: str, request: LLMRequest, error: str, validate: Validator | None
    ) -> str | None:
        """One repair attempt: the error text is appended to the prompt (Spec 10.3)."""
        repair_request = request.model_copy(
            update={
                "user": f"{request.user}\n\nYour previous answer was rejected: {error}\n"
                "Return only corrected JSON that matches the schema."
            }
        )
        started = self._clock()
        try:
            response = self._providers[name].complete(repair_request)
        except ProviderError as exc:
            self._emit(self.health[name].record_failure(classify_error(exc), exc.message), None)
            return None
        self._charge(name, response)
        self._log(name, repair_request, response, started, "repair")
        if validate is not None and validate(response.text) is not None:
            return None
        return response.text

    # -- recovery (Spec 10.3) ---------------------------------------------------
    def run_probes(self) -> None:
        """Probe every unhealthy provider that is due. In-flight work is never touched."""
        for name, health in self.health.items():
            if health.state is ProviderState.BUDGET_OUT and self.budget.can_spend():
                self._emit(health.clear_budget_out(), None)
            if not health.probe_due():
                continue
            health.note_probe()
            started = self._clock()
            try:
                response = self._providers[name].complete(PROBE_REQUEST)
            except ProviderError as error:
                self._emit(health.record_failure(classify_error(error), error.message), None)
                continue
            self._log(name, PROBE_REQUEST, response, started, "probe")
            self._emit(health.record_success(), None)

    # -- helpers ------------------------------------------------------------------
    def _backoff(self, attempt: int) -> float:
        base = min(BACKOFF_CAP_S, BACKOFF_BASE_S * (2**attempt))
        return float(base * (0.5 + self._rng.random() / 2))

    def _charge(self, name: str, response: ProviderResponse) -> None:
        if self._providers[name].config.kind is ProviderKind.CLOUD:
            self.budget.record(response.cost_usd)

    def _emit(
        self,
        event: FailoverEvent | None,
        chain_next: str | None,
    ) -> None:
        if event is None:
            return
        if event.to_state is not ProviderState.UP:
            event = self._with_banner(event, chain_next)
        self.sink.on_failover(event)
        self.sink.on_audit(
            "ai.failover",
            {
                "provider": event.provider,
                "to": event.to_state.value,
                "class": event.error_class,
            },
        )

    def _with_banner(self, event: FailoverEvent, nxt: str | None) -> FailoverEvent:
        if nxt is None:
            return event.model_copy(update={"switched_to": "deterministic", "banner": BANNER_NONE})
        model = self._providers[nxt].config.model
        return event.model_copy(
            update={"switched_to": nxt, "banner": BANNER_MODEL.format(model=model)}
        )

    def _emit_validation_switch(self, name: str, error: str, nxt: str | None) -> None:
        state = self.health[name].state
        event = FailoverEvent(
            provider=name,
            from_state=state,
            to_state=state,
            error_class="VALIDATION_FAIL",
            reason=error[:200],
            at=self._clock(),
        )
        self._emit(self._with_banner(event, nxt), None)

    def _cache_get(self, key: str, request: LLMRequest) -> str | None:
        if self._cache is None or request.temperature != 0:
            return None
        return self._cache.get(key)

    def _store_verified(
        self, key: str, request: LLMRequest, text: str, validate: Validator | None
    ) -> None:
        if validate is None:
            return  # only validator-approved answers are ever cached
        if self._cache is not None and request.temperature == 0:
            self._cache.put(key, text)
        if self._recorder is not None:
            self._recorder.put(key, text)

    def _from_replay(self, key: str) -> LLMResult:
        text = self._replay.get(key) if self._replay is not None else None
        if text is None:
            return _deterministic("REPLAY_MISS")
        return LLMResult(mode=ResultMode.REPLAY, text=text, reason="recorded response")

    def _log(
        self,
        name: str,
        request: LLMRequest,
        response: ProviderResponse | None,
        started: float,
        outcome: str,
    ) -> None:
        config = self._providers[name].config
        self.sink.on_call(
            CallRecord(
                role=request.role,
                provider=name,
                model=config.model,
                prompt_key=request.prompt_key,
                prompt_version=request.prompt_version,
                input_tokens=response.input_tokens if response else 0,
                output_tokens=response.output_tokens if response else 0,
                cost_usd=response.cost_usd if response else ZERO,
                latency_s=max(0.0, self._clock() - started),
                outcome=outcome,
            )
        )

    def _log_cache_hit(self, request: LLMRequest) -> None:
        self.sink.on_call(
            CallRecord(
                role=request.role,
                provider="cache",
                model="verified_cache",
                prompt_key=request.prompt_key,
                prompt_version=request.prompt_version,
                input_tokens=0,
                output_tokens=0,
                cost_usd=ZERO,
                latency_s=0.0,
                outcome="cache_hit",
                cache_hit=True,
            )
        )


def _deterministic(reason: str, attempts: tuple[str, ...] = (), banner: str = "") -> LLMResult:
    return LLMResult(mode=ResultMode.DETERMINISTIC, reason=reason, attempts=attempts, banner=banner)
