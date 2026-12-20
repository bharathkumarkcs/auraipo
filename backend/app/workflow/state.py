"""P7.1 deal state transitions, role separation, versions and diffs."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime

from app.errors import AppError
from app.review.roles import Action, Role, check_permission


@dataclass(frozen=True)
class TransitionRecord:
    before: str
    after: str
    action: str
    actor_id: str
    at: datetime
    reason: str


@dataclass(frozen=True)
class DealVersion:
    version: str
    state: dict[str, str]
    reason: str
    state_hash: str
    at: datetime


_TRANSITIONS: dict[tuple[str, str], tuple[str, Role | None, Action | None]] = {
    ("CREATED", "upload"): ("INGESTING", Role.MAKER, Action.CREATE_DEAL_OR_UPLOAD),
    ("INGESTING", "parse_done"): ("PARSED", None, None),
    ("PARSED", "extraction_done"): ("EXTRACTED", None, None),
    ("EXTRACTED", "open_exceptions"): ("REVIEW_REQUIRED", None, None),
    ("REVIEW_REQUIRED", "review_complete"): (
        "REVIEWED",
        Role.MAKER,
        Action.ACCEPT_OR_CORRECT_VALUE,
    ),
    ("REVIEWED", "run_calculations"): ("CALCULATED", None, None),
    ("CALCULATED", "run_policy"): ("POLICY_TESTED", None, None),
    ("POLICY_TESTED", "build_note"): ("DRAFT_READY", None, None),
    ("DRAFT_READY", "submit_maker"): (
        "MAKER_APPROVED",
        Role.MAKER,
        Action.SUBMIT_MAKER,
    ),
    ("MAKER_APPROVED", "sign_checker"): (
        "CHECKER_APPROVED",
        Role.CHECKER,
        Action.SIGN_CHECKER,
    ),
    ("CHECKER_APPROVED", "approve"): (
        "IC_READY",
        Role.APPROVER,
        Action.APPROVE_IC_READY,
    ),
    ("MAKER_APPROVED", "reject"): ("DRAFT_READY", Role.CHECKER, Action.SIGN_CHECKER),
    ("CHECKER_APPROVED", "reject"): (
        "DRAFT_READY",
        Role.APPROVER,
        Action.APPROVE_IC_READY,
    ),
}


@dataclass
class DealWorkflow:
    deal_id: str
    state: str = "CREATED"
    history: list[TransitionRecord] = field(default_factory=list)
    versions: list[DealVersion] = field(default_factory=list)
    maker_id: str | None = None
    checker_id: str | None = None
    stale: bool = False

    def transition(
        self,
        action: str,
        role: str,
        actor_id: str,
        at: datetime,
        *,
        preconditions_met: bool = True,
        reason: str = "",
    ) -> TransitionRecord:
        if at.tzinfo is None:
            raise AppError("VALIDATION_ERROR", "Transition timestamp needs timezone")
        if role == Role.AI.value:
            raise AppError("AI_ACTOR_FORBIDDEN", "AI cannot transition a deal")
        if action == "value_changed" and self.state in {
            "REVIEWED",
            "CALCULATED",
            "POLICY_TESTED",
            "DRAFT_READY",
            "MAKER_APPROVED",
            "CHECKER_APPROVED",
            "IC_READY",
        }:
            if role not in {Role.MAKER.value, Role.CHECKER.value} or not reason.strip():
                raise AppError("REASON_REQUIRED", "Human reason required for changed value")
            target = "REVIEW_REQUIRED"
            self.stale = True
            self.maker_id = None
            self.checker_id = None
        else:
            spec = _TRANSITIONS.get((self.state, action))
            if spec is None:
                raise AppError("STATE_INVALID", f"Cannot {action} from {self.state}")
            target, required_role, permission = spec
            if required_role is None:
                if role != "SYSTEM":
                    raise AppError("ROLE_FORBIDDEN", "System transition requires SYSTEM actor")
            else:
                if role != required_role.value:
                    raise AppError("ROLE_FORBIDDEN", f"{action} requires {required_role.value}")
                if permission is not None:
                    check_permission([role], permission)
            if not preconditions_met:
                raise AppError("GATE_OPEN", f"Preconditions not met for {action}")
            if action == "sign_checker" and actor_id == self.maker_id:
                raise AppError("SELF_APPROVAL", "Checker must differ from maker")
            if action == "approve" and actor_id in {self.maker_id, self.checker_id}:
                raise AppError("SELF_APPROVAL", "Approver must differ from maker and checker")
            if action == "reject" and not reason.strip():
                raise AppError("REASON_REQUIRED", "Rejection reason required")
            if action == "submit_maker":
                self.maker_id = actor_id
            if action == "sign_checker":
                self.checker_id = actor_id
        record = TransitionRecord(self.state, target, action, actor_id, at, reason)
        self.state = target
        self.history.append(record)
        return record

    def version(self, state: Mapping[str, str], reason: str, at: datetime) -> DealVersion:
        if not reason.strip() or at.tzinfo is None:
            raise ValueError("Version requires reason and timezone-aware timestamp")
        number = len(self.versions)
        label = "v1.0" if number == 0 else f"v1.{number}"
        copy = dict(state)
        digest = hashlib.sha256(
            json.dumps(copy, sort_keys=True, separators=(",", ":")).encode()
        ).hexdigest()
        result = DealVersion(label, copy, reason, digest, at)
        self.versions.append(result)
        return result


def diff_versions(
    before: DealVersion, after: DealVersion
) -> dict[str, tuple[str | None, str | None]]:
    return {
        key: (before.state.get(key), after.state.get(key))
        for key in sorted(before.state.keys() | after.state.keys())
        if before.state.get(key) != after.state.get(key)
    }
