"""Unit tests for Task A29: local model runner only accepts exact loopback addresses."""

from __future__ import annotations

import types

import httpx
import pytest
from app.llm.contracts import ProviderConfig, ProviderKind
from app.llm.providers import (
    LiteLLMProvider,
    local_config,
    local_ollama_models,
    ollama_provider,
)


@pytest.mark.unit
@pytest.mark.parametrize(
    "base_url",
    [
        "http://127.0.0.1:11434",
        "http://localhost:11434",
        "http://[::1]:11434",
        "https://localhost:11434",
    ],
)
def test_loopback_addresses_work_for_local_provider(
    monkeypatch: pytest.MonkeyPatch, base_url: str
) -> None:
    monkeypatch.setattr(
        httpx,
        "get",
        lambda url, timeout=2.0: types.SimpleNamespace(
            raise_for_status=lambda: None,
            json=lambda: {"models": [{"name": "qwen2.5:7b"}]},
        ),
    )
    assert local_ollama_models(base_url=base_url) == ["qwen2.5:7b"]
    provider = ollama_provider("qwen2.5:7b", base_url=base_url)
    assert provider.config.kind is ProviderKind.LOCAL
    assert isinstance(provider, LiteLLMProvider)


@pytest.mark.unit
@pytest.mark.parametrize(
    "bad_url",
    [
        "https://api.example.com:11434",
        "http://192.168.1.50:11434",
        "http://10.0.0.5:11434",
        "http://localhost.evil.com:11434",
        "http://localhost-remote:11434",
        "http://localhost@evil.com:11434",
        "ftp://127.0.0.1:11434",
    ],
)
def test_non_loopback_and_localhost_prefix_hosts_are_refused(bad_url: str) -> None:
    with pytest.raises(ValueError, match="loopback"):
        local_ollama_models(base_url=bad_url)
    with pytest.raises(ValueError, match="loopback"):
        ollama_provider("qwen2.5:7b", base_url=bad_url)
    with pytest.raises(ValueError, match="loopback"):
        LiteLLMProvider(local_config("ollama", "ollama/qwen2.5:7b"), api_base=bad_url)
    # Non-local (cloud) config is governed by cloud privacy rules, not local loopback
    cloud = ProviderConfig(name="cloud", kind=ProviderKind.CLOUD, model="x")
    assert LiteLLMProvider(cloud, api_base=bad_url).config.kind is ProviderKind.CLOUD
