"""Typed vocabulary of the AI router (Spec 10; Annex D.14). No I/O, no database."""

from __future__ import annotations

from collections.abc import Mapping
from decimal import Decimal
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    EXTRACTION = "EXTRACTION"
    REASONING = "REASONING"
    FAST = "FAST"
    JUDGE = "JUDGE"
    VISION = "VISION"


class Mode(StrEnum):
    OFF = "off"
    CLOUD = "cloud"
    LOCAL = "local"
    HYBRID = "hybrid"
    AUTO = "auto"
    REPLAY = "replay"


class DataLabel(StrEnum):
    PUBLIC = "PUBLIC"
    INTERNAL = "INTERNAL"
    CONFIDENTIAL = "CONFIDENTIAL"
    RESTRICTED = "RESTRICTED"


class ProviderKind(StrEnum):
    CLOUD = "cloud"
    LOCAL = "local"


class ProviderState(StrEnum):
    UP = "UP"
    DEGRADED = "DEGRADED"
    QUOTA_OUT = "QUOTA_OUT"
    BUDGET_OUT = "BUDGET_OUT"
    OPEN = "OPEN"
    DOWN = "DOWN"


class ErrorClass(StrEnum):
    """How a provider failure is classified (Spec 10.3 table)."""

    BAD_KEY = "BAD_KEY"  # -> DOWN, no retry
    QUOTA = "QUOTA"  # -> QUOTA_OUT, switch at once
    RATE_LIMIT = "RATE_LIMIT"  # -> DEGRADED, retry
    TRANSIENT = "TRANSIENT"  # 5xx, timeout, connection -> DEGRADED, retry
    UNKNOWN = "UNKNOWN"  # treated as transient, never as quota


class ResultMode(StrEnum):
    MODEL = "model"
    CACHE = "cache"
    REPLAY = "replay"
    DETERMINISTIC = "deterministic"


class ProviderError(Exception):
    """A provider failure in a provider-neutral shape (what LiteLLM exceptions map to)."""

    def __init__(
        self,
        message: str,
        *,
        status_code: int | None = None,
        error_type: str = "",
        timed_out: bool = False,
    ) -> None:
        super().__init__(message)
        self.message = message
        self.status_code = status_code
        self.error_type = error_type
        self.timed_out = timed_out


class LLMRequest(BaseModel):
    model_config = ConfigDict(frozen=True)

    role: Role
    prompt_key: str
    prompt_version: str
    system: str = ""
    user: str
    label: DataLabel = DataLabel.PUBLIC
    temperature: float = 0.0  # generation setting, not money (Spec 10.6)
    json_mode: bool = True
    deal_id: str = ""
    critical: bool = False


class ProviderResponse(BaseModel):
    model_config = ConfigDict(frozen=True)

    text: str
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: Decimal = Decimal("0")


class ProviderConfig(BaseModel):
    """One configured model endpoint. Model names come from configuration, never code."""

    model_config = ConfigDict(frozen=True)

    name: str
    kind: ProviderKind
    model: str
    approved_labels: frozenset[DataLabel] = frozenset({DataLabel.PUBLIC})
    has_key: bool = True
    free_tier: bool = False


class FailoverEvent(BaseModel):
    """What a `failover_events` row and an audit event will carry (integration card writes it)."""

    model_config = ConfigDict(frozen=True)

    provider: str
    from_state: ProviderState
    to_state: ProviderState
    error_class: str
    reason: str
    switched_to: str | None = None
    banner: str = ""
    at: float = 0.0


class CallRecord(BaseModel):
    """What an `llm_calls` row will carry (no document text)."""

    model_config = ConfigDict(frozen=True)

    role: Role
    provider: str
    model: str
    prompt_key: str
    prompt_version: str
    input_tokens: int
    output_tokens: int
    cost_usd: Decimal
    latency_s: float
    outcome: str
    cache_hit: bool = False


class LLMResult(BaseModel):
    model_config = ConfigDict(frozen=True)

    mode: ResultMode
    text: str | None = None
    provider: str | None = None
    model: str | None = None
    reason: str = ""
    attempts: tuple[str, ...] = ()
    banner: str = ""
    extra: Mapping[str, str] = Field(default_factory=dict)

    @property
    def is_deterministic(self) -> bool:
        return self.mode is ResultMode.DETERMINISTIC
