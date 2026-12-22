"""P6 output factory, readiness gates, numeric guard, and review sign-off routes."""

from __future__ import annotations

import hashlib
import re
from decimal import Decimal
from pathlib import Path
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query
from fastapi import Path as ApiPath
from fastapi.responses import Response
from pydantic import BaseModel, Field
from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.api.envelope import make_envelope
from app.api.note_narrative import narrative_claims, narrative_excerpts
from app.api.note_policy_sections import (
    PolicyNoteRows,
    PolicyRow,
    policy_note_rows,
    with_policy_rows,
)
from app.api.note_sections import section_claims
from app.api.output_exceptions import extra_exceptions
from app.api.routes_calculations import _pick_fact, default_calc_period
from app.calc.engine import FORMULA_REGISTRY, Fact, evaluate
from app.config import get_artifact_dir
from app.db import get_db
from app.errors import AppError
from app.models.base import new_uuid
from app.models.calc import MetricInput, MetricRun
from app.models.conflicts import Conflict
from app.models.deals import Deal
from app.models.documents import Document, Page
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import NoteSection, OutputBuild
from app.models.policy import (
    ComplianceResult,
    ComplianceRun,
    ExceptionRecord,
    PolicyPack,
    PolicyRule,
)
from app.models.review import AuditEvent, Review, User
from app.outputs.excel import MetricSpec, SourceInput, build_workbook
from app.outputs.excel_allocation import fill_allocation_sheet
from app.outputs.excel_metrics import extra_specs
from app.outputs.excel_policy import check_name, fill_policy_sheets
from app.outputs.excel_present import fill_working_sheets
from app.outputs.factory import (
    AuditRecord,
    BuildState,
    CrossOutputMismatch,
    build_audit_pack,
    build_exception_report,
    change_side_value,
    cross_output_check,
    save_audit_csv,
    save_audit_pack,
    save_exception_report,
    save_working_verified,
    state_hash,
)
from app.outputs.ic_note import IcNote, PolicyInputs
from app.outputs.ic_note_ai import draft_narrative, note_ai_enabled
from app.outputs.ic_note_policy import compliance_counts, rule_groups
from app.outputs.ic_note_render import save_ic_docx, save_ic_pdf
from app.outputs.ic_note_sections import build_ic_note
from app.outputs.labels import field_label, field_with_period, formula_name
from app.outputs.note import (
    Claim,
    NoteTemplate,
    Section,
    build_note,
    load_template,
    strip_citations,
)
from app.outputs.numeric_guard import (
    EvidenceBlock,
    NumericUnsupported,
    prose_label,
    text_fact_sentence,
    validate_prose,
    validate_sentence,
)
from app.outputs.schema_records import (
    NOT_AVAILABLE,
    note_section_records,
    record,
    save_schema_records,
)
from app.outputs.twin import TwinMismatch
from app.policy.bank_figure_store import bank_rows, latest_bank_figures
from app.readiness.gates import ExceptionRecord as PureExceptionRecord
from app.readiness.gates import (
    ExceptionSignal,
    Readiness,
    ReadinessInput,
    evaluate_readiness,
    make_exception,
)
from app.review.audit_chain import event_to_dict
from app.review.roles import Action, ensure_distinct_actor, require_action
from app.workflow.deal_access import (
    ID_PATTERN,
    AcceptedFactRecord,
    load_accepted_facts,
    record_audit_event,
    require_deal_access,
    require_human_action,
)
from app.workflow.freshness import latest_metrics, stale_metric_ids
from app.workflow.history import transitions

router = APIRouter(prefix="/api/v1", tags=["outputs"])

_DealIdPath = Annotated[str, ApiPath(min_length=1, max_length=64, pattern=ID_PATTERN)]
_OutputIdPath = Annotated[str, ApiPath(min_length=1, max_length=64, pattern=ID_PATTERN)]
_OutputKindPath = Literal["excel", "note_docx", "note_pdf", "exceptions", "audit", "all"]

_TEMPLATE_DIR = Path(__file__).resolve().parents[3] / "templates"

_OPERAND_ALIASES: dict[str, tuple[str, ...]] = {
    "post_issue_shares": (
        "post_issue_shares",
        "issue.post_offer_shares",
        "cap.post_issue_shares",
    ),
    "price": (
        "issue.price_cap",
        "issue.price_band_cap",
        "price",
        "issue.price_final",
        "issue.final_price",
        "issue.price_floor",
        "issue.price_band_floor",
    ),
    "pbt": ("pbt", "fin.pbt"),
    "pat": ("pat", "fin.pat"),
    "revenue": ("revenue", "fin.revenue_from_operations"),
    "finance_costs": ("finance_costs", "fin.finance_costs"),
    "depreciation_amortisation": (
        "depreciation_amortisation",
        "fin.depreciation_amortisation",
    ),
    "other_income": ("other_income", "fin.other_income"),
    "net_worth": ("net_worth", "bs.total_equity"),
    "total_equity": ("total_equity", "bs.total_equity"),
    "borrowings_total": ("borrowings_total", "bs.long_term_borrowings"),
    "eps_diluted": (
        "eps_diluted",
        "fin.eps_diluted",
        "valuation.eps_diluted_weighted_avg",
    ),
    "nav_per_share": ("nav_per_share", "valuation.nav_per_share"),
    "public_post_shares": ("public_post_shares", "cap.public_post_shares"),
    "existing_holding_shares": (
        "existing_holding_shares",
        "pol.existing_holding_shares",
    ),
    "proposed_shares": ("proposed_shares", "pol.proposed_shares"),
}
_CLAIM_UNITS = {
    "inr": "INR",
    "inr_total": "INR",
    "inr_per_share": "INR per share",
    "inr/share": "INR per share",
    "shares": "shares",
    "percent": "percent",
    "days": "days",
    "ratio": "times",
    "count": "count",
}
_CLAIM_UNIT_ALIASES = {"inr_total": "inr", "inr/share": "inr_per_share", "%": "percent"}


class OutputBuildBody(BaseModel):
    mandatory_fields: list[str] = Field(default_factory=list, max_length=200)
    price_basis: Literal["floor", "cap", "final"] = "cap"


class DealReviewBody(BaseModel):
    role: Literal["MAKER", "CHECKER", "APPROVER"]
    decision: Literal["APPROVED", "REJECTED"] = "APPROVED"
    comment: str = Field(min_length=5, max_length=1000)


def _evaluate_deal_readiness(
    db: Session,
    deal: Deal,
    accepted: list[AcceptedFactRecord],
    *,
    mandatory_fields: list[str] | None = None,
    note_claims: tuple[str, ...] = (),
    cited_claims: frozenset[str] = frozenset(),
) -> Readiness:
    covered = frozenset(rec.field_key for rec in accepted if rec.state == "ACCEPTED")
    if mandatory_fields:
        required_fields = frozenset(mandatory_fields)
    elif accepted:
        required_fields = frozenset(rec.field_key for rec in accepted)
    else:
        required_fields = frozenset({"NO_ACCEPTED_FIELDS"})

    open_conflicts = tuple(
        db.scalars(
            select(Conflict.id).where(Conflict.deal_id == deal.id, Conflict.status == "OPEN")
        ).all()
    )

    latest_run = db.scalar(
        select(ComplianceRun)
        .where(ComplianceRun.deal_id == deal.id)
        .order_by(ComplianceRun.created_at.desc())
    )
    required_rules: set[str] = set()
    run_rules: set[str] = set()
    policy_approved = False

    if latest_run is not None:
        pack = db.get(PolicyPack, latest_run.pack_id)
        if pack is not None:
            policy_approved = pack.status == "APPROVED"
            required_rules = set(
                db.scalars(select(PolicyRule.rule_key).where(PolicyRule.pack_id == pack.id)).all()
            )
        results = db.scalars(
            select(ComplianceResult).where(ComplianceResult.run_id == latest_run.id)
        ).all()
        if results:
            rule_map = {
                r.id: r.rule_key
                for r in db.scalars(
                    select(PolicyRule).where(PolicyRule.id.in_([res.rule_id for res in results]))
                ).all()
            }
            run_rules = {rule_map[res.rule_id] for res in results if res.rule_id in rule_map}
    elif deal.policy_pack_id is not None:
        pack = db.get(PolicyPack, deal.policy_pack_id)
        if pack is not None:
            policy_approved = pack.status == "APPROVED"
            required_rules = set(
                db.scalars(select(PolicyRule.rule_key).where(PolicyRule.pack_id == pack.id)).all()
            )

    if not required_rules:
        required_rules = {"COMPLIANCE_RUN_REQUIRED"}
    stale = stale_metric_ids(db, deal.id, accepted)
    required_rules.update(
        f"STALE_INPUT:{metric.formula_key}"
        for metric in latest_metrics(db, deal.id)
        if metric.id in stale
    )

    reviews = db.scalars(
        select(Review)
        .where(Review.deal_id == deal.id, Review.decision == "APPROVED")
        .order_by(Review.created_at.desc())
    ).all()
    maker_id = next((r.user_id for r in reviews if r.role == "MAKER"), None)
    checker_id = next((r.user_id for r in reviews if r.role == "CHECKER"), None)
    workflow_events = transitions(db, deal.id)
    if workflow_events:
        signoffs = workflow_events[-1].after_json or {}
        maker_id, checker_id = signoffs.get("maker_id"), signoffs.get("checker_id")

    return evaluate_readiness(
        ReadinessInput(
            mandatory_fields=required_fields,
            covered_fields=covered,
            open_conflicts=open_conflicts,
            required_rules=frozenset(required_rules),
            run_rules=frozenset(run_rules),
            policy_approved=policy_approved,
            note_claims=note_claims,
            cited_claims=cited_claims,
            maker_id=maker_id,
            checker_id=checker_id,
        )
    )


def _source_key(rec: AcceptedFactRecord) -> str:
    if rec.period_key and rec.period_key != "STATIC":
        return f"{rec.field_key}__{rec.period_key}"
    return rec.field_key


def _duplicate_dated_copy(rec: AcceptedFactRecord, base_keys: set[str]) -> bool:
    """A unit-less 'field[date]' copy of a figure the same field already holds by period."""
    return (
        "[" in rec.field_key
        and rec.unit_canonical == "UNKNOWN"
        and rec.field_key.split("[", 1)[0] in base_keys
    )


def _prepare_excel_inputs(
    accepted: list[AcceptedFactRecord],
    price_basis: str,
) -> tuple[tuple[SourceInput, ...], tuple[MetricSpec, ...], dict[str, Decimal]]:
    sources: list[SourceInput] = []
    source_by_field: dict[str, str] = {}
    accepted_decimals: dict[str, Decimal] = {}

    seen_keys: set[str] = set()
    base_keys = {rec.field_key for rec in accepted if "[" not in rec.field_key}
    for rec in sorted(accepted, key=lambda r: (r.field_key, r.period_key)):
        if rec.value_decimal is None or rec.state != "ACCEPTED":
            continue
        if _duplicate_dated_copy(rec, base_keys):
            continue
        skey = _source_key(rec)
        if skey in seen_keys:
            continue
        seen_keys.add(skey)
        accepted_decimals[skey] = rec.value_decimal
        sources.append(
            SourceInput(
                key=skey,
                value=rec.value_decimal,
                file_name=rec.file_name,
                pdf_page_index=rec.pdf_page_index,
                printed_page=rec.printed_page_label,
                source_cell=rec.source_cell,
                as_on_date=rec.as_on_date,
                fact=rec.as_fact(),
            )
        )
        source_by_field.setdefault(rec.field_key, skey)

    # Each field takes the period the calculations use (the latest full year in the usual
    # year-end month, matched by date); a quarter is never taken for a year figure.
    usable = [rec for rec in accepted if rec.state == "ACCEPTED"]
    period = default_calc_period(usable) or "STATIC"
    for field_key in list(source_by_field):
        chosen = _pick_fact(usable, (field_key,), period)
        if chosen is not None:
            source_by_field[field_key] = _source_key(chosen)

    price_priority = {
        "floor": (
            "issue.price_floor",
            "issue.price_band_floor",
            "price",
            "issue.price_cap",
        ),
        "cap": (
            "issue.price_cap",
            "issue.price_band_cap",
            "price",
            "issue.price_final",
        ),
        "final": ("issue.price_final", "issue.final_price", "price", "issue.price_cap"),
    }[price_basis]

    def resolve_operand(op: str) -> str | None:
        keys = price_priority if op == "price" else _OPERAND_ALIASES.get(op, (op,))
        for k in keys:
            if k in source_by_field:
                return source_by_field[k]
        return None

    candidate_specs: tuple[tuple[str, str, tuple[str, ...], str], ...] = (
        ("market_cap", "FM-16", ("post_issue_shares", "price"), "Valuation"),
        (
            "ebitda",
            "FM-02",
            ("pbt", "finance_costs", "depreciation_amortisation", "other_income"),
            "Financials",
        ),
        ("pat_margin", "FM-04", ("pat", "revenue"), "Ratios"),
        ("debt_to_equity", "FM-10", ("borrowings_total", "total_equity"), "Ratios"),
        ("pe_ratio", "FM-17", ("price", "eps_diluted"), "Valuation"),
        ("pb_ratio", "FM-18", ("price", "nav_per_share"), "Valuation"),
        (
            "free_float_pct",
            "FM-24",
            ("public_post_shares", "post_issue_shares"),
            "Issue and Offer",
        ),
        (
            "bank_holding_pct",
            "FM-25",
            ("existing_holding_shares", "proposed_shares", "post_issue_shares"),
            "Limits and Headroom",
        ),
    )

    source_map = {s.key: s for s in sources}
    metric_specs: list[MetricSpec] = []
    for metric_id, fid, ops, sheet in candidate_specs:
        mapping: dict[str, str] = {}
        facts: dict[str, Fact] = {}
        ok = True
        for op in ops:
            resolved_key = resolve_operand(op)
            if resolved_key is None:
                ok = False
                break
            mapping[op] = resolved_key
            fact = source_map[resolved_key].fact
            assert fact is not None
            facts[op] = fact
        if ok:
            eval_res = evaluate(fid, facts)
            if eval_res.status == "OK" and isinstance(eval_res.value, Decimal):
                metric_specs.append(MetricSpec(metric_id, fid, mapping, sheet))

    shared = {
        op: key for op in ("post_issue_shares", "eps_diluted") if (key := resolve_operand(op))
    }
    for metric_id, fid, mapping, sheet in extra_specs(source_map.keys(), shared):
        if any(key not in source_map for key in mapping.values()):
            continue
        extra_facts = {op: source_map[key].fact for op, key in mapping.items()}
        if any(fact is None for fact in extra_facts.values()):
            continue
        extra_res = evaluate(fid, extra_facts)  # type: ignore[arg-type]
        if extra_res.status == "OK" and isinstance(extra_res.value, Decimal):
            metric_specs.append(MetricSpec(metric_id, fid, mapping, sheet))

    return tuple(sources), tuple(metric_specs), accepted_decimals


def _policy_note_rows(
    db: Session,
    deal_id: str,
    latest_crun: ComplianceRun | None,
    latest_results: list[ComplianceResult],
) -> PolicyNoteRows:
    """Policy, limit, proposal and exposure rows for the note from the latest run."""
    run_id = latest_crun.id if latest_crun is not None else "none"
    keys = {
        rule.id: rule
        for rule in db.scalars(
            select(PolicyRule).where(PolicyRule.id.in_([r.rule_id for r in latest_results]))
        )
    }
    rows = [
        PolicyRow(
            keys[res.rule_id].rule_key,
            keys[res.rule_id].clause_ref,
            res.verdict,
            res.reason_code,
            res.inputs_json or {},
        )
        for res in sorted(latest_results, key=lambda r: keys[r.rule_id].rule_key)
        if res.rule_id in keys
    ]
    figures = {
        key: str(row.get("value"))
        for key, row in bank_rows(latest_bank_figures(db, deal_id)).items()
        if row.get("value") is not None
    }
    return policy_note_rows(rows, run_id, figures)


def _load_deal_template(board: str) -> NoteTemplate:
    fname = "ic_note_sme.yaml" if board == "SME" else "ic_note_mainboard.yaml"
    path = _TEMPLATE_DIR / fname
    if path.exists():
        return load_template(path)
    return NoteTemplate(
        version="1",
        board=board,
        sections=(
            Section("Executive Summary", ("{{executive_summary}}",)),
            Section(
                "Valuation",
                ("{{market_cap}}",),
                (("Post-issue market cap", "market_cap"),),
            ),
            Section(
                "Recommendation Fields",
                (),
                human_fields=("Committee view", "Decision", "Rationale"),
            ),
        ),
    )


def _build_deal_claims_and_guard(
    deal: Deal,
    accepted: list[AcceptedFactRecord],
    excel_expected: dict[str, Decimal],
    input_cells: dict[str, str],
    latest_results: list[ComplianceResult],
    policy_rows: PolicyNoteRows | None = None,
) -> tuple[dict[str, Claim], dict[str, EvidenceBlock]]:
    claims: dict[str, Claim] = {}
    blocks: dict[str, EvidenceBlock] = {}
    claim_block_ids: dict[str, str] = {}

    for rec in accepted:
        if rec.state != "ACCEPTED":
            continue
        skey = _source_key(rec)
        if rec.value_decimal is not None:
            unit = rec.unit_canonical.lower()
            unit = _CLAIM_UNIT_ALIASES.get(unit, unit)
            if unit not in _CLAIM_UNITS:
                continue
            bid = re.sub(r"[^A-Za-z0-9_]", "_", skey)
            blocks[bid] = EvidenceBlock(
                block_id=bid,
                badge="FACT",
                value=rec.value_decimal,
                unit=unit,
                source_id=rec.accepted_value_id,
            )
            claim_block_ids[skey] = bid
            claims[skey] = Claim(
                key=skey,
                text=(
                    f"{prose_label(rec.field_key)} accepted value is "
                    f"{{value}} {_CLAIM_UNITS[unit]}."
                ),
                badge="FACT",
                file_name=rec.file_name,
                pdf_page_index=rec.pdf_page_index,
                printed_page=rec.printed_page_label,
                evidence_id=rec.accepted_value_id,
                numeric_value=rec.value_decimal,
                metric_id=skey if skey in input_cells else None,
            )
        elif rec.value_text is not None:
            text_val = rec.value_text.strip()
            if "●" in text_val or text_val.upper() == "NOT_DISCLOSED":
                rendered_text = f"{prose_label(rec.field_key)}: Not disclosed."
            else:
                bid = re.sub(r"[^A-Za-z0-9_]", "_", skey)
                rendered_text, date_block = text_fact_sentence(
                    rec.field_key, text_val, bid, rec.accepted_value_id
                )
                if date_block is not None:
                    blocks[bid] = date_block
                    claim_block_ids[skey] = bid
            claims[skey] = Claim(
                key=skey,
                text=rendered_text,
                badge="FACT",
                file_name=rec.file_name,
                pdf_page_index=rec.pdf_page_index,
                printed_page=rec.printed_page_label,
                evidence_id=rec.accepted_value_id,
                numeric_value=None,
                metric_id=None,
            )

    not_disclosed_fields = sorted(
        rec.field_key
        for rec in accepted
        if rec.state == "ACCEPTED"
        and rec.value_text is not None
        and ("●" in rec.value_text or rec.value_text.strip().upper() == "NOT_DISCLOSED")
    )
    if not_disclosed_fields:
        nd_source = next(rec for rec in accepted if rec.field_key == not_disclosed_fields[0])
        claims["issue_details"] = Claim(
            key="issue_details",
            text=(
                "Fields marked Not disclosed in RHP: "
                + ", ".join(f"{prose_label(fk)} (Not disclosed)" for fk in not_disclosed_fields)
                + "."
            ),
            badge="FACT",
            file_name=nd_source.file_name,
            pdf_page_index=nd_source.pdf_page_index,
            printed_page=nd_source.printed_page_label,
            evidence_id=nd_source.accepted_value_id,
        )

    if "ebitda" in excel_expected:
        ebitda_val = excel_expected["ebitda"]
        blocks["ebitda"] = EvidenceBlock(
            block_id="ebitda",
            badge="CALC",
            value=ebitda_val,
            unit="inr",
            source_id="calc:FM-02",
        )
        claims["financial_analysis"] = Claim(
            key="financial_analysis",
            text="Calculated EBITDA is INR {value}.",
            badge="CALC",
            file_name=accepted[0].file_name if accepted else "IPO_Working.xlsx",
            pdf_page_index=accepted[0].pdf_page_index if accepted else 0,
            printed_page=accepted[0].printed_page_label if accepted else "0",
            evidence_id="calc:FM-02",
            numeric_value=ebitda_val,
            metric_id="ebitda",
        )
        claim_block_ids["financial_analysis"] = "ebitda"
    else:
        fin_rec = next(
            (
                rec
                for rec in accepted
                if rec.state == "ACCEPTED"
                and rec.value_decimal is not None
                and rec.field_key.startswith("fin.")
                and rec.unit_canonical == "INR"
            ),
            None,
        )
        if fin_rec is not None and fin_rec.value_decimal is not None:
            fin_skey = _source_key(fin_rec)
            claim_block_ids["financial_analysis"] = re.sub(r"[^A-Za-z0-9_]", "_", fin_skey)
            claims["financial_analysis"] = Claim(
                key="financial_analysis",
                text=f"Accepted {prose_label(fin_rec.field_key)} value is INR {{value}}.",
                badge="FACT",
                file_name=fin_rec.file_name,
                pdf_page_index=fin_rec.pdf_page_index,
                printed_page=fin_rec.printed_page_label,
                evidence_id=fin_rec.accepted_value_id,
                numeric_value=fin_rec.value_decimal,
                metric_id=fin_skey if fin_skey in input_cells else None,
            )

    if "market_cap" in excel_expected:
        mcap_val = excel_expected["market_cap"]
        blocks["market_cap"] = EvidenceBlock(
            block_id="market_cap",
            badge="CALC",
            value=mcap_val,
            unit="inr",
            source_id="calc:FM-16",
        )
        claim_block_ids["market_cap"] = "market_cap"
        claims["market_cap"] = Claim(
            key="market_cap",
            text="Post-issue market capitalisation is INR {value}.",
            badge="CALC",
            file_name=accepted[0].file_name if accepted else "IPO_Working.xlsx",
            pdf_page_index=accepted[0].pdf_page_index if accepted else 0,
            printed_page=accepted[0].printed_page_label if accepted else "0",
            evidence_id="calc:FM-16",
            numeric_value=mcap_val,
            metric_id="market_cap",
        )

    # A deal name is a user label, not a sourced fact: a digit in it ("Tonbo test 1") would fail
    # the numeric guard, so such a name is left out of the prose.
    subject_name = deal.name if not any(ch.isdigit() for ch in deal.name) else "the deal"
    exec_text = (
        f"Appraisal summary for {subject_name} ({deal.board}) compiled from accepted evidence."
    )
    claims["executive_summary"] = Claim(
        key="executive_summary",
        text=exec_text,
        badge="FACT",
        file_name=accepted[0].file_name if accepted else "RHP",
        pdf_page_index=accepted[0].pdf_page_index if accepted else 0,
        printed_page=accepted[0].printed_page_label if accepted else "0",
        evidence_id=accepted[0].accepted_value_id if accepted else f"deal:{deal.id}",
    )
    claims["subject"] = Claim(
        key="subject",
        text=f"IPO appraisal note for {subject_name}.",
        badge="FACT",
        file_name=claims["executive_summary"].file_name,
        pdf_page_index=claims["executive_summary"].pdf_page_index,
        printed_page=claims["executive_summary"].printed_page,
        evidence_id=f"deal:{deal.id}",
    )
    if latest_results:
        summary_parts = [f"{r.verdict} ({r.reason_code})" for r in latest_results[:7]]
        comp_text = (
            "Compliance checks executed; statuses recorded: " + ", ".join(summary_parts) + "."
        )
        claims["compliance_status"] = Claim(
            key="compliance_status",
            text=comp_text,
            badge="CALC",
            file_name="ComplianceRun",
            pdf_page_index=0,
            printed_page="0",
            evidence_id=f"compliance:{latest_results[0].run_id}",
        )

    lines, line_blocks = section_claims(accepted, claims, claim_block_ids)
    for key, claim in lines.items():
        if key in claims:
            continue
        claims[key] = claim
        if key in line_blocks:
            claim_block_ids[key] = line_blocks[key]

    if policy_rows is not None:
        for key, claim in policy_rows.claims.items():
            claims.setdefault(key, claim)
        blocks.update(policy_rows.blocks)

    # Validate every numeric claim and non-recommendation wording
    for key, claim in claims.items():
        rendered_sentence = claim.text.replace(
            "{value}",
            (str(claim.numeric_value) if claim.numeric_value is not None else "Not available"),
        )
        block_id = claim_block_ids.get(key)
        try:
            validate_sentence(
                rendered_sentence,
                blocks,
                tuple(filter(None, (block_id, *claim.block_ids))),
            )
        except NumericUnsupported as exc:
            raise AppError("CROSSCHECK_FAILED", str(exc), ref=key) from exc

    return claims, blocks


# Stored exception rows use the short database names of Spec 7 (and older task
# names); the report always uses the six FR-EXC-01 categories.
_STORED_CATEGORY = {
    "MISSING": "MISSING",
    "MISSING_DOC": "MISSING",
    "CONFLICT": "CONFLICTING",
    "CONFLICTING": "CONFLICTING",
    "CONFLICT_OPEN": "CONFLICTING",
    "STALE": "STALE",
    "STALE_INPUT": "STALE",
    "UNSUPPORTED": "UNSUPPORTED",
    "CALC_BLOCKED": "UNSUPPORTED",
    "LOW_CONFIDENCE": "LOW_CONFIDENCE",
    "OCR_UNREADABLE": "LOW_CONFIDENCE",
    "POLICY": "POLICY_BREACH",
    "POLICY_BREACH": "POLICY_BREACH",
    "POLICY_FAIL": "POLICY_BREACH",
}


def _stored_exception(item: ExceptionRecord) -> PureExceptionRecord:
    category = _STORED_CATEGORY.get(item.category)
    if category is None:
        raise AppError(
            "VALIDATION_ERROR",
            f"Unknown stored exception category: {item.category}",
            ref=item.id,
        )
    return make_exception(
        ExceptionSignal(
            category=category,
            ref=item.id,
            code=item.category,
            field_key=item.ref_id,
            pdf_page_index=None,
            action=f"Review {item.ref_type} {item.ref_id}",
            owner=item.owner or "MAKER",
            severity=item.severity,
        )
    )


def _derived_exceptions(
    db: Session, deal_id: str, stale: frozenset[str]
) -> list[PureExceptionRecord]:
    """Blocked calculations, failed rules and unreadable pages taken from stored state."""
    records: list[PureExceptionRecord] = []
    for metric in latest_metrics(db, deal_id):
        if metric.status == "BLOCKED" and metric.id not in stale:
            records.append(
                make_exception(
                    ExceptionSignal(
                        category="UNSUPPORTED",
                        ref=metric.id,
                        code=metric.exception_code or "CALC_BLOCKED",
                        field_key=metric.formula_key,
                        pdf_page_index=None,
                        action="Supply the missing or comparable inputs and recalculate",
                        owner="MAKER",
                        severity="HIGH",
                    )
                )
            )
    latest_run = db.scalar(
        select(ComplianceRun)
        .where(ComplianceRun.deal_id == deal_id)
        .order_by(ComplianceRun.created_at.desc(), ComplianceRun.id.desc())
        .limit(1)
    )
    if latest_run is not None:
        for result, rule_key in db.execute(
            select(ComplianceResult, PolicyRule.rule_key)
            .join(PolicyRule, PolicyRule.id == ComplianceResult.rule_id)
            .where(
                ComplianceResult.run_id == latest_run.id,
                or_(
                    ComplianceResult.verdict == "FAIL",
                    ComplianceResult.reason_code == "POLICY_CONFLICT",
                ),
            )
            .order_by(PolicyRule.rule_key)
        ):
            if result.reason_code == "POLICY_CONFLICT":
                # Two sources in the bank's pack disagree: both readings go to a person.
                records.append(
                    make_exception(
                        ExceptionSignal(
                            category="CONFLICTING",
                            ref=result.id,
                            code="POLICY_SOURCE_CONFLICT",
                            field_key=rule_key,
                            pdf_page_index=None,
                            action="Confirm with the bank which source applies; both are shown",
                            owner="CHECKER",
                            severity="HIGH",
                        )
                    )
                )
                continue
            records.append(
                make_exception(
                    ExceptionSignal(
                        category="POLICY_BREACH",
                        ref=result.id,
                        code=result.reason_code or "POLICY_FAIL",
                        field_key=rule_key,
                        pdf_page_index=None,
                        action="Record a deviation note or decline; the system never decides",
                        owner="CHECKER",
                        severity="CRITICAL",
                    )
                )
            )
    for page, document in db.execute(
        select(Page, Document)
        .join(Document, Document.id == Page.document_id)
        .where(Document.deal_id == deal_id, Page.status == "UNREADABLE")
        .order_by(Document.id, Page.pdf_page_index)
    ):
        records.append(
            make_exception(
                ExceptionSignal(
                    category="LOW_CONFIDENCE",
                    ref=page.id,
                    code="OCR_UNREADABLE",
                    field_key=f"document:{document.id}",
                    pdf_page_index=page.pdf_page_index,
                    action="Read the page by hand or upload a clearer copy",
                    owner="MAKER",
                    severity="MEDIUM",
                )
            )
        )
    return records


def _collect_deal_exceptions(
    db: Session,
    deal_id: str,
    accepted: list[AcceptedFactRecord],
    readiness: Readiness,
) -> tuple[PureExceptionRecord, ...]:
    records = [
        _stored_exception(item)
        for item in db.scalars(
            select(ExceptionRecord)
            .where(ExceptionRecord.deal_id == deal_id, ExceptionRecord.status == "OPEN")
            .order_by(ExceptionRecord.id)
        )
    ]
    for conflict in db.scalars(
        select(Conflict).where(Conflict.deal_id == deal_id, Conflict.status == "OPEN")
    ).all():
        records.append(
            make_exception(
                ExceptionSignal(
                    category="CONFLICTING",
                    ref=conflict.id,
                    code=f"OPEN_CONFLICT_{conflict.kind}",
                    field_key=conflict.field_key,
                    pdf_page_index=None,
                    action="Resolve conflict via /api/v1/conflicts/{id}/decision",
                    owner="MAKER",
                    severity="HIGH",
                )
            )
        )
    for rec in accepted:
        if rec.state == "STALE":
            records.append(
                make_exception(
                    ExceptionSignal(
                        category="STALE",
                        ref=rec.accepted_value_id,
                        code="STALE_ACCEPTED_INPUT",
                        field_key=rec.field_key,
                        pdf_page_index=rec.pdf_page_index,
                        action="Re-verify and accept fresh value",
                        owner="MAKER",
                        severity="HIGH",
                    )
                )
            )
    stale = stale_metric_ids(db, deal_id, accepted)
    for metric in latest_metrics(db, deal_id):
        if metric.id in stale:
            records.append(
                make_exception(
                    ExceptionSignal(
                        category="STALE",
                        ref=metric.id,
                        code="STALE_INPUT",
                        field_key=metric.formula_key,
                        pdf_page_index=None,
                        action="Recalculate with current values",
                        owner="MAKER",
                        severity="HIGH",
                    )
                )
            )
    records.extend(_derived_exceptions(db, deal_id, stale))
    for gate in readiness.gates:
        if not gate.closed and gate.name == "MANDATORY_FIELDS":
            for missing_key in gate.blockers:
                records.append(
                    make_exception(
                        ExceptionSignal(
                            category="MISSING",
                            ref=f"field:{missing_key}",
                            code="MANDATORY_FIELD_MISSING",
                            field_key=missing_key,
                            pdf_page_index=None,
                            action="Accept verified candidate for mandatory field",
                            owner="MAKER",
                            severity="HIGH",
                        )
                    )
                )
    records.extend(extra_exceptions(db, deal_id, tuple(readiness.open_gates)))
    return tuple(records)


def _claim_label(key: str) -> str:
    field, _, period = key.partition("__")
    return field_with_period(field, period) if period else field_label(field)


def _plain(value: Decimal) -> str:
    """500.00 -> "500", 50.88 -> "50.88": the value without trailing zeros."""
    text = f"{value.normalize():f}"
    return text


def _replaced_value(db: Session, row: AcceptedValue | None) -> str:
    """The value a person's correction replaced: the superseded version's reading."""
    if row is None or not row.supersedes_id:
        return ""
    previous = db.get(AcceptedValue, row.supersedes_id)
    candidate = db.get(FieldCandidate, previous.candidate_id) if previous is not None else None
    if candidate is None:
        return ""
    if candidate.value_decimal is not None:
        return _plain(candidate.value_decimal)
    return candidate.value_text or ""


def _iso(moment: object) -> str:
    return moment.isoformat() if hasattr(moment, "isoformat") else str(moment or "")


def _acceptances(db: Session, ids: list[str]) -> dict[str, AcceptedValue]:
    if not ids:
        return {}
    rows = db.scalars(select(AcceptedValue).where(AcceptedValue.id.in_(ids)))
    return {row.id: row for row in rows}


def _readers(db: Session, ids: list[str]) -> dict[str, str]:
    wanted = [i for i in ids if i]
    if not wanted:
        return {}
    return dict(
        db.execute(
            select(FieldCandidate.id, FieldCandidate.reader).where(FieldCandidate.id.in_(wanted))
        ).all()
    )


def _collect_audit_records(
    db: Session,
    deal_id: str,
    accepted: list[AcceptedFactRecord],
    claims: dict[str, Claim],
) -> tuple[AuditRecord, ...]:
    records: list[AuditRecord] = []
    acceptances = _acceptances(db, [rec.accepted_value_id for rec in accepted])
    readers = _readers(db, [rec.candidate_id for rec in accepted])
    for rec in accepted:
        value = str(rec.value_decimal) if rec.value_decimal is not None else rec.value_text
        shown = _plain(rec.value_decimal) if rec.value_decimal is not None else (value or "")
        row = acceptances.get(rec.accepted_value_id)
        corrected = readers.get(rec.candidate_id) == "HUMAN"
        replaced = _replaced_value(db, row) if corrected else ""
        records.append(
            AuditRecord(
                kind="Extracted Field Record",
                ref=rec.accepted_value_id,
                payload={
                    "field_key": rec.field_key,
                    "period_key": rec.period_key,
                    "value": value,
                    "state": rec.state,
                    "pdf_page_index": rec.pdf_page_index,
                    # Flat columns for the audit export (source, page, value, who, why, when).
                    "source_file": rec.file_name,
                    "page_or_section": (
                        f"{field_with_period(rec.field_key, rec.period_key)}, "
                        f"PDF page {rec.pdf_page_index}"
                    ),
                    "original_value": replaced if corrected else shown,
                    "revised_value": shown if corrected else "",
                    "reviewer": row.accepted_by if row is not None else "",
                    "reason": row.reason if row is not None else "",
                    "timestamp": _iso(row.accepted_at) if row is not None else "",
                    "version": row.version if row is not None else "",
                },
            )
        )
    for mrun in db.scalars(select(MetricRun).where(MetricRun.deal_id == deal_id)).all():
        records.append(
            AuditRecord(
                kind="Calculated Metric Record",
                ref=mrun.id,
                payload={
                    "formula_key": mrun.formula_key,
                    "status": mrun.status,
                    "value": (
                        str(mrun.result_decimal) if mrun.result_decimal is not None else None
                    ),
                    "period": mrun.period,
                    "source_file": "System calculation",
                    "page_or_section": f"{formula_name(mrun.formula_key)}, {mrun.period}",
                    "original_value": (
                        f"{mrun.result_decimal} {mrun.unit}".strip()
                        if mrun.result_decimal is not None
                        else mrun.exception_code or mrun.status
                    ),
                    "timestamp": _iso(mrun.executed_at or mrun.created_at),
                    "version": mrun.engine_version,
                },
            )
        )
    rule_keys = dict(db.execute(select(PolicyRule.id, PolicyRule.rule_key)).all())
    for crun in db.scalars(select(ComplianceRun).where(ComplianceRun.deal_id == deal_id)).all():
        for cres in db.scalars(
            select(ComplianceResult).where(ComplianceResult.run_id == crun.id)
        ).all():
            records.append(
                AuditRecord(
                    kind="Compliance Test Record",
                    ref=cres.id,
                    payload={
                        "run_id": crun.id,
                        "verdict": cres.verdict,
                        "reason": cres.reason_code,
                        "source_file": "Policy check",
                        "page_or_section": check_name(rule_keys.get(cres.rule_id, "")),
                        "original_value": cres.verdict,
                        "timestamp": _iso(crun.created_at),
                    },
                )
            )
    for sec in db.scalars(select(NoteSection).where(NoteSection.deal_id == deal_id)).all():
        records.append(
            AuditRecord(
                kind="IC Note Section",
                ref=sec.id,
                payload={
                    "name": sec.name,
                    "status": sec.status,
                    "version": sec.version,
                },
            )
        )
    if not any(r.kind == "IC Note Section" for r in records):
        for key, claim in claims.items():
            records.append(
                AuditRecord(
                    kind="IC Note Section",
                    ref=f"claim:{key}",
                    payload={
                        "badge": claim.badge,
                        "evidence_id": claim.evidence_id,
                        "source_file": claim.file_name or "",
                        "page_or_section": f"IC note figure: {_claim_label(key)}",
                        "original_value": claim.badge,
                    },
                )
            )
    for ev in db.scalars(
        select(AuditEvent).where(AuditEvent.deal_id == deal_id).order_by(AuditEvent.seq)
    ):
        records.append(
            AuditRecord(
                kind="Audit Event",
                ref=f"seq:{ev.seq}",
                payload=event_to_dict(ev),
            )
        )
    return tuple(records)


def _collect_schema_records(
    db: Session,
    deal_id: str,
    accepted: list[AcceptedFactRecord],
    template: NoteTemplate,
    claims: dict[str, Claim],
    candidate_values: dict[str, str],
) -> dict[str, list[dict[str, object]]]:
    """The five brief records (R25) from stored state; see app.outputs.schema_records."""
    extracted = []
    for rec in accepted:
        candidate = db.get(FieldCandidate, rec.candidate_id) if rec.candidate_id else None
        extracted.append(
            record(
                "extracted_field_records",
                field_name=rec.field_key,
                value=(rec.value_decimal if rec.value_decimal is not None else rec.value_text),
                unit=rec.unit_canonical,
                period=rec.period_key,
                source_file=rec.file_name,
                page_or_section=(
                    f"PDF page {rec.pdf_page_index}, printed "
                    f"{rec.printed_page_label or NOT_AVAILABLE}"
                ),
                confidence=None if candidate is None else candidate.confidence,
                validation_status=(
                    rec.state
                    if candidate is None
                    else f"{rec.state}; {candidate.validation_status}"
                ),
            )
        )
    stale = stale_metric_ids(db, deal_id, accepted)
    metrics = []
    for metric in sorted(latest_metrics(db, deal_id), key=lambda run: run.formula_key):
        inputs = {
            link.role: link.value_decimal
            for link in db.scalars(
                select(MetricInput)
                .where(MetricInput.metric_run_id == metric.id)
                .order_by(MetricInput.role)
            )
        }
        definition = FORMULA_REGISTRY.get(metric.formula_key)
        status = "STALE" if metric.id in stale else metric.status
        metrics.append(
            record(
                "calculated_metric_records",
                metric=metric.formula_key,
                result=metric.result_decimal,
                formula=None if definition is None else definition.expression,
                inputs=inputs,
                period=metric.period,
                unit=metric.unit,
                exception_status=(
                    f"{status}: {metric.exception_code}" if metric.exception_code else status
                ),
            )
        )
    compliance = []
    latest_run = db.scalar(
        select(ComplianceRun)
        .where(ComplianceRun.deal_id == deal_id)
        .order_by(ComplianceRun.created_at.desc(), ComplianceRun.id.desc())
        .limit(1)
    )
    if latest_run is not None:
        for result, rule in db.execute(
            select(ComplianceResult, PolicyRule)
            .join(PolicyRule, PolicyRule.id == ComplianceResult.rule_id)
            .where(ComplianceResult.run_id == latest_run.id)
            .order_by(PolicyRule.rule_key)
        ):
            compliance.append(
                record(
                    "compliance_test_records",
                    rule=rule.rule_key,
                    policy_clause=rule.clause_ref,
                    threshold=(
                        result.threshold_decimal
                        if result.threshold_decimal is not None
                        else rule.threshold
                    ),
                    actual_value=result.actual_decimal,
                    status=result.verdict,
                    reviewer_note=result.reviewer_note,
                )
            )
    reviewer_status = {
        section.name: section.status
        for section in db.scalars(
            select(NoteSection).where(NoteSection.deal_id == deal_id).order_by(NoteSection.version)
        )
    }
    events = []
    for event in db.scalars(
        select(AuditEvent).where(AuditEvent.deal_id == deal_id).order_by(AuditEvent.seq)
    ):
        before, after = event.before_json or {}, event.after_json or {}
        events.append(
            record(
                "audit_events",
                action=event.action,
                actor=f"{event.actor_kind}:{event.actor_id}",
                timestamp=event.created_at.isoformat(),
                before_value=(
                    change_side_value(before, None, candidate_values) if before else None
                ),
                after_value=(change_side_value(after, None, candidate_values) if after else None),
                reason=event.reason,
                version=after.get("version", f"seq {event.seq}"),
            )
        )
    return {
        "extracted_field_records": extracted,
        "calculated_metric_records": metrics,
        "compliance_test_records": compliance,
        "ic_note_sections": note_section_records(template, claims, reviewer_status),
        "audit_events": events,
    }


def _persist_output_build(
    db: Session,
    *,
    deal_id: str,
    kind: str,
    file_path: Path,
    state_digest: str,
    cross_check_status: str,
) -> OutputBuild:
    max_ver = db.scalar(
        select(func.max(OutputBuild.version)).where(
            OutputBuild.deal_id == deal_id,
            OutputBuild.kind == kind,
        )
    )
    digest = hashlib.sha256(file_path.read_bytes()).hexdigest()
    row = OutputBuild(
        id=new_uuid(),
        deal_id=deal_id,
        kind=kind,
        version=int(max_ver or 0) + 1,
        path=str(file_path),
        sha256=digest,
        built_from_state_hash=state_digest,
        cross_check_status=cross_check_status,
    )
    db.add(row)
    db.flush()
    return row


def _build_to_dict(row: OutputBuild) -> dict[str, Any]:
    return {
        "output_id": row.id,
        "deal_id": row.deal_id,
        "kind": row.kind,
        "version": row.version,
        "sha256": row.sha256,
        "built_from_state_hash": row.built_from_state_hash,
        "cross_check_status": row.cross_check_status,
        "download_url": f"/api/v1/outputs/{row.id}/download",
    }


@router.get("/deals/{deal_id}/readiness")
def get_deal_readiness(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Evaluate and return the six readiness gates for a deal."""
    deal = require_deal_access(db, deal_id, actor)
    accepted = load_accepted_facts(db, deal_id)
    readiness = _evaluate_deal_readiness(db, deal, accepted)
    return make_envelope(
        {
            "deal_id": deal_id,
            "can_export_final": readiness.can_export_final,
            "open_gates": list(readiness.open_gates),
            "draft_watermark": readiness.draft_watermark,
            "gates": [
                {"name": g.name, "closed": g.closed, "blockers": list(g.blockers)}
                for g in readiness.gates
            ],
        }
    )


@router.post("/deals/{deal_id}/reviews")
def record_deal_review(
    deal_id: _DealIdPath,
    body: DealReviewBody,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Record a Maker, Checker, or Approver sign-off with distinct-actor separation."""
    action_map = {
        "MAKER": Action.SUBMIT_MAKER,
        "CHECKER": Action.SIGN_CHECKER,
        "APPROVER": Action.APPROVE_IC_READY,
    }
    required_action = action_map[body.role]
    require_human_action(actor, required_action)
    require_deal_access(db, deal_id, actor)

    prior_reviews = db.scalars(
        select(Review).where(Review.deal_id == deal_id, Review.decision == "APPROVED")
    ).all()
    if body.role in {"CHECKER", "APPROVER"}:
        for prior in prior_reviews:
            if prior.role != body.role:
                ensure_distinct_actor(
                    acting_user_id=actor.id,
                    prior_user_id=prior.user_id,
                    context=f"deal_{body.role.lower()}_signoff",
                )

    review = Review(
        id=new_uuid(),
        deal_id=deal_id,
        version=1,
        role=body.role,
        user_id=actor.id,
        decision=body.decision,
        comment=body.comment.strip(),
    )
    db.add(review)
    db.commit()

    audit_seq = record_audit_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action="DEAL_REVIEW_SIGNED",
        ref_type="review",
        ref_id=review.id,
        after_json={"role": body.role, "decision": body.decision, "user_id": actor.id},
        reason=review.comment,
    )
    return make_envelope(
        {
            "review_id": review.id,
            "deal_id": deal_id,
            "role": review.role,
            "decision": review.decision,
            "user_id": review.user_id,
            "audit_seq": audit_seq,
        }
    )


@router.get("/deals/{deal_id}/outputs")
def list_latest_deal_outputs(
    deal_id: _DealIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """The latest draft of each output kind for a deal (metadata only, never file paths)."""
    require_deal_access(db, deal_id, actor)
    rows = db.scalars(
        select(OutputBuild)
        .where(OutputBuild.deal_id == deal_id)
        .order_by(OutputBuild.version.desc(), OutputBuild.created_at.desc())
    ).all()
    latest: dict[str, dict[str, Any]] = {}
    for row in rows:
        latest.setdefault(row.kind, _build_to_dict(row))
    return make_envelope({"deal_id": deal_id, "builds": latest})


def _policy_line(claim: Claim | None) -> str:
    """A policy or exposure row as one readable line with its clause, without internal ids."""
    if claim is None:
        return "Not available"
    parts = [claim, *claim.extra]
    text = " ".join(
        part.text.replace(
            "{value}", str(part.numeric_value) if part.numeric_value is not None else "-"
        )
        for part in parts
    )
    text = re.sub(r"\bINR\s+", "₹", text)
    return f"{text} Source: {claim.file_name}." if claim.file_name else text


def _clean_ic_note(
    db: Session,
    deal_id: str,
    accepted: list[AcceptedFactRecord],
    metrics: dict[str, Any],
    policy_rows: PolicyNoteRows,
    banner: str,
    digest: str,
    titles: tuple[str, ...],
) -> IcNote:
    """The memo-style note people read; AI wording is added only when enabled and checked."""

    def rows(pairs: list[tuple[str, str]]) -> list[tuple[str, str]]:
        return [(label, _policy_line(policy_rows.claims.get(key))) for label, key in pairs]

    groups = rule_groups(policy_rows.rows)
    deviation = policy_rows.claims.get("policy_deviation")
    policy = PolicyInputs(
        guidelines=groups["guidelines"],
        limits=groups["limits"],
        regulatory=groups["regulatory"],
        proposal=rows(policy_rows.proposal),
        exposure=rows(policy_rows.exposure),
        summary=" ".join(
            part
            for part in (
                compliance_counts(policy_rows.rows),
                deviation.text if deviation is not None else "",
            )
            if part
        ),
    )
    note = build_ic_note(
        accepted, metrics=metrics, policy=policy, banner=banner, titles=titles, state_hash=digest
    )
    if not note_ai_enabled():
        return note
    excerpts = narrative_excerpts(db, deal_id)
    draft = draft_narrative(note, excerpts, deal_id=deal_id)
    if draft is None:
        return note
    return build_ic_note(
        accepted,
        metrics=metrics,
        policy=policy,
        banner=banner,
        ai_draft=draft,
        titles=titles,
        state_hash=digest,
    )


@router.post("/deals/{deal_id}/outputs/{kind}")
def build_deal_outputs(
    deal_id: _DealIdPath,
    kind: _OutputKindPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.DRAFT_NOTE_SECTIONS))],
    body: OutputBuildBody | None = None,
) -> dict[str, Any]:
    """Build one or all four outputs with Formula Twin, numeric guard, and cross-checks."""
    require_human_action(actor, Action.DRAFT_NOTE_SECTIONS)
    deal = require_deal_access(db, deal_id, actor)
    req_body = body or OutputBuildBody()

    accepted = load_accepted_facts(db, deal_id)
    sources, metric_specs, accepted_decimals = _prepare_excel_inputs(accepted, req_body.price_basis)

    latest_crun = db.scalar(
        select(ComplianceRun)
        .where(ComplianceRun.deal_id == deal_id)
        .order_by(ComplianceRun.created_at.desc())
    )
    latest_results: list[ComplianceResult] = []
    pack_sha = "NONE"
    if latest_crun is not None:
        latest_results = list(
            db.scalars(
                select(ComplianceResult).where(ComplianceResult.run_id == latest_crun.id)
            ).all()
        )
        pack_row = db.get(PolicyPack, latest_crun.pack_id)
        if pack_row is not None:
            pack_sha = pack_row.sha256

    template = _load_deal_template(deal.board)
    build_state = BuildState(
        accepted_values=accepted_decimals,
        policy_pack_digest=pack_sha,
        formula_versions={fid: "1" for fid in sorted(FORMULA_REGISTRY)},
        template_version=template.version,
        model_version="off",
        prompt_version="off",
    )
    digest = state_hash(build_state)

    artifact_root = get_artifact_dir() / deal_id
    artifact_root.mkdir(parents=True, exist_ok=True)
    run_tag = new_uuid()[:8]

    excel_build = build_workbook(sources, metric_specs)
    policy_rows = _policy_note_rows(db, deal_id, latest_crun, latest_results)
    fill_policy_sheets(excel_build.workbook, policy_rows.rows, policy_rows.figures)
    proposal_raw = policy_rows.figures.get("bank.proposed_application_rs")
    fill_allocation_sheet(
        excel_build.workbook,
        {
            rec.field_key: rec.value_decimal
            for rec in accepted
            if rec.state == "ACCEPTED" and rec.value_decimal is not None
        },
        proposal_amount=Decimal(proposal_raw) if proposal_raw else None,
    )
    excel_path = artifact_root / f"ipo_working_{run_tag}.xlsx"

    template = with_policy_rows(template, policy_rows)
    claims, _ = _build_deal_claims_and_guard(
        deal,
        accepted,
        dict(excel_build.expected),
        dict(excel_build.input_cells),
        latest_results,
        policy_rows,
    )
    for narrative_key, narrative_claim in narrative_claims(db, deal_id).items():
        claims.setdefault(narrative_key, narrative_claim)
    claim_keys = tuple(claims.keys())
    cited_keys = frozenset(
        k for k, c in claims.items() if c.evidence_id and c.file_name and c.pdf_page_index >= 0
    )
    readiness = _evaluate_deal_readiness(
        db,
        deal,
        accepted,
        mandatory_fields=req_body.mandatory_fields,
        note_claims=claim_keys,
        cited_claims=cited_keys,
    )
    if readiness.draft_watermark:
        excel_build.workbook["Summary"]["A2"] = readiness.draft_watermark
    exc_records = _collect_deal_exceptions(db, deal_id, accepted, readiness)
    fill_working_sheets(
        excel_build.workbook,
        accepted,
        dict(excel_build.expected),
        exc_records,
    )

    note_build = build_note(
        template,
        claims,
        draft_watermark=readiness.draft_watermark,
        built_from_state_hash=digest,
    )
    try:
        for _sec_title, blocks, rows in note_build.rendered_sections:
            for text in (*blocks, *(value for _, value in rows)):
                validate_prose(strip_citations(text))
    except NumericUnsupported as exc:
        raise AppError("CROSSCHECK_FAILED", str(exc), ref=deal_id) from exc

    cross_status = "PASS"
    builds: dict[str, dict[str, Any]] = {}
    targets = (
        ("excel", "note_docx", "note_pdf", "exceptions", "audit") if kind == "all" else (kind,)
    )
    ic_note = (
        _clean_ic_note(
            db,
            deal_id,
            accepted,
            dict(excel_build.expected),
            policy_rows,
            readiness.draft_watermark,
            digest,
            tuple(section.title for section in template.sections),
        )
        if {"note_docx", "note_pdf"} & set(targets)
        else None
    )

    if "excel" in targets or kind == "all":
        try:
            save_working_verified(excel_build, excel_path, build_state)
        except TwinMismatch as exc:
            raise AppError("TWIN_MISMATCH", str(exc), ref=deal_id) from exc

    if kind == "all":
        try:
            cross_output_check(excel_path, excel_build, note_build)
        except CrossOutputMismatch as exc:
            raise AppError("CROSSCHECK_FAILED", str(exc), ref=deal_id) from exc

    if "excel" in targets:
        row = _persist_output_build(
            db,
            deal_id=deal_id,
            kind="excel",
            file_path=excel_path,
            state_digest=digest,
            cross_check_status=cross_status,
        )
        builds["excel"] = _build_to_dict(row)

    if "note_docx" in targets:
        docx_path = artifact_root / f"ic_note_{run_tag}.docx"
        assert ic_note is not None
        save_ic_docx(ic_note, docx_path)
        row = _persist_output_build(
            db,
            deal_id=deal_id,
            kind="note_docx",
            file_path=docx_path,
            state_digest=digest,
            cross_check_status=cross_status,
        )
        builds["note_docx"] = _build_to_dict(row)

    if "note_pdf" in targets:
        pdf_path = artifact_root / f"ic_note_{run_tag}.pdf"
        assert ic_note is not None
        save_ic_pdf(ic_note, pdf_path)
        row = _persist_output_build(
            db,
            deal_id=deal_id,
            kind="note_pdf",
            file_path=pdf_path,
            state_digest=digest,
            cross_check_status=cross_status,
        )
        builds["note_pdf"] = _build_to_dict(row)

    if "exceptions" in targets:
        exc_report = build_exception_report(exc_records, digest)
        exc_xlsx = artifact_root / f"exceptions_{run_tag}.xlsx"
        exc_pdf = artifact_root / f"exceptions_{run_tag}.pdf"
        save_exception_report(exc_report, exc_xlsx, exc_pdf)
        row = _persist_output_build(
            db,
            deal_id=deal_id,
            kind="exceptions",
            file_path=exc_xlsx,
            state_digest=digest,
            cross_check_status=cross_status,
        )
        builds["exceptions"] = _build_to_dict(row)

    if "audit" in targets:
        audit_records = _collect_audit_records(db, deal_id, accepted, claims)
        candidate_values = {
            candidate.id: (
                str(candidate.value_decimal)
                if candidate.value_decimal is not None
                else candidate.value_text or "Not available"
            )
            for candidate in db.scalars(
                select(FieldCandidate).where(FieldCandidate.deal_id == deal_id)
            )
        }
        audit_pack = build_audit_pack(audit_records, digest, candidate_values)
        audit_xlsx = artifact_root / f"audit_pack_{run_tag}.xlsx"
        audit_json = artifact_root / f"audit_pack_{run_tag}.json"
        audit_csv = artifact_root / f"audit_pack_{run_tag}.csv"
        save_audit_pack(audit_pack, audit_xlsx, audit_json)
        save_audit_csv(audit_pack, audit_csv)
        row = _persist_output_build(
            db,
            deal_id=deal_id,
            kind="audit",
            file_path=audit_json,
            state_digest=digest,
            cross_check_status=cross_status,
        )
        builds["audit"] = _build_to_dict(row)
        schema_json = artifact_root / f"schema_records_{run_tag}.json"
        save_schema_records(
            schema_json,
            deal_id=deal_id,
            built_from_state_hash=digest,
            records=_collect_schema_records(
                db, deal_id, accepted, template, claims, candidate_values
            ),
        )
        for export_kind, export_path in (
            ("audit_xlsx", audit_xlsx),
            ("audit_csv", audit_csv),
            ("schema_records", schema_json),
        ):
            export_row = _persist_output_build(
                db,
                deal_id=deal_id,
                kind=export_kind,
                file_path=export_path,
                state_digest=digest,
                cross_check_status=cross_status,
            )
            builds[export_kind] = _build_to_dict(export_row)

    if (
        kind == "all"
        and deal.state not in {"MAKER_APPROVED", "CHECKER_APPROVED", "IC_READY"}
        and set(readiness.open_gates) <= {"MAKER_CHECKER"}
    ):
        deal.state = "DRAFT_READY"
    recorded_state = deal.state
    db.commit()
    audit_seq = record_audit_event(
        db,
        deal_id=deal_id,
        actor_id=actor.id,
        actor_kind="USER",
        action="OUTPUT_BUILT",
        ref_type="deal",
        ref_id=deal_id,
        after_json={
            "kind": kind,
            "deal_state": recorded_state,
            "built_from_state_hash": digest,
            "cross_check_status": cross_status,
            "output_ids": {k: v["output_id"] for k, v in builds.items()},
        },
        reason=f"Built output(s): {', '.join(sorted(builds))}",
    )
    return make_envelope(
        {
            "deal_id": deal_id,
            "kind": kind,
            "built_from_state_hash": digest,
            "cross_check_status": cross_status,
            "can_export_final": readiness.can_export_final,
            "open_gates": list(readiness.open_gates),
            "builds": builds,
            "audit_seq": audit_seq,
        }
    )


@router.get("/outputs/{output_id}")
def get_output_metadata(
    output_id: _OutputIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
) -> dict[str, Any]:
    """Return output artifact metadata (never exposes local filesystem paths)."""
    build = db.get(OutputBuild, output_id)
    if build is None:
        raise AppError("NOT_FOUND", "Output build not found", ref=output_id)
    deal = require_deal_access(db, build.deal_id, actor)
    accepted = load_accepted_facts(db, deal.id)
    readiness = _evaluate_deal_readiness(db, deal, accepted)
    data = _build_to_dict(build)
    data["can_export_final"] = readiness.can_export_final
    data["open_gates"] = list(readiness.open_gates)
    return make_envelope(data)


@router.get("/outputs/{output_id}/download")
def download_output_artifact(
    output_id: _OutputIdPath,
    db: Annotated[Session, Depends(get_db)],
    actor: Annotated[User, Depends(require_action(Action.READ_AUDIT_REPLAY_EXPORT))],
    final: bool = Query(default=True),
) -> Response:
    """Download an output build; refuses final export while any readiness gate is open."""
    build = db.get(OutputBuild, output_id)
    if build is None:
        raise AppError("NOT_FOUND", "Output build not found", ref=output_id)
    deal = require_deal_access(db, build.deal_id, actor)

    accepted = load_accepted_facts(db, deal.id)
    readiness = _evaluate_deal_readiness(db, deal, accepted)
    if final and not readiness.can_export_final:
        raise AppError(
            "GATE_OPEN",
            readiness.draft_watermark,
            ref=output_id,
            details={"open_gates": list(readiness.open_gates)},
        )

    artifact_path = Path(build.path)
    if not artifact_path.is_file():
        raise AppError("NOT_FOUND", "Output artifact content unavailable", ref=output_id)

    media_types = {
        ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pdf": "application/pdf",
        ".json": "application/json",
        ".csv": "text/csv; charset=utf-8",
    }
    ext = artifact_path.suffix.lower()
    safe_name = f"{deal.id}_{build.kind}_v{build.version}{ext}"
    return Response(
        content=artifact_path.read_bytes(),
        media_type=media_types.get(ext, "application/octet-stream"),
        headers={"Content-Disposition": f'attachment; filename="{safe_name}"'},
    )
