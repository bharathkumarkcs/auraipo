"""Router factory from environment settings (no network, no real key)."""

from __future__ import annotations

from decimal import Decimal

from app.llm.contracts import LLMRequest, Mode, ResultMode, Role
from app.llm.factory import clean, key_var_for, mode_from, router_from_env


def test_clean_strips_inline_comments():
    assert clean("openai/gpt-4.1   # judge") == "openai/gpt-4.1"
    assert clean(None) == ""


def test_mode_and_key_variable():
    assert mode_from("hybrid") is Mode.HYBRID
    assert mode_from("nonsense") is Mode.OFF
    assert key_var_for("openai/gpt-4.1-mini") == "OPENAI_API_KEY"
    assert key_var_for("local-model") is None


def test_router_without_model_is_off():
    router = router_from_env(Role.JUDGE, {"LLM_MODE": "hybrid"})
    assert router.mode is Mode.OFF


def test_router_without_key_stays_deterministic():
    env = {
        "LLM_MODE": "hybrid",
        "LLM_MODEL_EXTRACTION": "openai/x-mini",
        "LLM_DAILY_BUDGET_USD": "10",
    }
    router = router_from_env(Role.EXTRACTION, env)
    assert router.mode is Mode.HYBRID and router.budget.daily_cap_usd == Decimal("10")
    result = router.call(
        LLMRequest(role=Role.EXTRACTION, prompt_key="t", prompt_version="1", user="u")
    )
    assert result.mode is ResultMode.DETERMINISTIC  # no key: provider skipped, no network


def test_kill_switch_forces_off():
    env = {"LLM_MODE": "cloud", "LLM_MODEL_JUDGE": "openai/x", "AI_KILL_SWITCH": "true"}
    assert router_from_env(Role.JUDGE, env).mode is Mode.OFF
