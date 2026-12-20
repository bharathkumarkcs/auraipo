"""Build a router for one role from environment settings (LLM_MODE, LLM_MODEL_<ROLE>, budgets).

The key is never read here: only whether the variable is set (so the router can skip a cloud
provider that has no key). LiteLLMProvider reads the key itself from the named variable at
call time.
"""

from __future__ import annotations

import os
from collections.abc import Mapping
from decimal import Decimal, InvalidOperation

from app.llm.budget import BudgetTracker
from app.llm.contracts import Mode, Role
from app.llm.providers import LiteLLMProvider, cloud_config
from app.llm.router import Router, RouterSettings

MODEL_VARS = {
    Role.EXTRACTION: "LLM_MODEL_EXTRACTION",
    Role.JUDGE: "LLM_MODEL_JUDGE",
    Role.VISION: "LLM_MODEL_VISION",
    Role.REASONING: "LLM_MODEL_REASONING",
    Role.FAST: "LLM_MODEL_FAST",
}
KEY_VARS = {
    "openai/": "OPENAI_API_KEY",
    "anthropic/": "ANTHROPIC_API_KEY",
    "gemini/": "GEMINI_API_KEY",
}


def clean(raw: str | None) -> str:
    """A setting without an inline '# comment' and surrounding spaces."""
    return str(raw or "").split("#", 1)[0].strip()


def key_var_for(model: str) -> str | None:
    return next((var for prefix, var in KEY_VARS.items() if model.startswith(prefix)), None)


def mode_from(raw: str | None) -> Mode:
    try:
        return Mode(clean(raw).lower() or "off")
    except ValueError:
        return Mode.OFF


def router_from_env(role: Role, env: Mapping[str, str] | None = None) -> Router:
    """One cloud provider for `role`; mode OFF when the model is not configured."""
    source = os.environ if env is None else env
    model = clean(source.get(MODEL_VARS[role]))
    mode = mode_from(source.get("LLM_MODE")) if model else Mode.OFF
    if clean(source.get("AI_KILL_SWITCH")).lower() in {"1", "true", "yes"}:
        mode = Mode.OFF
    key_var = key_var_for(model)
    name = f"{role.value.lower()}-cloud"
    provider = LiteLLMProvider(
        cloud_config(name, model or "unset", has_key=bool(key_var and source.get(key_var))),
        api_key_env=key_var,
        timeout_s=120.0,
    )
    try:
        daily = Decimal(clean(source.get("LLM_DAILY_BUDGET_USD")) or "10")
    except InvalidOperation:
        daily = Decimal("10")
    return Router(
        [provider],
        RouterSettings(mode=mode, chains={role: (name,)}),
        budget=BudgetTracker(daily_cap_usd=daily),
    )
