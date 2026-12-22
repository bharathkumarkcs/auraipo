"""SYNTHETIC Part 2 slice through the application services without HTTP."""

import json
from collections.abc import Iterator
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from typing import Any, Literal, cast

import pytest
from app.api import routes_outputs
from app.api.routes_calculations import (
    CalculationRunBody,
    list_deal_metrics,
    run_deal_calculations,
)
from app.api.routes_conflicts import ConflictDecisionBody, decide_conflict
from app.api.routes_outputs import (
    DealReviewBody,
    OutputBuildBody,
    build_deal_outputs,
    download_output_artifact,
    get_deal_readiness,
    record_deal_review,
)
from app.api.routes_policy import ComplianceRunBody, run_deal_compliance
from app.conflicts.detector import Candidate, detect_conflict
from app.db import create_session_factory, init_db
from app.errors import AppError
from app.models.calc import MetricRun
from app.models.conflicts import Conflict, ConflictMember
from app.models.deals import Deal
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.outputs import OutputBuild
from app.models.policy import ExceptionRecord, PolicyPack, PolicyRule
from app.models.review import User
from app.outputs.note import load_template
from app.review.audit_chain import canonical_json, genesis_hash, verify_chain
from docx import Document
from openpyxl import load_workbook
from sqlalchemy.orm import Session

DEAL = "synthetic-decision"
FACTS = {
    "post_issue_shares": ("1000", "SHARES"),
    "price": ("50", "INR_PER_SHARE"),
    "pat": ("25", "INR"),
    "revenue": ("500", "INR"),
    "issue.fees": ("5", "INR"),
    "issue.expenses": ("10", "INR"),
    "issue.fresh_amount": ("500", "INR"),
    "issue.ofs_amount": ("80", "INR"),
    "issue.fresh_shares": ("10", "SHARES"),
    "issue.ofs_shares": ("2", "SHARES"),
}


@pytest.fixture
def decision_db(tmp_path: Path) -> Iterator[Session]:
    factory = create_session_factory(f"sqlite:///{(tmp_path / 'decision.sqlite').as_posix()}")
    init_db(factory)
    with factory() as db:
        db.add(
            Deal(
                id=DEAL,
                name="SYNTHETIC Deal",
                issuer="SYNTHETIC",
                board="MAINBOARD",
                created_by="u-maker",
                policy_pack_id="synthetic-pack",
            )
        )
        db.add(
            PolicyPack(
                id="synthetic-pack",
                name="SYNTHETIC",
                status="APPROVED",
                board="MAINBOARD",
                sha256="a" * 64,
            )
        )
        db.flush()
        for field, (value, unit) in FACTS.items():
            db.add(
                FieldCandidate(
                    id=f"candidate.{field}",
                    deal_id=DEAL,
                    field_key=field,
                    value_decimal=Decimal(value),
                    unit_canonical=unit,
                    pdf_page_index=2,
                    printed_page_label="3",
                    reader="RULE",
                )
            )
            db.flush()
            db.add(
                AcceptedValue(
                    deal_id=DEAL,
                    field_key=field,
                    candidate_id=f"candidate.{field}",
                    accepted_by="u-maker",
                )
            )
        for key, input_ref, threshold in (
            ("SYNTHETIC.pass", "pat", "20"),
            ("SYNTHETIC.fail", "revenue", "600"),
        ):
            db.add(
                PolicyRule(
                    pack_id="synthetic-pack",
                    rule_key=key,
                    input_ref=input_ref,
                    operator="GTE",
                    threshold=Decimal(threshold),
                )
            )
        db.add(
            ExceptionRecord(
                id="synthetic-open-item",
                deal_id=DEAL,
                category="MISSING_DOC",
                ref_type="document",
                ref_id="synthetic-document",
            )
        )
        db.commit()
        yield db
    factory.kw["bind"].dispose()


def _actor(db: Session, role: str) -> User:
    user = db.get(User, f"u-{role}")
    assert user is not None
    return user


def _resolve_conflict(db: Session, maker: User) -> None:
    disagreement = detect_conflict(
        (
            Candidate(
                "candidate.issue.fees",
                "issue.fees",
                "synthetic",
                1,
                Decimal(5),
                pdf_page_index=2,
            ),
            Candidate(
                "candidate.other.fees",
                "issue.fees",
                "synthetic",
                1,
                Decimal(6),
                pdf_page_index=5,
            ),
        )
    )
    assert disagreement is not None
    db.add(
        FieldCandidate(
            id="candidate.other.fees",
            deal_id=DEAL,
            field_key="issue.fees",
            value_decimal=Decimal(6),
            pdf_page_index=5,
            reader="RULE",
        )
    )
    db.add(
        Conflict(
            id="synthetic-conflict",
            deal_id=DEAL,
            field_key="issue.fees",
            kind=disagreement.kind,
        )
    )
    db.flush()
    for rank, item in enumerate(disagreement.candidates, 1):
        db.add(
            ConflictMember(
                conflict_id="synthetic-conflict",
                candidate_id=item.candidate_id,
                ladder_rank=rank,
            )
        )
    db.commit()
    readiness = get_deal_readiness(DEAL, db, maker)["result"]
    assert "CONFLICTS" in readiness["open_gates"]
    reason = "Verified the primary fee table"
    decision = decide_conflict(
        "synthetic-conflict",
        ConflictDecisionBody(chosen_candidate_id="candidate.issue.fees", reason=reason),
        db,
        maker,
    )["result"]
    assert decision["reason"] == reason
    assert set(decision["retained_candidate_ids"]) == {
        item.candidate_id for item in disagreement.candidates
    }


def _verify_artifacts(db: Session, builds: dict[str, Any]) -> None:
    def artifact(kind: str) -> Path:
        row = db.get(OutputBuild, builds[kind]["output_id"])
        assert row is not None
        return Path(row.path)

    book = load_workbook(artifact("excel"))
    assert book["Sources"]["C1"].value == "Source"
    assert "PDF page: 2" in book["Sources"]["B2"].comment.text
    assert book["Valuation"]["B2"].data_type == "f"
    assert book["Summary"]["A2"].value.startswith("DRAFT:")
    template = Path(__file__).resolve().parents[3] / "templates" / "ic_note_mainboard.yaml"
    headings = {paragraph.text for paragraph in Document(artifact("note_docx")).paragraphs}  # type: ignore[arg-type]
    # The header block is the memo table at the top of the note; every other section is a heading
    titles = {section.title for section in load_template(template).sections} - {"Header Block"}
    assert titles <= headings
    report = load_workbook(artifact("exceptions"))
    assert "synthetic-open-item" in {row[4] for row in report.active.values if len(row) > 4}
    audit = json.loads(artifact("audit").read_text(encoding="utf-8"))
    events = [item["payload"] for item in audit["records"] if item["kind"] == "Audit Event"]
    assert len(events) >= 3
    previous = genesis_hash(DEAL)
    for seq, event in enumerate(events, 1):
        assert event.pop("prev_hash") == previous
        event_hash = event.pop("hash")
        assert event["seq"] == seq
        assert sha256((previous + canonical_json(event)).encode()).hexdigest() == event_hash
        previous = event_hash


def test_decision_walkthrough(decision_db: Session) -> None:
    db = decision_db
    maker = _actor(db, "maker")
    assert len(FACTS) == 10
    calculations = run_deal_calculations(
        DEAL, CalculationRunBody(formulas=["FM-04", "FM-16"]), db, maker
    )["result"]["results"]
    assert {row["formula_id"]: (row["status"], Decimal(row["value"])) for row in calculations} == {
        "FM-04": ("OK", Decimal(5)),
        "FM-16": ("OK", Decimal(50000)),
    }
    results = run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)["result"]["results"]
    assert {row["rule_key"]: row["verdict"] for row in results} == {
        "SYNTHETIC.pass": "PASS",
        "SYNTHETIC.fail": "FAIL",
    }
    _resolve_conflict(db, maker)
    body = OutputBuildBody(mandatory_fields=list(FACTS))
    response = build_deal_outputs(DEAL, "all", db, maker, body)["result"]
    assert response["cross_check_status"] == "PASS"
    builds = response["builds"]
    assert {"excel", "note_docx", "exceptions", "audit"} <= set(builds)
    _verify_artifacts(db, builds)
    output_id = builds["excel"]["output_id"]
    with pytest.raises(AppError) as exc:
        download_output_artifact(output_id, db, maker, final=True)
    assert exc.value.code == "GATE_OPEN"
    for role in ("maker", "checker"):
        record_deal_review(
            DEAL,
            DealReviewBody(
                role=cast(Literal["MAKER", "CHECKER", "APPROVER"], role.upper()),
                comment="Checked evidence",
            ),
            db,
            _actor(db, role),
        )
    assert not get_deal_readiness(DEAL, db, maker)["result"]["open_gates"]
    assert download_output_artifact(output_id, db, maker, final=True).body
    assert verify_chain(db, DEAL)["valid"]


def test_output_build_returns_409_when_excel_disagrees(
    decision_db: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    original_build = routes_outputs.build_workbook  # type: ignore[attr-defined]

    def change_formula(*args: Any, **kwargs: Any) -> Any:
        result = original_build(*args, **kwargs)
        sheet, cell = result.metric_cells["market_cap"]
        result.workbook[sheet][cell] = "=1"
        return result

    monkeypatch.setattr(routes_outputs, "build_workbook", change_formula)
    with pytest.raises(AppError) as exc:
        build_deal_outputs(DEAL, "excel", decision_db, _actor(decision_db, "maker"))
    assert (exc.value.code, exc.value.http_status) == ("TWIN_MISMATCH", 409)


def test_correction_reopens_readiness_and_marks_dependent_metric_stale(
    decision_db: Session,
) -> None:
    db = decision_db
    maker = _actor(db, "maker")
    run_deal_calculations(DEAL, CalculationRunBody(formulas=["FM-04", "FM-16"]), db, maker)
    run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)
    record_deal_review(DEAL, DealReviewBody(role="MAKER", comment="Checked values"), db, maker)
    record_deal_review(
        DEAL,
        DealReviewBody(role="CHECKER", comment="Checked values"),
        db,
        _actor(db, "checker"),
    )
    assert get_deal_readiness(DEAL, db, maker)["result"]["can_export_final"]

    db.add(
        FieldCandidate(
            id="candidate.pat-corrected",
            deal_id=DEAL,
            field_key="pat",
            value_decimal=Decimal(26),
            unit_canonical="INR",
            pdf_page_index=3,
            reader="HUMAN",
        )
    )
    db.flush()
    db.add(
        AcceptedValue(
            deal_id=DEAL,
            field_key="pat",
            candidate_id="candidate.pat-corrected",
            version=2,
            accepted_by=maker.id,
            reason="Confirmed corrected profit",
        )
    )
    db.commit()
    metrics = list_deal_metrics(DEAL, db, maker, 50, 0)["result"]["items"]
    assert {item["formula_id"]: item["status"] for item in metrics} == {
        "FM-04": "STALE",
        "FM-16": "OK",
    }
    stale = next(item for item in metrics if item["status"] == "STALE")
    stale_run = db.get(MetricRun, stale["metric_id"])
    assert stale_run is not None
    assert stale_run.status == "OK"
    assert "RULES_RUN" in get_deal_readiness(DEAL, db, maker)["result"]["open_gates"]
