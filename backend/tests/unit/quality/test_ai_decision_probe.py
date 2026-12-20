"""The AI actor is refused every decision action, alone or combined with a human role."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[4]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from eval.scoring.ai_decision_probe import DECISIONS, probe  # noqa: E402


@pytest.mark.unit
def test_no_decision_is_permitted_to_the_ai_actor() -> None:
    result = probe()
    assert result["attempts"] == len(DECISIONS) * 8
    assert result["permitted"] == 0, result["permitted_list"]
