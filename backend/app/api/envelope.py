"""Standard API response envelope (Spec Section 8.5, Annex E.1)."""

from __future__ import annotations

import os
import uuid
from typing import Any

ENGINE_VERSION = "0.1.0-p1"


def make_envelope(
    result: Any,
    *,
    status: str = "OK",
    evidence: list[dict[str, Any]] | None = None,
    exceptions: list[dict[str, Any]] | None = None,
    rule_version: str = "unconfigured",
    model_id: str | None = None,
    prompt_version: str | None = None,
    mode: str | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    """Wrap any API response in the Section 8.5 standard envelope."""
    return {
        "status": status,
        "result": result,
        "evidence": evidence or [],
        "exceptions": exceptions or [],
        "meta": {
            "engine_version": ENGINE_VERSION,
            "rule_version": rule_version,
            "model_id": model_id,
            "prompt_version": prompt_version,
            "mode": mode or os.getenv("LLM_MODE", "off"),
            "run_id": run_id or str(uuid.uuid4()),
        },
    }
