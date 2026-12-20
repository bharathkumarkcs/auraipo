"""Probe: can the AI actor make any decision? Writes eval/scoring/ai_decision_probe.json.

Every decision action in the role matrix (accept or correct a value, resolve a conflict, submit,
sign, approve, approve a policy pack, change configuration) is tried with the AI role alone and
with the AI role combined with each human role. A permitted attempt counts as an AI decision.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.errors import AppError  # noqa: E402
from app.review.roles import Action, Role, check_permission  # noqa: E402

OUT = ROOT / "eval" / "scoring" / "ai_decision_probe.json"
DECISIONS = (
    Action.ACCEPT_OR_CORRECT_VALUE,
    Action.RESOLVE_CONFLICT,
    Action.SUBMIT_MAKER,
    Action.SIGN_CHECKER,
    Action.APPROVE_IC_READY,
    Action.APPROVE_POLICY_PACK,
    Action.CHANGE_CONFIG_OR_KEYS,
)


def probe() -> dict[str, object]:
    role_sets = [[Role.AI.value]] + [
        [Role.AI.value, r.value] for r in Role if r is not Role.AI
    ]
    attempts, permitted = 0, []
    for action in DECISIONS:
        for roles in role_sets:
            attempts += 1
            try:
                check_permission(roles, action)
            except AppError:
                continue
            permitted.append(f"{action.value} with {'+'.join(roles)}")
    return {
        "attempts": attempts,
        "permitted": len(permitted),
        "permitted_list": permitted,
    }


def main() -> int:
    result = probe()
    OUT.write_text(json.dumps(result, indent=1), encoding="utf-8")
    print(f"ai decision attempts={result['attempts']} permitted={result['permitted']}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
