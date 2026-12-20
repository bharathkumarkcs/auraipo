"""Provider health and failover state machine (Annex D.14, Spec 10.3).

Pure and clock-injected. States: UP, DEGRADED, QUOTA_OUT, BUDGET_OUT, OPEN, DOWN.
"""

from __future__ import annotations

from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field

from app.llm.contracts import ErrorClass, FailoverEvent, ProviderState

Clock = Callable[[], float]

CALLABLE_STATES = frozenset({ProviderState.UP, ProviderState.DEGRADED})


@dataclass(frozen=True)
class FailoverSettings:
    max_retries: int = 2  # LLM_MAX_RETRIES
    breaker_fails: int = 5  # LLM_BREAKER_FAILS
    breaker_window_s: float = 60.0
    breaker_cooldown_s: float = 120.0  # LLM_BREAKER_COOLDOWN_S
    probe_interval_s: float = 30.0  # LLM_PROBE_INTERVAL_S
    quota_cooldown_s: float = 300.0


@dataclass
class ProviderHealth:
    name: str
    settings: FailoverSettings
    clock: Clock
    state: ProviderState = ProviderState.UP
    failures: deque[float] = field(default_factory=deque)
    blocked_until: float = 0.0
    last_probe_at: float = 0.0
    events: list[FailoverEvent] = field(default_factory=list)

    # -- queries -------------------------------------------------------------
    def is_callable(self) -> bool:
        """True when the provider may be tried for a normal call right now."""
        return self.state in CALLABLE_STATES

    def probe_due(self) -> bool:
        if self.state is ProviderState.UP:
            return False
        if self.state is ProviderState.DOWN:
            return False  # bad key: an admin must fix it; probing cannot help
        if self.state is ProviderState.BUDGET_OUT:
            return False
        now = self.clock()
        if now < self.blocked_until:
            return False  # still inside the quota or breaker cooldown
        return now - self.last_probe_at >= self.settings.probe_interval_s

    # -- transitions ---------------------------------------------------------
    def record_success(self) -> FailoverEvent | None:
        self.failures.clear()
        if self.state is ProviderState.UP:
            return None
        if self.state in (ProviderState.DOWN, ProviderState.BUDGET_OUT):
            return None  # only an admin action or a new budget period clears these
        return self._move(ProviderState.UP, "RECOVERED", "call or probe succeeded")

    def record_failure(self, error_class: ErrorClass, reason: str) -> FailoverEvent | None:
        now = self.clock()
        if error_class is ErrorClass.BAD_KEY:
            return self._move(ProviderState.DOWN, error_class.value, reason)
        if error_class is ErrorClass.QUOTA:
            self.blocked_until = now + self.settings.quota_cooldown_s
            return self._move(ProviderState.QUOTA_OUT, error_class.value, reason)
        self.failures.append(now)
        while self.failures and now - self.failures[0] > self.settings.breaker_window_s:
            self.failures.popleft()
        if len(self.failures) >= self.settings.breaker_fails:
            self.blocked_until = now + self.settings.breaker_cooldown_s
            return self._move(ProviderState.OPEN, "BREAKER", reason)
        if self.state is ProviderState.UP:
            return self._move(ProviderState.DEGRADED, error_class.value, reason)
        return None

    def mark_budget_out(self, reason: str = "monthly budget reached") -> FailoverEvent | None:
        return self._move(ProviderState.BUDGET_OUT, "BUDGET_OUT", reason)

    def clear_budget_out(self) -> FailoverEvent | None:
        if self.state is not ProviderState.BUDGET_OUT:
            return None
        return self._move(ProviderState.UP, "BUDGET_RESET", "new budget period")

    def admin_reset(self) -> FailoverEvent | None:
        """Admin fixed the key (DOWN) or forced a reset."""
        self.failures.clear()
        return self._move(ProviderState.UP, "ADMIN_RESET", "admin action")

    def note_probe(self) -> None:
        self.last_probe_at = self.clock()

    def _move(self, to: ProviderState, error_class: str, reason: str) -> FailoverEvent | None:
        if to is self.state:
            return None
        event = FailoverEvent(
            provider=self.name,
            from_state=self.state,
            to_state=to,
            error_class=error_class,
            reason=reason[:200],
            at=self.clock(),
        )
        self.state = to
        self.events.append(event)
        return event
