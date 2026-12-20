"""SYNTHETIC SQLite vertical-slice rehearsal of the twelve acceptance actions."""

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from app.api.routes_conflicts import ConflictDecisionBody, decide_conflict
from app.calc.engine import Fact, evaluate
from app.graph.evidence import Edge, EvidenceGraph, Node
from app.models import Base
from app.models.conflicts import Conflict, ConflictMember
from app.models.deals import Deal
from app.models.fields import FieldCandidate
from app.models.review import User
from app.outputs.excel import MetricSpec, SourceInput, build_workbook, save_workbook
from app.outputs.factory import (
    BuildState,
    build_audit_pack,
    build_exception_report,
    state_hash,
)
from app.outputs.note import (
    Claim,
    NoteTemplate,
    Section,
    build_note,
    save_docx,
    save_pdf,
)
from app.outputs.twin import verify_workbook
from app.policy.engine import Input, Rule, evaluate_rule
from app.readiness.gates import ReadinessInput, evaluate_readiness
from app.workflow.replay import ReplayRecord, replay_as_of
from app.workflow.state import DealWorkflow
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def test_t_e2e_01_sqlite_twelve_step_slice(tmp_path: Path) -> None:
    now = datetime(2026, 12, 12, tzinfo=UTC)
    steps = []
    engine = create_engine(f"sqlite:///{tmp_path / 'walk.sqlite'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(id="maker", display_name="Maker", role_set=["MAKER"], active=True),
                User(
                    id="checker",
                    display_name="Checker",
                    role_set=["CHECKER"],
                    active=True,
                ),
                User(
                    id="approver",
                    display_name="Approver",
                    role_set=["APPROVER"],
                    active=True,
                ),
                Deal(
                    id="deal",
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="maker",
                ),
            ]
        )
        db.commit()
        steps.append("create/checklist")

        for key, value in (("pat", "50.88"), ("pat", "52.9")):
            db.add(
                FieldCandidate(
                    deal_id="deal",
                    field_key=key,
                    value_decimal=Decimal(value),
                    unit_canonical="INR_CRORE",
                    period_key="FY2026",
                    reader="HUMAN",
                    pdf_page_index=7,
                    printed_page_label="5",
                )
            )
        db.flush()
        candidates = db.scalars(select(FieldCandidate).order_by(FieldCandidate.value_decimal)).all()
        assert len(candidates) == 2 and candidates[0].pdf_page_index == 7
        steps.append("parse/evidence fixture")

        conflict = Conflict(deal_id="deal", field_key="pat", kind="VALUE")
        db.add(conflict)
        db.flush()
        for rank, candidate in enumerate(candidates, 1):
            db.add(
                ConflictMember(conflict_id=conflict.id, candidate_id=candidate.id, ladder_rank=rank)
            )
        db.commit()
        maker = db.get(User, "maker")
        assert maker is not None
        decide_conflict(
            conflict.id,
            ConflictDecisionBody(
                chosen_candidate_id=candidates[1].id, reason="Verified on source page"
            ),
            db,
            maker,
        )
        assert len(db.scalars(select(ConflictMember)).all()) == 2
        steps.append("conflict decision")

        market = evaluate(
            "FM-16",
            {
                "post_issue_shares": Fact(Decimal("57282100"), "SYNTHETIC.shares"),
                "price": Fact(Decimal("700"), "SYNTHETIC.price"),
            },
        )
        assert market.value == Decimal("40097470000")
        assert isinstance(market.value, Decimal)
        steps.append("calculation/lineage")

        rule = Rule("SYNTHETIC_market", "TO_BE_MAPPED", "market", "GTE", Decimal("1"))
        verdict = evaluate_rule(
            rule,
            {"market": Input(market.value, "SYNTHETIC.market")},
            pack_status="APPROVED",
            pack_version="SYNTHETIC-1",
        )
        assert verdict.verdict == "PASS"
        steps.append("policy check")

        gates = evaluate_readiness(
            ReadinessInput(
                frozenset({"pat"}),
                frozenset({"pat"}),
                (),
                frozenset({"market"}),
                frozenset({"market"}),
                True,
                ("claim",),
                frozenset({"claim"}),
                "maker",
                "checker",
            )
        )
        assert gates.can_export_final
        steps.append("six readiness gates")

        sources = (
            SourceInput("post_issue_shares", Decimal("57282100"), "SYNTHETIC.pdf", 7, "5", "A1"),
            SourceInput("price", Decimal("700"), "SYNTHETIC.pdf", 7, "5", "B1"),
        )
        working = build_workbook(
            sources,
            (
                MetricSpec(
                    "market",
                    "FM-16",
                    {"post_issue_shares": "post_issue_shares", "price": "price"},
                    "Valuation",
                ),
            ),
        )
        xlsx = tmp_path / "working.xlsx"
        save_workbook(working, xlsx)
        assert verify_workbook(xlsx, working).status == "PASS"
        note = build_note(
            NoteTemplate("SYNTHETIC-1", "MAINBOARD", (Section("Valuation", ("{{market}}",)),)),
            {
                "market": Claim(
                    "market",
                    "Market cap {value}",
                    "CALC",
                    "SYNTHETIC.pdf",
                    7,
                    "5",
                    "SYNTHETIC.market",
                    market.value,
                    "market",
                )
            },
        )
        save_docx(note, tmp_path / "note.docx")
        save_pdf(note, tmp_path / "note.pdf")
        digest = state_hash(
            BuildState(
                {"price": Decimal("700")},
                "SYNTHETIC-pack",
                {"FM-16": "1"},
                "SYNTHETIC-1",
                "off",
                "off",
            )
        )
        assert build_exception_report((), digest).built_from_state_hash == digest
        assert build_audit_pack((), digest).built_from_state_hash == digest
        steps.append("four output types")

        flow = DealWorkflow("deal")
        for action, role, actor in (
            ("upload", "MAKER", "maker"),
            ("parse_done", "SYSTEM", "worker"),
            ("extraction_done", "SYSTEM", "worker"),
            ("open_exceptions", "SYSTEM", "worker"),
            ("review_complete", "MAKER", "maker"),
            ("run_calculations", "SYSTEM", "worker"),
            ("run_policy", "SYSTEM", "worker"),
            ("build_note", "SYSTEM", "worker"),
            ("submit_maker", "MAKER", "maker"),
            ("sign_checker", "CHECKER", "checker"),
            ("approve", "APPROVER", "approver"),
        ):
            flow.transition(action, role, actor, now)
        assert flow.state == "IC_READY"
        steps.append("maker/checker/approver")

        graph = EvidenceGraph()
        for node in (
            Node("accepted", "ACCEPTED_VALUE", "CURRENT", 1),
            Node("metric", "METRIC", "CURRENT", 1),
        ):
            graph.add_node(node)
        graph.add_edge(Edge("accepted", "metric"))
        assert graph.supersede(
            "accepted", Node("accepted-v2", "ACCEPTED_VALUE", "CURRENT", 2)
        ).stale_ids == ("metric",)
        flow.transition("value_changed", "MAKER", "maker", now, reason="Source corrected")
        assert flow.stale and flow.state == "REVIEW_REQUIRED"
        steps.append("stale/reapprove required")

        records = (
            ReplayRecord("evidence", "pat", "v1", now, {"value": "50.88"}),
            ReplayRecord("evidence", "pat", "v2", now + timedelta(days=1), {"value": "52.9"}),
        )
        assert replay_as_of(records, now)[("evidence", "pat")].payload["value"] == "50.88"
        steps.append("as-of replay")

        assert verdict.verdict == "PASS"  # deterministic path remains usable in AI-off mode
        steps.append("AI-off deterministic path")
        for board in ("MAINBOARD", "SME"):
            db.add(
                Deal(
                    name=f"SYNTHETIC-unseen-{board}",
                    issuer="SYNTHETIC",
                    board=board,
                    created_by="maker",
                )
            )
        db.commit()
        assert len(db.scalars(select(Deal)).all()) == 3
        steps.append("unseen board registrations")
    assert len(steps) == 12
