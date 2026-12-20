"""P4/P5 policy pack approval, compliance execution, and sandbox routes."""

from __future__ import annotations

import dataclasses
import datetime as dt
from decimal import Decimal, InvalidOperation
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query
from fastapi import Path as ApiPath
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.calc.engine import Fact, evaluate
from app.db import get_db
from app.errors import AppError
from app.models.base import new_uuid, utc_now
from app.models.policy import (
    ComplianceResult,
    ComplianceRun,
    ExposureSnapshot,
    PolicyPack,
    PolicyRule,
)
from app.models.review import User
from app.policy.bank_figure_store import (
    audited_figure_keys,
    bank_rows,
    latest_bank_figures,
    latest_exposure,
)
from app.policy.catalog import (
    PACKS_DIR,
    PackSource,
    PolicyCatalogError,
    load_policy_catalog,
)
from app.policy.derived_inputs import AnnualFact, derive_public_inputs
from app.policy.engine import (
    BANK_EXTRACT,
    EVALUATED_STATUSES,
    PUBLIC_REFERENCE,
    Input,
    Pack,
    Rule,
    Verdict,
    aggregate_status,
    evaluate_pack,
    load_pack,
    maximum_permissible,
    required_inputs,
    sandbox_headroom,
    what_would_flip,
)
from app.policy.public_sources import source_summary
from app.review.roles import Action, ensure_distinct_actor, require_action
from app.workflow.deal_access import (
    ID_PATTERN,
    AcceptedFactRecord,
    load_accepted_facts,
    record_audit_event,
    require_deal_access,
    require_human_action,
)
from app.workflow.freshness import (
    latest_metrics,
    snapshot_access_state,
    stale_metric_ids,
)

router = APIRouter(prefix="/api/v1", tags=["policy"])

_DealIdPath = Annotated[str, ApiPath(min_length=1, max_length=64, pattern=ID_PATTERN)]
_PackIdPath = Annotated[str, ApiPath(min_length=1, max_length=64, pattern=ID_PATTERN)]
_RunIdPath = Annotated[str, ApiPath(min_length=1, max_length=64, pattern=ID_PATTERN)]

_PACK_FILE = PACKS_DIR / "brief_stated.yaml"
_EVALUATED_STATUSES = EVALUATED_STATUSES
_BANK_EXTRACT_REASON = (
    "bank policy words read from its extract; a person at the bank confirms them before any"
    " conclusion"
)
_PUBLIC_STATUS_REASON = "public regulation reference, not the bank's approved policy"
_OVERLAY_RULE = "LOCAL_POLICY_OVERLAY"
_DEFAULT_RATING_SCALE: tuple[str, ...] = (
    "AAA",
    "AA+",
    "AA",
    "AA-",
    "A+",
    "A",
    "A-",
    "BBB+",
    "BBB",
    "BBB-",
    "BB+",
    "BB",
    "BB-",
    "B+",
    "B",
    "B-",
    "C",
    "D",
)


class ComplianceRunBody(BaseModel):
    policy_pack_id: str | None = Field(
        default=None, min_length=1, max_length=64, pattern=ID_PATTERN
    )
    has_allotment: bool = False
    as_of_date: dt.date | None = None


class SandboxBody(BaseModel):
    proposed_amount: str = Field(min_length=1, max_length=32, pattern=r"^\d+(?:\.\d+)?$")
    limits: dict[str, str | None] = Field(default_factory=dict, max_length=20)


def _yaml_pack_rules() -> tuple[Pack | None, dict[str, Rule]]:
    if not _PACK_FILE.exists():
        return None, {}
    loaded = load_pack(_PACK_FILE)
    return loaded, {rule.rule_key: rule for rule in loaded.rules}


def _policy_catalog() -> dict[str, PackSource]:
    try:
        return load_policy_catalog()
    except PolicyCatalogError as exc:
        raise AppError("VALIDATION_ERROR", str(exc)) from None


def _ensure_default_pack(db: Session, board: str, source: PackSource | None) -> PolicyPack:
    query = select(PolicyPack).where(
        PolicyPack.board == board, PolicyPack.status != PUBLIC_REFERENCE
    )
    if source is not None and source.kind == "overlay":
        query = query.where(PolicyPack.name == source.pack.pack, PolicyPack.sha256 == source.sha256)
    elif source is not None:
        # An earlier overlay may share the name of the committed default.
        query = query.where(
            ~select(PolicyRule.id)
            .where(
                PolicyRule.pack_id == PolicyPack.id,
                PolicyRule.description == _OVERLAY_RULE,
            )
            .exists()
        )
    existing = db.scalar(query.order_by(PolicyPack.version.desc(), PolicyPack.created_at.desc()))
    if existing is not None:
        return existing
    if source is None or source.pack.board != board:
        raise AppError("NOT_FOUND", f"No policy pack is configured for {board}")
    return _insert_pack(db, source)


def _ensure_catalog_pack(db: Session, source: PackSource) -> PolicyPack:
    """The stored row for exactly this committed pack file, created on first use."""
    existing = db.scalar(
        select(PolicyPack)
        .where(PolicyPack.name == source.pack.pack, PolicyPack.sha256 == source.sha256)
        .order_by(PolicyPack.created_at.desc())
    )
    return existing if existing is not None else _insert_pack(db, source)


def _insert_pack(db: Session, source: PackSource) -> PolicyPack:
    board = source.pack.board
    loaded = source.pack
    overlay = source.kind == "overlay"
    pack_id = new_uuid()
    pack_row = PolicyPack(
        id=pack_id,
        name=loaded.pack,
        board=board,
        version=1,
        status=loaded.status,
        created_by=loaded.author or "system",
        approved_by=loaded.approved_by,
        sha256=source.sha256,
    )
    db.add(pack_row)
    db.flush()

    for rule in loaded.rules:
        input_ref = (
            rule.input
            or rule.tier_input
            or (rule.checks[0].input if rule.checks else rule.rule_key)
        )
        op = rule.operator or (rule.checks[0].operator if rule.checks else "GTE")
        db.add(
            PolicyRule(
                id=new_uuid(),
                pack_id=pack_id,
                rule_key=rule.rule_key,
                clause_ref="TO_BE_MAPPED" if overlay else rule.clause_ref,
                description=_OVERLAY_RULE if overlay else "",
                input_ref=input_ref,
                operator=op,
                threshold=(
                    rule.threshold if not overlay and isinstance(rule.threshold, Decimal) else None
                ),
            )
        )
    db.flush()
    return pack_row


def _to_domain_pack(
    pack_row: PolicyPack,
    rule_rows: list[PolicyRule],
    source: PackSource | None,
) -> tuple[Pack, dict[str, PolicyRule]]:
    if source is not None and source.kind == "overlay":
        return source.pack, {row.rule_key: row for row in rule_rows}
    if any(row.description == _OVERLAY_RULE for row in rule_rows):
        raise AppError("STATE_INVALID", "The pinned local policy file is missing or has changed")
    yaml_pack, yaml_rules = _yaml_pack_rules()
    if source is not None:
        yaml_pack = source.pack
        yaml_rules = {rule.rule_key: rule for rule in source.pack.rules}
    rating_scale = yaml_pack.rating_scale if yaml_pack is not None else _DEFAULT_RATING_SCALE
    domain_rules: list[Rule] = []
    by_key: dict[str, PolicyRule] = {}
    for row in rule_rows:
        by_key[row.rule_key] = row
        base = yaml_rules.get(row.rule_key)
        if base is not None and base.tiers:
            domain_rules.append(dataclasses.replace(base, clause_ref=row.clause_ref))
        elif base is not None:
            domain_rules.append(
                Rule(
                    rule_key=row.rule_key,
                    clause_ref=row.clause_ref,
                    input=base.input or row.input_ref,
                    operator=base.operator or row.operator,
                    threshold=(base.threshold if base.threshold is not None else row.threshold),
                    checks=base.checks,
                    combine=base.combine,
                    phase=base.phase,
                    stale_after_days=base.stale_after_days,
                    requires=base.requires,
                    scope=base.scope,
                    conditional_if=base.conditional_if,
                    attestation=(
                        base.attestation if pack_row.status == PUBLIC_REFERENCE else False
                    ),
                )
            )
        else:
            domain_rules.append(
                Rule(
                    rule_key=row.rule_key,
                    clause_ref=row.clause_ref,
                    input=row.input_ref,
                    operator=row.operator,
                    threshold=row.threshold,
                )
            )
    pack = Pack(
        pack=pack_row.name,
        version=str(pack_row.version),
        status=pack_row.status,
        board=pack_row.board,
        rules=tuple(domain_rules),
        rating_scale=rating_scale,
        author=pack_row.created_by,
        approved_by=pack_row.approved_by,
        bank_inputs_pending=bool(
            yaml_pack and yaml_pack.bank_inputs_pending and pack_row.name == yaml_pack.pack
        ),
    )
    return pack, by_key


def _build_policy_inputs(
    db: Session,
    deal_id: str,
    accepted: list[AcceptedFactRecord],
) -> tuple[dict[str, Input], dict[str, dict[str, Any]]]:
    inputs: dict[str, Input] = {}
    evidence_meta: dict[str, dict[str, Any]] = {}

    pat_annual: list[tuple[str, AcceptedFactRecord]] = []
    annual: list[AnnualFact] = []
    for rec in sorted(accepted, key=lambda r: r.period_key):
        val: Decimal | str | None = (
            rec.value_decimal if rec.value_decimal is not None else rec.value_text
        )
        if val is None:
            continue
        ev_id = rec.accepted_value_id
        inputs[rec.field_key] = Input(
            value=val,
            evidence_id=ev_id,
            state=rec.state,
            as_on_date=rec.as_on_date,
        )
        evidence_meta[ev_id] = {
            "accepted_value_id": rec.accepted_value_id,
            "candidate_id": rec.candidate_id,
            "field_key": rec.field_key,
            "period_key": rec.period_key,
            "document_id": rec.document_id,
            "pdf_page_index": rec.pdf_page_index,
            "printed_page_label": rec.printed_page_label,
        }
        if rec.period_kind == "FULL_YEAR" and rec.value_decimal is not None:
            annual.append(
                AnnualFact(rec.field_key, rec.period_key, rec.value_decimal, ev_id, rec.state)
            )
        if rec.field_key in {"fin.pat", "pat"} and rec.value_decimal is not None:
            if rec.period_kind == "STUB":
                inputs["fin.pat_latest_stub"] = Input(
                    value=rec.value_decimal,
                    evidence_id=ev_id,
                    state=rec.state,
                    as_on_date=rec.as_on_date,
                )
            elif (
                rec.period_kind == "FULL_YEAR"
                and rec.basis == "RESTATED"
                and rec.scope == "CONSOLIDATED"
            ):
                pat_annual.append((rec.period_key, rec))

    if len(pat_annual) >= 3:
        last_three = pat_annual[-3:]
        pat_vals = tuple(
            item.value_decimal for _, item in last_three if item.value_decimal is not None
        )
        if len(pat_vals) == 3:
            last_ev = last_three[-1][1].accepted_value_id
            worst_state = "ACCEPTED"
            for _, item in last_three:
                if item.state != "ACCEPTED":
                    worst_state = item.state
                    break
            inputs["calc.profit_metric"] = Input(
                value=(pat_vals[0], pat_vals[1], pat_vals[2]),
                evidence_id=last_ev,
                state=worst_state,
                as_on_date=last_three[-1][1].as_on_date,
            )

    stale = stale_metric_ids(db, deal_id, accepted)
    distinct_formulas: set[str] = set()
    for mrun in latest_metrics(db, deal_id):
        calc_key = f"calc.{mrun.formula_key}"
        if calc_key in distinct_formulas:
            continue
        distinct_formulas.add(calc_key)
        if mrun.status != "OK":
            inputs[calc_key] = Input(value=None, evidence_id=mrun.id, state=mrun.status)
            continue
        if calc_key not in inputs and mrun.result_decimal is not None:
            ev_id = f"metric:{mrun.id}"
            inputs[calc_key] = Input(
                value=mrun.result_decimal,
                evidence_id=ev_id,
                state="STALE_INPUT" if mrun.id in stale else "ACCEPTED",
            )
            evidence_meta[ev_id] = {
                "metric_id": mrun.id,
                "formula_id": mrun.formula_key,
                "period": mrun.period,
            }

    snapshot = latest_exposure(db, deal_id)
    if snapshot is not None:
        ev_id = f"snapshot:{snapshot.id}"
        inputs.setdefault(
            "pol.exposure_as_on_date",
            Input(
                value=snapshot.as_on_date.isoformat(),
                evidence_id=ev_id,
                # Until acquisition time is recorded, downstream limits must require review.
                state=snapshot_access_state(getattr(snapshot, "accessed_at", None)),
                as_on_date=snapshot.as_on_date,
            ),
        )
        evidence_meta[ev_id] = {
            "snapshot_id": snapshot.id,
            "as_on_date": snapshot.as_on_date.isoformat(),
            "access_state": snapshot_access_state(getattr(snapshot, "accessed_at", None)),
        }
    figures = latest_bank_figures(db, deal_id)
    if figures is not None:
        figures_ev = f"snapshot:{figures.id}"
        evidence_meta.setdefault(
            figures_ev,
            {"snapshot_id": figures.id, "as_on_date": figures.as_on_date.isoformat()},
        )
        _add_bank_figures(inputs, figures, figures_ev, audited_figure_keys(db, figures))

    for key, derived in derive_public_inputs(inputs, annual).items():
        if key in inputs:
            continue
        inputs[key] = derived
        parts = derived.evidence_id.split(":", 2)[-1].split("|")
        evidence_meta[derived.evidence_id] = {
            "derived": key,
            "from": [evidence_meta.get(part, {"evidence_id": part}) for part in parts],
        }

    return inputs, evidence_meta


def _add_bank_figures(
    inputs: dict[str, Input],
    snapshot: ExposureSnapshot,
    ev_id: str,
    audited: frozenset[str],
) -> None:
    """Bank figures from the dated snapshot, as `bank.*` inputs.

    A figure a person entered through the audited route (its audit event matches) is accepted;
    any other figure follows the snapshot's access state, so a person reviews it.
    """
    snapshot_state = snapshot_access_state(getattr(snapshot, "accessed_at", None))
    for key, row in bank_rows(snapshot).items():
        raw = row.get("value")
        if not isinstance(raw, str):
            continue
        try:
            value = Decimal(raw)
        except InvalidOperation:
            continue
        if not value.is_finite():
            continue
        state = "ACCEPTED" if key in audited else snapshot_state
        inputs.setdefault(
            key,
            Input(
                value=value,
                evidence_id=ev_id,
                state=state,
                as_on_date=snapshot.as_on_date,
            ),
        )


def _format_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return str(val)
    if isinstance(val, tuple):
        return [_format_value(item) for item in val]
    return val


def _quote_review_data(clause_ref: str) -> dict[str, str | bool]:
    source = source_summary(clause_ref)
    if source is None:
        return {
            "quote_status": "TO_BE_MAPPED",
            "quote_needs_person": True,
            "quote_review_message": "quote needs a person to check",
        }
    return {
        "quote_status": str(source["quote_status"]),
        "quote_needs_person": bool(source["quote_needs_person"]),
        "quote_review_message": str(source["quote_review_message"]),
    }


@router.get("/policy-packs")
def list_policy_packs(
    db: Annotated[Session, Depends(get_db)],
    _actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    limit: int = Query(default=50, ge=1, le=200),
) -> dict[str, Any]:
    """List policy packs, including the committed public-regulation reference packs."""
    registered = False
    for source in _policy_catalog().values():
        if source.kind == "committed" and source.pack.status == PUBLIC_REFERENCE:
            before = db.scalar(
                select(PolicyPack.id).where(
                    PolicyPack.name == source.pack.pack,
                    PolicyPack.sha256 == source.sha256,
                )
            )
            if before is None:
                _ensure_catalog_pack(db, source)
                registered = True
    if registered:
        db.commit()
    packs = db.scalars(select(PolicyPack).order_by(PolicyPack.created_at.desc()).limit(limit)).all()
    return make_envelope(
        {
            "items": [
                {
                    "pack_id": p.id,
                    "name": p.name,
                    "board": p.board,
                    "version": p.version,
                    "status": p.status,
                    "approved_by": p.approved_by,
                    "pack_approval_status": _pack_approval_label(p.status, p.approved_by),
                    "sha256": p.sha256,
                }
                for p in packs
            ]
        }
    )


@router.post("/policy-packs/{pack_id}/approve")
def approve_policy_pack(
    pack_id: _PackIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.APPROVE_POLICY_PACK))],
) -> dict[str, Any]:
    """Approve a DRAFT policy pack (POLICY_OWNER only, distinct from author)."""
    require_human_action(actor, Action.APPROVE_POLICY_PACK)
    pack = db.get(PolicyPack, pack_id)
    if pack is None:
        raise AppError("NOT_FOUND", "Policy pack not found", ref=pack_id)
    if pack.status == "BRIEF_STATED":
        raise AppError(
            "STATE_INVALID",
            "Brief-stated pack cannot be approved as bank policy",
            ref=pack_id,
        )
    if pack.status == PUBLIC_REFERENCE:
        raise AppError(
            "STATE_INVALID",
            "A public regulation reference pack cannot be approved as bank policy",
            ref=pack_id,
        )
    if pack.status == "APPROVED":
        raise AppError("STATE_INVALID", "Policy pack is already approved", ref=pack_id)
    if db.scalar(
        select(PolicyRule.id)
        .where(PolicyRule.pack_id == pack_id, PolicyRule.description == _OVERLAY_RULE)
        .limit(1)
    ):
        raise AppError(
            "STATE_INVALID",
            "Local policy approval must be recorded in its policy file",
            ref=pack_id,
        )
    draft, _ = _yaml_pack_rules()
    if draft is not None and draft.bank_inputs_pending and pack.name == draft.pack:
        raise AppError("STATE_INVALID", "Bank policy inputs are still required", ref=pack_id)
    ensure_distinct_actor(
        acting_user_id=actor.id,
        prior_user_id=pack.created_by,
        context="policy_pack_approval",
    )
    prior_status = pack.status
    pack.status = "APPROVED"
    pack.approved_by = actor.id
    pack.approved_at = utc_now()
    db.commit()

    audit_seq = record_audit_event(
        db,
        deal_id="policy-pack",
        actor_id=actor.id,
        actor_kind="USER",
        action="POLICY_PACK_APPROVED",
        ref_type="policy_pack",
        ref_id=pack.id,
        before_json={"status": prior_status},
        after_json={
            "status": "APPROVED",
            "approved_by": actor.id,
            "version": pack.version,
        },
        reason="Policy pack approved by Policy Owner",
    )
    return make_envelope(
        {
            "pack_id": pack.id,
            "name": pack.name,
            "version": pack.version,
            "status": pack.status,
            "approved_by": pack.approved_by,
            "audit_seq": audit_seq,
        }
    )


@router.post("/deals/{deal_id}/compliance/run")
def run_deal_compliance(
    deal_id: _DealIdPath,
    body: ComplianceRunBody,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.RUN_PIPELINE))],
) -> dict[str, Any]:
    """Evaluate all policy rules for a deal against ACCEPTED facts and persist results."""
    require_human_action(actor, Action.RUN_PIPELINE)
    deal = require_deal_access(db, deal_id, actor)

    catalog = _policy_catalog()
    if body.policy_pack_id is not None:
        pack_row = db.get(PolicyPack, body.policy_pack_id)
        if pack_row is None:
            raise AppError("NOT_FOUND", "Policy pack not found", ref=body.policy_pack_id)
    elif deal.policy_pack_id is not None:
        pinned = db.get(PolicyPack, deal.policy_pack_id)
        if pinned is None:
            raise AppError("NOT_FOUND", "Policy pack not found", ref=deal.policy_pack_id)
        current = catalog.get(pinned.name)
        if (
            current is not None
            and current.sha256 != pinned.sha256
            and current.pack.board == deal.board
        ):
            pack_row = _ensure_default_pack(db, deal.board, current)
        else:
            pack_row = pinned
    else:
        pack_row = _ensure_default_pack(db, deal.board, catalog.get(f"AU_IPO_{deal.board}"))
    latest = catalog.get(pack_row.name)
    refreshed_from: str | None = None
    if (
        pack_row.status == PUBLIC_REFERENCE
        and latest is not None
        and latest.kind == "committed"
        and latest.sha256 != pack_row.sha256
    ):
        # The committed public pack file changed: run the current version and say so.
        refreshed_from = pack_row.id
        pack_row = _ensure_catalog_pack(db, latest)

    selected = catalog.get(pack_row.name)
    source = selected if selected is not None and selected.sha256 == pack_row.sha256 else None
    provenance = {
        "policy_pack_source": source.kind if source is not None else "database",
        "policy_pack_file": source.filename if source is not None else None,
    }

    rule_rows = list(
        db.scalars(
            select(PolicyRule)
            .where(PolicyRule.pack_id == pack_row.id)
            .order_by(PolicyRule.rule_key.asc())
        ).all()
    )
    if not rule_rows:
        raise AppError("VALIDATION_ERROR", "Policy pack contains no rules", ref=pack_row.id)

    domain_pack, rule_row_map = _to_domain_pack(pack_row, rule_rows, source)
    accepted = load_accepted_facts(db, deal_id)
    inputs, evidence_meta = _build_policy_inputs(db, deal_id, accepted)
    as_of = body.as_of_date or utc_now().date()
    verdicts = evaluate_pack(
        domain_pack,
        inputs,
        board=deal.board,
        as_of=as_of,
        has_allotment=body.has_allotment,
    )

    run_id = new_uuid()
    comp_run = ComplianceRun(id=run_id, deal_id=deal_id, pack_id=pack_row.id)
    db.add(comp_run)
    db.flush()

    rule_lookup = {rule.rule_key: rule for rule in domain_pack.rules}
    formatted_results: list[dict[str, Any]] = []
    for v in verdicts:
        r_row = rule_row_map[v.rule_key]
        actual_dec = v.actual if isinstance(v.actual, Decimal) else None
        thresh_dec: Decimal | None = None
        if isinstance(v.threshold, Decimal):
            thresh_dec = v.threshold

        ev_list = [evidence_meta[eid] for eid in v.inputs if eid in evidence_meta]
        if not ev_list and v.inputs:
            ev_list = [{"evidence_id": eid} for eid in v.inputs]

        flip_info: dict[str, Any] | None = None
        domain_rule = rule_lookup[v.rule_key]
        if (
            actual_dec is not None
            and v.verdict in {"PASS", "FAIL", "CONDITIONAL"}
            and domain_rule.threshold is not None
            and domain_rule.operator in {"GTE", "GT", "LTE", "LT", "EQ", "NE"}
        ):
            boundary = what_would_flip(domain_rule, actual_dec, quantum=Decimal("0.01"))
            flip_info = {"boundary": str(boundary), "quantum": "0.01"}

        max_perm: dict[str, Any] | None = None
        if (
            v.rule_key == "IPO.BANK_HOLDING.001"
            and domain_pack.status in _EVALUATED_STATUSES
            and "post_issue_shares" in inputs
            and isinstance(v.threshold, Decimal)
        ):
            shares_in = inputs["post_issue_shares"]
            if isinstance(shares_in.value, Decimal) and shares_in.state == "ACCEPTED":
                fm26 = evaluate(
                    "FM-26",
                    {
                        "post_issue_shares": Fact(
                            shares_in.value, shares_in.evidence_id, unit="SHARES"
                        ),
                        "limit_pct": Fact(
                            v.threshold, "policy:IPO.BANK_HOLDING.001", unit="PERCENT"
                        ),
                    },
                    strict=domain_rule.operator == "LT",
                )
                if isinstance(fm26.value, Decimal):
                    max_perm = {"shares": str(fm26.value)}

        missing_inputs = [
            name
            for name in required_inputs(domain_rule, inputs)
            if name not in inputs or inputs[name].value is None
        ]

        db.add(
            ComplianceResult(
                id=new_uuid(),
                run_id=run_id,
                rule_id=r_row.id,
                actual_decimal=actual_dec,
                threshold_decimal=(
                    thresh_dec if provenance["policy_pack_source"] != "overlay" else None
                ),
                verdict=v.verdict,
                reason_code=v.reason or "OK",
                inputs_json={
                    "evidence": ev_list,
                    "inputs": list(v.inputs),
                    "missing_inputs": missing_inputs,
                    **_verdict_extras(v),
                    "policy_pack_name": domain_pack.pack,
                    "policy_pack_status": domain_pack.status,
                    **provenance,
                },
            )
        )
        formatted_results.append(
            {
                "rule_key": v.rule_key,
                "clause_ref": v.clause_ref,
                "verdict": v.verdict,
                "reason_code": v.reason or "OK",
                "actual": _format_value(v.actual),
                "threshold": _format_value(v.threshold),
                "evidence": ev_list,
                "missing_inputs": missing_inputs,
                "pack_version": v.pack_version,
                "policy_pack_name": domain_pack.pack,
                "policy_pack_status": domain_pack.status,
                "engine_version": v.engine_version,
                "flip": flip_info,
                "max_permissible": max_perm,
                "source": source_summary(v.clause_ref),
                **_quote_review_data(v.clause_ref),
                **_verdict_extras(v),
            }
        )

    db.commit()
    audit_seq = record_audit_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action="COMPLIANCE_RUN",
        ref_type="compliance_run",
        ref_id=run_id,
        after_json={
            "pack_id": pack_row.id,
            "pack_status": pack_row.status,
            **provenance,
            "verdicts": {item["rule_key"]: item["verdict"] for item in formatted_results},
        },
        reason=f"Compliance run against pack {pack_row.name} v{pack_row.version}",
        rule_version=str(pack_row.version),
    )
    return make_envelope(
        {
            "run_id": run_id,
            "deal_id": deal_id,
            "policy_pack_id": pack_row.id,
            "policy_pack_name": domain_pack.pack,
            "policy_pack_status": pack_row.status,
            "pack_approval_status": _pack_approval_label(pack_row.status, pack_row.approved_by),
            "status": aggregate_status(verdicts, pack_status=domain_pack.status),
            "status_reason": _status_reason(domain_pack.status),
            "policy_pack_refreshed_from": refreshed_from,
            "approval_route": _approval_route(domain_pack),
            **provenance,
            "results": formatted_results,
            "audit_seq": audit_seq,
        },
        rule_version=str(pack_row.version),
    )


def _pack_approval_label(status: str, approved_by: str | None) -> str:
    if status == "APPROVED" and approved_by:
        return "pack: approved by bank"
    return "pack: not approved by bank"


def _approval_route(pack: Pack) -> dict[str, str]:
    route = {
        "committee": "TO_BE_MAPPED",
        "final_approver": "TO_BE_MAPPED",
        "deviation_allowed": "NOT_YET_TESTABLE",
    }
    if pack.approval_route:
        route.update(pack.approval_route)
    return route


def _verdict_extras(v: Verdict) -> dict[str, Any]:
    """Policy words, conflicting readings, limit figures and stop-loss figures of one result."""
    return {
        "quote": v.quote,
        "alternatives": [
            {
                "label": label,
                "verdict": verdict,
                "reason_code": reason or "OK",
                "limit": (
                    {key: _format_value(value) for key, value in limits.items()} if limits else None
                ),
            }
            for (label, verdict, reason), limits in zip(
                v.alternatives,
                v.alternative_limits or (None,) * len(v.alternatives),
                strict=True,
            )
        ],
        "limit": (
            {key: _format_value(value) for key, value in v.limit.items()} if v.limit else None
        ),
        "detail": (
            {key: _format_value(value) for key, value in v.detail.items()} if v.detail else None
        ),
    }


def _status_reason(status: str) -> str | None:
    if status == BANK_EXTRACT:
        return _BANK_EXTRACT_REASON
    if status == "BRIEF_STATED":
        return "policy extract not mapped"
    if status == PUBLIC_REFERENCE:
        return _PUBLIC_STATUS_REASON
    return None


@router.get("/compliance-runs/{run_id}")
def get_compliance_run(
    run_id: _RunIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Retrieve stored compliance run results and evidence."""
    comp_run = db.get(ComplianceRun, run_id)
    if comp_run is None:
        raise AppError("NOT_FOUND", "Compliance run not found", ref=run_id)
    require_deal_access(db, comp_run.deal_id, actor)
    return make_envelope(_stored_run_payload(db, comp_run))


@router.get("/deals/{deal_id}/compliance-runs/latest")
def get_latest_compliance_run(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """The deal's most recent stored compliance run, or an empty result when none has run."""
    require_deal_access(db, deal_id, actor)
    comp_run = db.scalars(
        select(ComplianceRun)
        .where(ComplianceRun.deal_id == deal_id)
        .order_by(ComplianceRun.created_at.desc(), ComplianceRun.id.desc())
        .limit(1)
    ).first()
    if comp_run is None:
        return make_envelope({"run_id": None, "results": []})
    return make_envelope(_stored_run_payload(db, comp_run))


def _stored_run_payload(db: Session, comp_run: ComplianceRun) -> dict[str, Any]:
    run_id = comp_run.id
    rows = db.scalars(select(ComplianceResult).where(ComplianceResult.run_id == run_id)).all()
    rule_ids = [r.rule_id for r in rows]
    rules = (
        {r.id: r for r in db.scalars(select(PolicyRule).where(PolicyRule.id.in_(rule_ids))).all()}
        if rule_ids
        else {}
    )
    items = []
    for res in rows:
        rule = rules.get(res.rule_id)
        items.append(
            {
                "rule_key": rule.rule_key if rule is not None else res.rule_id,
                "clause_ref": rule.clause_ref if rule is not None else "TO_BE_MAPPED",
                "verdict": res.verdict,
                "reason_code": res.reason_code,
                "actual": (str(res.actual_decimal) if res.actual_decimal is not None else None),
                "threshold": (
                    str(res.threshold_decimal) if res.threshold_decimal is not None else None
                ),
                "evidence": res.inputs_json.get("evidence", []),
                "missing_inputs": res.inputs_json.get("missing_inputs", []),
                "policy_pack_name": res.inputs_json.get("policy_pack_name"),
                "policy_pack_status": res.inputs_json.get("policy_pack_status"),
                "source": source_summary(rule.clause_ref if rule is not None else None),
                **_quote_review_data(rule.clause_ref if rule is not None else ""),
                "quote": res.inputs_json.get("quote"),
                "alternatives": res.inputs_json.get("alternatives", []),
                "limit": res.inputs_json.get("limit"),
                "detail": res.inputs_json.get("detail"),
            }
        )
    pack_row = db.get(PolicyPack, comp_run.pack_id)
    return {
        "run_id": comp_run.id,
        "deal_id": comp_run.deal_id,
        "pack_id": comp_run.pack_id,
        "pack_approval_status": _pack_approval_label(
            pack_row.status if pack_row is not None else "",
            pack_row.approved_by if pack_row is not None else None,
        ),
        "policy_pack_source": (rows[0].inputs_json.get("policy_pack_source") if rows else None),
        "policy_pack_file": (rows[0].inputs_json.get("policy_pack_file") if rows else None),
        "results": items,
    }


@router.post("/deals/{deal_id}/sandbox")
def run_policy_sandbox(
    deal_id: _DealIdPath,
    body: SandboxBody,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.RUN_PIPELINE))],
) -> dict[str, Any]:
    """Compute illustrative headroom only; never returns an investment recommendation."""
    require_human_action(actor, Action.RUN_PIPELINE)
    require_deal_access(db, deal_id, actor)

    proposed = Decimal(body.proposed_amount)
    limits: dict[str, Decimal | None] = {
        key: (Decimal(val) if val is not None else None) for key, val in body.limits.items()
    }
    max_res = maximum_permissible(limits)
    after = sandbox_headroom(limits, proposed)
    return make_envelope(
        {
            "deal_id": deal_id,
            "illustrative_only": True,
            "proposed_amount": str(proposed),
            "maximum_permissible": {
                "status": max_res.status,
                "amount": str(max_res.amount) if max_res.amount is not None else None,
                "binding_limit": max_res.binding_limit,
                "blocked_limits": list(max_res.blocked_limits),
            },
            "remaining_headroom": {
                k: (str(v) if v is not None else None) for k, v in after.items()
            },
        }
    )
