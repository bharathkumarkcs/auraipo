"""Provider adapters. The router sees only the `Provider` protocol.

`LiteLLMProvider` is the production adapter (Anthropic, OpenAI, Gemini, Ollama through LiteLLM).
It imports litellm lazily so that unit tests and the deterministic path never load it, and it
reads keys from the environment variable named in configuration, never from code.
"""

from __future__ import annotations

import os
from decimal import Decimal
from typing import Any, Protocol
from urllib.parse import urlparse

import httpx

from app.llm.contracts import (
    DataLabel,
    LLMRequest,
    ProviderConfig,
    ProviderError,
    ProviderKind,
    ProviderResponse,
)
from app.llm.errors import from_litellm_exception

ALL_LABELS = frozenset(DataLabel)


class Provider(Protocol):
    config: ProviderConfig

    def complete(self, request: LLMRequest) -> ProviderResponse:
        """Return a response or raise ProviderError."""
        ...


def local_config(name: str, model: str) -> ProviderConfig:
    """Offline model: processing stays on the machine, so every label is allowed."""
    return ProviderConfig(
        name=name, kind=ProviderKind.LOCAL, model=model, approved_labels=ALL_LABELS
    )


_LOOPBACK_HOSTS = frozenset({"127.0.0.1", "localhost", "::1"})


def validate_local_base_url(base_url: str) -> str:
    """Validate that a local provider base URL points strictly to a loopback host."""
    cleaned = base_url.strip().rstrip("/")
    parsed = urlparse(cleaned)
    host = (parsed.hostname or "").lower()
    if (
        parsed.scheme not in {"http", "https"}
        or parsed.username is not None
        or parsed.password is not None
        or host not in _LOOPBACK_HOSTS
    ):
        raise ValueError(
            f"local provider address {base_url!r} must use a loopback host "
            "(127.0.0.1, localhost, or ::1)"
        )
    return cleaned


def local_ollama_models(
    base_url: str = "http://127.0.0.1:11434", timeout_s: float = 2.0
) -> list[str]:
    """Return sorted local Ollama model names, or [] if the local daemon is unreachable."""
    cleaned = validate_local_base_url(base_url)
    url = f"{cleaned}/api/tags"
    try:
        response = httpx.get(url, timeout=timeout_s)
        response.raise_for_status()
        payload = response.json()
    except (httpx.HTTPError, ValueError):
        return []
    models = payload.get("models") if isinstance(payload, dict) else None
    if not isinstance(models, list):
        return []
    names = [str(item["name"]) for item in models if isinstance(item, dict) and item.get("name")]
    return sorted(set(names))


def ollama_provider(
    model: str,
    *,
    base_url: str = "http://127.0.0.1:11434",
    timeout_s: float = 120.0,
) -> LiteLLMProvider:
    """Build a LiteLLMProvider pointing only at the local Ollama endpoint."""
    cleaned = validate_local_base_url(base_url)
    litellm_model = model if model.startswith("ollama/") else f"ollama/{model}"
    return LiteLLMProvider(
        local_config("ollama", litellm_model),
        api_base=cleaned,
        timeout_s=timeout_s,
    )


def cloud_config(
    name: str,
    model: str,
    *,
    approved_labels: frozenset[DataLabel] = frozenset({DataLabel.PUBLIC}),
    has_key: bool = True,
    free_tier: bool = False,
) -> ProviderConfig:
    return ProviderConfig(
        name=name,
        kind=ProviderKind.CLOUD,
        model=model,
        approved_labels=approved_labels,
        has_key=has_key,
        free_tier=free_tier,
    )


class LiteLLMProvider:
    """Calls `litellm.completion`. Not exercised by unit tests (no live calls)."""

    def __init__(
        self,
        config: ProviderConfig,
        *,
        api_key_env: str | None = None,
        api_base: str | None = None,
        timeout_s: float = 60.0,
    ) -> None:
        if api_base and config.kind is ProviderKind.LOCAL:
            api_base = validate_local_base_url(api_base)
        self.config = config
        self._api_key_env = api_key_env
        self._api_base = api_base
        self._timeout_s = timeout_s

    def complete(self, request: LLMRequest) -> ProviderResponse:
        # Never let litellm load a .env file into this process (see app/__init__.py).
        os.environ["LITELLM_MODE"] = "PRODUCTION"
        try:
            import litellm  # imported lazily on purpose
        except ImportError as exc:  # pragma: no cover - environment problem
            raise ProviderError("litellm is not installed", error_type="ImportError") from exc
        kwargs: dict[str, Any] = {
            "model": self.config.model,
            "messages": _messages(request),
            "temperature": request.temperature,
            "top_p": 1.0,
            "timeout": self._timeout_s,
        }
        if request.json_mode:
            kwargs["response_format"] = {"type": "json_object"}
        if self._api_base:
            kwargs["api_base"] = self._api_base
        if self._api_key_env:
            key = os.environ.get(self._api_key_env)
            if not key:
                raise ProviderError("API key not configured", status_code=401)
            kwargs["api_key"] = key
        try:
            response = litellm.completion(**kwargs)
        except Exception as exc:
            raise from_litellm_exception(exc) from exc
        return _to_response(response, litellm)


def _messages(request: LLMRequest) -> list[dict[str, str]]:
    messages: list[dict[str, str]] = []
    if request.system:
        messages.append({"role": "system", "content": request.system})
    messages.append({"role": "user", "content": request.user})
    return messages


def _to_response(response: Any, litellm: Any) -> ProviderResponse:
    text = response.choices[0].message.content or ""
    usage = getattr(response, "usage", None)
    try:
        cost = Decimal(str(litellm.completion_cost(completion_response=response)))
    except Exception:  # cost lookup is best effort; unknown models cost zero here
        cost = Decimal("0")
    return ProviderResponse(
        text=text,
        input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        cost_usd=cost,
    )
