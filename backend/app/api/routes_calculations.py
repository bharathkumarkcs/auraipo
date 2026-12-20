"""P4 calculation execution and lineage API routes (ACCEPTED facts only)."""

from __future__ import annotations

import datetime as dt
from collections import Counter
from dataclasses import replace
from decimal import Decimal
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Path, Query
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate
from app.db import get_db
from app.errors import AppError
from app.models.base import new_uuid
from app.models.calc import MetricInput, MetricRun
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.review import User
from app.review.roles import Action, require_action
from app.workflow.deal_access import (
    ID_PATTERN,
    AcceptedFactRecord,
    load_accepted_facts,
    record_audit_event,
    require_deal_access,
    require_human_action,
)
from app.workflow.freshness import stale_metric_ids

router = APIRouter(prefix="/api/v1", tags=["calculations"])

_DealIdPath = Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)]
_MetricIdPath = Annotated[str, Path(min_length=1, max_length=64, pattern=ID_PATTERN)]

_DEFAULT_FORMULAS: tuple[str, ...] = (
    "FM-02",
    "FM-03",
    "FM-04",
    "FM-08",
    "FM-10",
    "FM-15",
    "FM-16",
    "FM-17",
    "FM-18",
    "FM-21",
    "FM-22",
    "FM-24",
    "FM-25",
    "FM-26",
    "FM-28",
    "FM-29",
    "FM-31",
)

_OPERAND_KEYS: dict[str, tuple[str, ...]] = {
    "rev": ("rev", "fin.revenue_from_operations"),
    "rev_prior": ("rev_prior",),
    "pbt": ("pbt", "fin.pbt"),
    "pat": ("pat", "fin.pat"),
    "pat_prior": ("pat_prior",),
    "revenue": ("revenue", "fin.revenue_from_operations"),
    "finance_costs": ("finance_costs", "fin.finance_costs"),
    "depreciation_amortisation": (
        "depreciation_amortisation",
        "fin.depreciation_amortisation",
    ),
    "other_income": ("other_income", "fin.other_income"),
    "ebitda": ("ebitda", "fin.ebitda"),
    "ebit": ("ebit", "fin.ebit"),
    "net_worth": ("net_worth", "bs.total_equity"),
    "net_worth_prior": ("net_worth_prior",),
    "total_equity": ("total_equity", "bs.total_equity"),
    "borrowings_total": ("borrowings_total", "bs.long_term_borrowings"),
    "current_assets": ("current_assets", "bs.total_current_assets"),
    "current_liabilities": ("current_liabilities", "bs.total_current_liabilities"),
    "trade_receivables": ("trade_receivables", "bs.trade_receivables"),
    "inventories": ("inventories", "bs.inventories"),
    "trade_payables": ("trade_payables", "bs.trade_payables"),
    "cost_of_materials": ("cost_of_materials", "fin.cost_of_materials"),
    "days_in_period": ("days_in_period",),
    "post_issue_shares": (
        "post_issue_shares",
        "issue.post_offer_shares",
        "cap.post_issue_shares",
    ),
    "pre_issue_shares": (
        "pre_issue_shares",
        "issue.pre_offer_shares",
        "cap.pre_issue_shares",
    ),
    "eps_diluted": (
        "eps_diluted",
        "fin.eps_diluted",
        "valuation.eps_diluted_weighted_avg",
    ),
    "nav_per_share": (
        "nav_per_share",
        "valuation.nav_per_share",
        "ratio.nav_per_share_disclosed",
    ),
    "market_cap": ("market_cap", "calc.FM-16"),
    "cash_equivalents": ("cash_equivalents", "bs.cash_and_bank"),
    "ev": ("ev", "calc.FM-19"),
    "fresh_shares": ("fresh_shares", "issue.fresh_shares"),
    "ofs_shares": ("ofs_shares", "issue.ofs_shares"),
    "fresh_issue_amount": ("fresh_issue_amount", "issue.fresh_issue_amount"),
    "ofs_amount": ("ofs_amount", "issue.ofs_value"),
    "total_size_gross": ("total_size_gross", "issue.total_size_gross"),
    "employee_reservation_shares": (
        "employee_reservation_shares",
        "issue.employee_reservation_shares",
    ),
    "employee_discount_per_share": (
        "employee_discount_per_share",
        "issue.employee_discount_per_share",
    ),
    "public_post_shares": ("public_post_shares", "cap.public_post_shares"),
    "existing_holding_shares": (
        "existing_holding_shares",
        "pol.existing_holding_shares",
    ),
    "proposed_shares": ("proposed_shares", "pol.proposed_shares"),
    "limit_pct": ("limit_pct", "pol.bank_holding_limit_pct"),
    "max_shares": ("max_shares", "calc.FM-26"),
    "existing_holding_amount": (
        "existing_holding_amount",
        "pol.existing_holding_amount",
    ),
    "limit": ("limit", "pol.issuer_limit"),
    "existing_exposure": ("existing_exposure", "pol.existing_exposure"),
    "proposed_amount": ("proposed_amount", "pol.proposed_amount"),
    "acquisition_price": ("acquisition_price", "pol.acquisition_price"),
    "stop_loss_pct": ("stop_loss_pct", "pol.stop_loss_pct"),
}

_FORMULA_OPERANDS: dict[str, tuple[str, ...]] = {
    "FM-01": ("rev", "rev_prior"),
    "FM-02": ("pbt", "finance_costs", "depreciation_amortisation", "other_income"),
    "FM-03": ("ebitda", "revenue"),
    "FM-04": ("pat", "revenue"),
    "FM-05": ("pat", "pat_prior"),
    "FM-06": ("pbt", "finance_costs"),
    "FM-07": ("ebit", "finance_costs"),
    "FM-08": ("pat", "net_worth", "net_worth_prior"),
    "FM-09": ("ebit", "total_equity", "borrowings_total"),
    "FM-10": ("borrowings_total", "total_equity"),
    "FM-11": ("current_assets", "current_liabilities"),
    "FM-12": ("trade_receivables", "revenue", "days_in_period"),
    "FM-13": ("inventories", "cost_of_materials", "days_in_period"),
    "FM-14": ("trade_payables", "cost_of_materials", "days_in_period"),
    "FM-15": ("net_worth", "post_issue_shares", "pre_issue_shares"),
    "FM-16": ("post_issue_shares", "price"),
    "FM-17": ("price", "eps_diluted"),
    "FM-18": ("price", "nav_per_share"),
    "FM-19": ("market_cap", "borrowings_total", "cash_equivalents"),
    "FM-20": ("ev", "ebitda"),
    "FM-21": ("price", "fresh_shares", "ofs_shares"),
    "FM-22": ("fresh_issue_amount", "ofs_amount"),
    "FM-23": (
        "total_size_gross",
        "employee_reservation_shares",
        "employee_discount_per_share",
    ),
    "FM-24": ("public_post_shares", "post_issue_shares"),
    "FM-25": ("existing_holding_shares", "proposed_shares", "post_issue_shares"),
    "FM-26": ("post_issue_shares", "limit_pct"),
    "FM-27": ("max_shares", "price", "existing_holding_amount"),
    "FM-28": ("limit", "existing_exposure", "proposed_amount"),
    "FM-29": ("limit", "existing_exposure", "proposed_amount"),
    "FM-31": ("acquisition_price", "stop_loss_pct"),
    "FM-38": ("employee_discount_per_share", "price"),
}

_PRICE_BASIS_KEYS: dict[str, tuple[str, ...]] = {
    # The offer document names come first; the price band advertisement uses dictionary names.
    "floor": ("issue.price_floor", "issue.price_band_floor", "price"),
    "cap": ("issue.price_cap", "issue.price_band_cap", "price"),
    "final": (
        "issue.price_final",
        "issue.final_price",
        "price",
        "issue.price_cap",
        "issue.price_band_cap",
    ),
}


class CalculationRunBody(BaseModel):
    price_basis: Literal["floor", "cap", "final"] = "cap"
    period_key: str = Field(default="STATIC", min_length=1, max_length=32, pattern=ID_PATTERN)
    ebitda_definition: Literal["EXCL_OTHER_INCOME", "INCL_OTHER_INCOME"] = "EXCL_OTHER_INCOME"
    formulas: list[str] | None = Field(default=None, min_length=1, max_length=50)

    @field_validator("formulas")
    @classmethod
    def _validate_formulas(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        for fid in value:
            if fid not in FORMULA_REGISTRY:
                raise ValueError(f"Unknown formula id: {fid}")
        return value


_KIND_PREFERENCE = {"FULL_YEAR": 0, "POINT": 1, "STATIC": 2, "UNKNOWN": 3}


def _period_date(period_key: str) -> str:
    return period_key.split(":", 1)[1] if ":" in period_key else ""


def _period_kind(period_key: str) -> str:
    return period_key.split(":", 1)[0] if ":" in period_key else period_key


def default_calc_period(records: list[AcceptedFactRecord]) -> str | None:
    """The latest full year ending in the company's usual year-end month.

    The usual month is the one most full-year figures end in, so a quarter column that was
    labelled as a full year does not become the default.
    """
    full_years = [
        r.period_key
        for r in records
        if r.value_decimal is not None and _period_kind(r.period_key) == "FULL_YEAR"
    ]
    if not full_years:
        return None
    months = Counter(_period_date(k)[5:7] for k in full_years)
    usual = months.most_common(1)[0][0]
    dates = sorted({_period_date(k) for k in full_years if _period_date(k)[5:7] == usual})
    return f"FULL_YEAR:{dates[-1]}"


def _pick_fact(
    records: list[AcceptedFactRecord],
    keys: tuple[str, ...],
    period_key: str,
) -> AcceptedFactRecord | None:
    """Exact period first, then the same date (full year before balance-sheet point), then a
    figure with no period, then the latest full year or point. Quarter figures are never guessed.
    """
    usable = [r for r in records if r.value_decimal is not None]
    wanted_date = _period_date(period_key)
    for key in keys:
        own = [r for r in usable if r.field_key == key]
        exact = [r for r in own if r.period_key == period_key]
        if exact:
            return exact[-1]
        if wanted_date:
            same_day = [
                r
                for r in own
                if _period_date(r.period_key) == wanted_date
                and _period_kind(r.period_key) in _KIND_PREFERENCE
            ]
            if same_day:
                return min(same_day, key=lambda r: _KIND_PREFERENCE[_period_kind(r.period_key)])
        static = [r for r in own if r.period_key == "STATIC"]
        if static:
            return static[-1]
        others = [r for r in own if _period_kind(r.period_key) != "STUB"]
        if others:
            return max(
                others,
                key=lambda r: (
                    _period_date(r.period_key),
                    -_KIND_PREFERENCE.get(_period_kind(r.period_key), 9),
                    r.period_key,
                ),
            )
    return None


def _lineage_dict(role: str, rec: AcceptedFactRecord) -> dict[str, Any]:
    return {
        "role": role,
        "accepted_value_id": rec.accepted_value_id,
        "candidate_id": rec.candidate_id,
        "field_key": rec.field_key,
        "period_key": rec.period_key,
        "value": str(rec.value_decimal),
        "unit": rec.unit_canonical,
        "document_id": rec.document_id,
        "pdf_page_index": rec.pdf_page_index,
        "printed_page_label": rec.printed_page_label,
    }


@router.post("/deals/{deal_id}/calculations/run")
def run_deal_calculations(
    deal_id: _DealIdPath,
    body: CalculationRunBody,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.RUN_PIPELINE))],
) -> dict[str, Any]:
    """Run versioned Decimal formulas using ACCEPTED facts only."""
    require_human_action(actor, Action.RUN_PIPELINE)
    require_deal_access(db, deal_id, actor)

    accepted = load_accepted_facts(db, deal_id)
    formulas = tuple(body.formulas) if body.formulas is not None else _DEFAULT_FORMULAS
    price_keys = _PRICE_BASIS_KEYS[body.price_basis]

    derived_facts: dict[str, tuple[Fact, str]] = {}
    output_rows: list[dict[str, Any]] = []
    # No period chosen: use the latest full year, so the numbers never mix in a quarter.
    period_key = (
        body.period_key
        if body.period_key != "STATIC"
        else (default_calc_period(accepted) or "STATIC")
    )
    run_period = f"{period_key}:{body.price_basis}"[:32]

    for fid in formulas:
        operands = _FORMULA_OPERANDS.get(fid, ())
        facts: dict[str, Fact] = {}
        lineage_entries: list[dict[str, Any]] = []
        prior_runs: dict[str, tuple[str, Decimal]] = {}
        used_records: dict[str, AcceptedFactRecord] = {}

        for operand in operands:
            if operand == "net_worth_prior" and "net_worth_prior" not in {
                r.field_key for r in accepted
            }:
                continue
            keys = price_keys if operand == "price" else _OPERAND_KEYS.get(operand, (operand,))
            rec = _pick_fact(accepted, keys, period_key)
            if rec is not None:
                facts[operand] = rec.as_fact()
                used_records[operand] = rec
                lineage_entries.append(_lineage_dict(operand, rec))
            elif operand in derived_facts:
                dfact, dmetric_id = derived_facts[operand]
                facts[operand] = dfact
                prior_runs[operand] = (dmetric_id, dfact.value)
                lineage_entries.append(
                    {
                        "role": operand,
                        "prior_metric_run_id": dmetric_id,
                        "value": str(dfact.value),
                        "unit": dfact.unit,
                    }
                )

        res = evaluate(fid, facts, ebitda_definition=body.ebitda_definition)
        result_decimal = res.value if isinstance(res.value, Decimal) else None
        run_id = new_uuid()
        metric_run = MetricRun(
            id=run_id,
            deal_id=deal_id,
            formula_key=fid,
            formula_version=1,
            result_decimal=result_decimal,
            unit=res.unit,
            period=run_period,
            status=res.status,
            exception_code=res.reason,
            engine_version=res.version,
        )
        db.add(metric_run)
        db.flush()

        for role, rec in used_records.items():
            db.add(
                MetricInput(
                    metric_run_id=run_id,
                    role=role,
                    accepted_value_id=rec.accepted_value_id,
                    value_decimal=rec.value_decimal,
                )
            )
        for role, (prior_id, prior_val) in prior_runs.items():
            db.add(
                MetricInput(
                    metric_run_id=run_id,
                    role=role,
                    prior_metric_run_id=prior_id,
                    value_decimal=prior_val,
                )
            )

        if res.status == "OK" and result_decimal is not None:
            derived_key = {
                "FM-02": "ebitda",
                "FM-16": "market_cap",
                "FM-19": "ev",
                "FM-26": "max_shares",
            }.get(fid)
            if derived_key is not None:
                context = next(
                    (fact for fact in facts.values() if fact.period_kind != "STATIC"),
                    next(iter(facts.values())),
                )
                derived_facts[derived_key] = (
                    replace(context, value=result_decimal, evidence_id=run_id, unit=res.unit),
                    run_id,
                )

        val_str: str | None = None
        if isinstance(res.value, Decimal):
            val_str = str(res.value)
        elif isinstance(res.value, dt.date):
            val_str = res.value.isoformat()

        output_rows.append(
            {
                "metric_id": run_id,
                "formula_id": fid,
                "status": res.status,
                "value": val_str,
                "unit": res.unit,
                "reason": res.reason,
                "price_basis": body.price_basis,
                "period_key": period_key,
                "flags": list(res.flags),
                "version": res.version,
                "lineage": lineage_entries,
            }
        )

    db.commit()
    audit_seq = record_audit_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action="CALCULATIONS_RUN",
        ref_type="deal",
        ref_id=deal_id,
        after_json={
            "price_basis": body.price_basis,
            "period_key": period_key,
            "formulas": list(formulas),
            "ok_count": sum(1 for row in output_rows if row["status"] == "OK"),
        },
        reason=f"Calculation run ({body.price_basis} basis)",
    )
    return make_envelope(
        {
            "deal_id": deal_id,
            "price_basis": body.price_basis,
            "period_key": period_key,
            "results": output_rows,
            "audit_seq": audit_seq,
        }
    )


@router.get("/deals/{deal_id}/metrics")
def list_deal_metrics(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
) -> dict[str, Any]:
    """List persisted Decimal metric runs for a deal."""
    require_deal_access(db, deal_id, actor)
    stale = stale_metric_ids(db, deal_id, load_accepted_facts(db, deal_id))
    rows = db.scalars(
        select(MetricRun)
        .where(MetricRun.deal_id == deal_id)
        .order_by(MetricRun.created_at.desc(), MetricRun.id.asc())
        .offset(offset)
        .limit(limit)
    ).all()
    items = [
        {
            "metric_id": row.id,
            "deal_id": row.deal_id,
            "formula_id": row.formula_key,
            "formula_version": row.formula_version,
            "value": (str(row.result_decimal) if row.result_decimal is not None else None),
            "unit": row.unit,
            "period": row.period,
            "status": "STALE" if row.id in stale else row.status,
            "exception_code": "STALE_INPUT" if row.id in stale else row.exception_code,
            "engine_version": row.engine_version,
        }
        for row in rows
    ]
    return make_envelope({"deal_id": deal_id, "items": items})


@router.get("/metrics/{metric_id}/lineage")
def get_metric_lineage(
    metric_id: _MetricIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Return full operand lineage back to accepted values and source candidates."""
    run = db.get(MetricRun, metric_id)
    if run is None:
        raise AppError("NOT_FOUND", "Metric run not found", ref=metric_id)
    require_deal_access(db, run.deal_id, actor)

    inputs = db.scalars(select(MetricInput).where(MetricInput.metric_run_id == metric_id)).all()
    acc_ids = [item.accepted_value_id for item in inputs if item.accepted_value_id]
    accepted_map = (
        {
            a.id: a
            for a in db.scalars(select(AcceptedValue).where(AcceptedValue.id.in_(acc_ids))).all()
        }
        if acc_ids
        else {}
    )
    cand_ids = [a.candidate_id for a in accepted_map.values() if a.candidate_id]
    cand_map = (
        {
            c.id: c
            for c in db.scalars(select(FieldCandidate).where(FieldCandidate.id.in_(cand_ids))).all()
        }
        if cand_ids
        else {}
    )

    lineage_rows: list[dict[str, Any]] = []
    for item in inputs:
        entry: dict[str, Any] = {
            "role": item.role,
            "value": (str(item.value_decimal) if item.value_decimal is not None else None),
            "accepted_value_id": item.accepted_value_id,
            "prior_metric_run_id": item.prior_metric_run_id,
        }
        if item.accepted_value_id and item.accepted_value_id in accepted_map:
            acc = accepted_map[item.accepted_value_id]
            entry["field_key"] = acc.field_key
            entry["period_key"] = acc.period_key
            entry["version"] = acc.version
            if acc.candidate_id and acc.candidate_id in cand_map:
                cand = cand_map[acc.candidate_id]
                entry["candidate_id"] = cand.id
                entry["document_id"] = cand.source_document_id
                entry["pdf_page_index"] = cand.pdf_page_index
                entry["printed_page_label"] = cand.printed_page_label
        lineage_rows.append(entry)

    return make_envelope(
        {
            "metric_id": run.id,
            "deal_id": run.deal_id,
            "formula_id": run.formula_key,
            "status": run.status,
            "value": (str(run.result_decimal) if run.result_decimal is not None else None),
            "unit": run.unit,
            "period": run.period,
            "inputs": lineage_rows,
        }
    )
