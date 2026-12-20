"""In-process SQLite + T2 API probe of the 12-step slice from P2 summary JSON inputs."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import tempfile
from collections.abc import Iterator
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

from app.api.envelope import make_envelope
from app.api.routes_audit import router as audit_router
from app.api.routes_calculations import router as calc_router
from app.api.routes_conflicts import router as conflicts_router
from app.api.routes_outputs import router as outputs_router
from app.api.routes_policy import router as policy_router
from app.db import create_session_factory, get_db, init_db
from app.errors import AppError
from app.models.deals import Deal
from app.models.fields import FieldCandidate
from app.models.review import User
from app.readiness.gates import ExceptionSignal, make_exception
from app.workflow.state import DealWorkflow
from eval.scoring.bench_report import score_bench_reports
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session


@dataclass(frozen=True)
class Step:
    number: int
    status: str
    reason: str


@dataclass(frozen=True)
class SliceProbe:
    extract_sha256: str
    facts_sha256: str
    ingested_candidates: int
    readiness_can_export_final: bool
    open_gates: tuple[str, ...]
    exception_report_hash: str
    audit_pack_hash: str
    steps: tuple[Step, ...]
    route_checks: dict[str, str]


OUTPUT_TYPES = ("excel", "note_docx", "exceptions", "audit")


def _download_verified_outputs(
    client: TestClient, builds: dict, headers: dict[str, str]
) -> dict[str, str]:
    verified: dict[str, str] = {}
    for kind in OUTPUT_TYPES:
        build = builds.get(kind)
        if build is None:
            continue
        response = client.get(build["download_url"], headers=headers, params={"final": False})
        digest = hashlib.sha256(response.content).hexdigest()
        if response.status_code == 200 and response.content and digest == build["sha256"]:
            verified[kind] = digest
    return verified


def _policy_pack_state() -> tuple[str, bool, str]:
    pack_path = Path(__file__).resolve().parents[2] / "policy" / "packs" / "mainboard.yaml"
    if not pack_path.exists():
        return "MISSING", False, "MISSING"
    raw = pack_path.read_text(encoding="utf-8")
    approved = "status: APPROVED" in raw and "TO_BE_MAPPED" not in raw
    status = "APPROVED" if approved else "DRAFT_TO_BE_MAPPED"
    return status, approved, hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _build_probe_app(db_url: str) -> FastAPI:
    sf = create_session_factory(db_url)
    init_db(sf)
    app = FastAPI()
    app.state.session_factory = sf
    app.state.db_initialized = True

    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content=make_envelope(
                {"message": exc.message, "details": exc.details},
                status="ERROR",
                exceptions=[{"category": "SYSTEM", "code": exc.code, "ref": exc.ref}],
            ),
        )

    def _override_db() -> Iterator[Session]:
        with sf() as session:
            yield session

    app.dependency_overrides[get_db] = _override_db
    app.include_router(conflicts_router)
    app.include_router(calc_router)
    app.include_router(policy_router)
    app.include_router(outputs_router)
    app.include_router(audit_router)
    return app


def probe_slice(
    extract_path: Path,
    facts_path: Path | None = None,
    *,
    gold_path: Path | None = None,
    gold_key_map_path: Path | None = None,
) -> SliceProbe:
    extract_bytes = extract_path.read_bytes()
    extract_sha256 = hashlib.sha256(extract_bytes).hexdigest()
    extract = json.loads(extract_bytes, parse_float=Decimal)
    by_field = extract.get("by_field")
    if not isinstance(by_field, dict):
        raise ValueError("Expected P2 aggregate extract report")

    if facts_path is not None and facts_path.exists():
        facts_bytes = facts_path.read_bytes()
        facts_sha256 = hashlib.sha256(facts_bytes).hexdigest()
        facts = json.loads(facts_bytes, parse_float=Decimal)
    else:
        facts_sha256 = "NONE"
        facts = {}

    now = datetime(2026, 12, 13, tzinfo=UTC)
    flow = DealWorkflow("probe-deal")
    for action, role, actor in (
        ("upload", "MAKER", "probe-maker"),
        ("parse_done", "SYSTEM", "worker"),
        ("extraction_done", "SYSTEM", "worker"),
        ("open_exceptions", "SYSTEM", "worker"),
    ):
        flow.transition(action, role, actor, now)

    route_checks: dict[str, str] = {}
    with tempfile.TemporaryDirectory(prefix="p2_probe_") as tmp_dir:
        tmp_path = Path(tmp_dir)
        prev_artifact_dir = os.environ.get("ARTIFACT_DIR")
        os.environ["ARTIFACT_DIR"] = str(tmp_path / "artifacts")
        sf = None
        try:
            db_url = f"sqlite:///{(tmp_path / 'probe.sqlite').as_posix()}"
            app = _build_probe_app(db_url)
            sf = app.state.session_factory
            with sf() as db:
                db.add(
                    User(
                        id="probe-maker",
                        display_name="SYNTHETIC Maker",
                        role_set=["MAKER"],
                        active=True,
                    )
                )
                db.add(
                    Deal(
                        id="probe-deal",
                        name="SYNTHETIC P2 probe",
                        issuer="SYNTHETIC",
                        board="MAINBOARD",
                        created_by="probe-maker",
                    )
                )
                db.flush()
                for item in facts.get("misses", []):
                    got = str(item.get("got", "")).strip()
                    if got:
                        db.add(
                            FieldCandidate(
                                deal_id="probe-deal",
                                field_key=str(item["key"]),
                                value_text=got,
                                reader="P2_BENCH_REPORT",
                                validation_status="PENDING",
                            )
                        )
                db.commit()
                candidates = list(db.scalars(select(FieldCandidate)).all())

            count = len(candidates)
            page_pairs = facts.get("page_agrees_with_gold", {})
            page_pair_count = len(page_pairs) if isinstance(page_pairs, dict) else 0
            not_disclosed = facts.get("not_disclosed", [])
            nd_count = len(not_disclosed) if isinstance(not_disclosed, list) else 0

            with TestClient(app) as client:
                headers = {"X-Acting-User": "probe-maker"}

                # Step 4 via T2 calculations route
                r_calc = client.post(
                    "/api/v1/deals/probe-deal/calculations/run",
                    headers=headers,
                    json={"price_basis": "cap"},
                )
                calc_rows = r_calc.json()["result"]["results"] if r_calc.status_code == 200 else []
                calc_ok = sum(1 for row in calc_rows if row["status"] == "OK")
                route_checks["calculations_run"] = (
                    f"HTTP {r_calc.status_code} (ok={calc_ok}, total={len(calc_rows)})"
                )

                # Step 5 via T2 policy route
                r_pol = client.post(
                    "/api/v1/deals/probe-deal/compliance/run",
                    headers=headers,
                    json={},
                )
                pol_rows = r_pol.json()["result"]["results"] if r_pol.status_code == 200 else []
                route_checks["compliance_run"] = (
                    f"HTTP {r_pol.status_code} (rules={len(pol_rows)}, "
                    f"pack_status={r_pol.json()['result'].get('policy_pack_status', 'NONE')})"
                    if r_pol.status_code == 200
                    else f"HTTP {r_pol.status_code}"
                )

                # Step 7 via T2 outputs route (all 4 outputs + cross-check)
                mandatory_keys = sorted(
                    {str(key) for key in by_field} | {c.field_key for c in candidates}
                )
                r_out = client.post(
                    "/api/v1/deals/probe-deal/outputs/all",
                    headers=headers,
                    json={"mandatory_fields": mandatory_keys, "price_basis": "cap"},
                )
                out_res = r_out.json()["result"]
                builds = out_res["builds"]
                state_digest = out_res["built_from_state_hash"]
                excel_id = builds["excel"]["output_id"]
                verified_outputs = _download_verified_outputs(client, builds, headers)
                route_checks["outputs_all"] = (
                    f"HTTP {r_out.status_code} ({len(verified_outputs)}/4 verified downloads, "
                    f"cross_check={out_res['cross_check_status']})"
                )

                # Step 6 via T2 readiness + final download gate check
                r_rdy = client.get("/api/v1/deals/probe-deal/readiness", headers=headers)
                rdy_res = r_rdy.json()["result"]
                can_export_final = bool(rdy_res["can_export_final"])
                open_gates = tuple(str(g) for g in rdy_res["open_gates"])
                r_dl_final = client.get(
                    f"/api/v1/outputs/{excel_id}/download?final=true",
                    headers=headers,
                )
                dl_code = r_dl_final.json()["exceptions"][0]["code"]
                route_checks["final_download_gate"] = f"HTTP {r_dl_final.status_code} ({dl_code})"

                # Audit hash-chain verification via P1 audit route
                r_aud = client.get("/api/v1/deals/probe-deal/audit/verify", headers=headers)
                aud_valid = bool(r_aud.json()["result"]["valid"])
                aud_count = int(r_aud.json()["result"]["count"])
                route_checks["audit_verify"] = (
                    f"HTTP {r_aud.status_code} (valid={aud_valid}, count={aud_count})"
                )
        finally:
            if sf is not None:
                bind = sf.kw.get("bind")
                if bind is not None:
                    bind.dispose()
            if prev_artifact_dir is None:
                os.environ.pop("ARTIFACT_DIR", None)
            else:
                os.environ["ARTIFACT_DIR"] = prev_artifact_dir

    exception_keys = sorted(
        {str(key) for key in by_field} | {candidate.field_key for candidate in candidates}
    )
    open_exceptions = tuple(
        make_exception(
            ExceptionSignal(
                category="MISSING",
                ref=f"probe:{key}",
                code="PENDING_OR_SUMMARY_ONLY",
                field_key=key,
                pdf_page_index=None,
                action="Verify per-row numeric value, unit, and box on RHP page",
                owner="MAKER",
                severity="HIGH",
            )
        )
        for key in exception_keys
    )
    pack_status, _policy_approved, _pack_digest = _policy_pack_state()

    blocked_transition = ""
    try:
        flow.transition("review_complete", "MAKER", "probe-maker", now, preconditions_met=False)
    except AppError as exc:
        blocked_transition = exc.code

    if gold_path is not None and facts_path is not None and gold_path.exists():
        bench = score_bench_reports(
            gold_path,
            extract_path,
            facts_path,
            gold_key_map_path=gold_key_map_path,
        )
        dt = bench.disclosed_totals
        nt = bench.not_disclosed_totals
        step12 = Step(
            12,
            "PARTIAL",
            "Tonbo draft scorecard runs via eval.scoring.bench_report "
            f"(disclosed match={dt['match']}, mismatch={dt['mismatch']}, "
            f"no_prediction={dt['no_prediction']}, no_mapping={dt['no_mapping']}; "
            f"not_disclosed match={nt['match']}); blocked on absent unseen Mainboard RHP, "
            "unseen SME RHP, and unverified Tonbo gold",
        )
    else:
        step12 = Step(
            12,
            "BLOCKED",
            "Draft gold/facts/key map not provided to run bench_report; "
            "unseen Mainboard/SME RHP and verified scorecards absent",
        )

    steps = (
        Step(
            1,
            "PARTIAL",
            f"SQLite deal registered, DealWorkflow at {flow.state}, and {len(open_exceptions)} "
            "missing-evidence ExceptionRecords constructed; blocked on the POST /deals "
            "& document upload/checklist routes and frozen Tonbo pack",
        ),
        Step(
            2,
            "PARTIAL" if (count or by_field) else "BLOCKED",
            f"{count} explicit got strings ingested as PENDING FieldCandidates ({len(by_field)} "
            f"extract.json by_field keys, {page_pair_count} page pairs, {nd_count} not_disclosed); "
            "aggregate counts in extract.json omit per-row numbers, boxes, units, and page blocks",
        ),
        Step(
            3,
            "BLOCKED",
            "extract.json has 0 conflicting Reader A/B pairs (cross_check_p93_vs_p333.differ=[]); "
            "routes_conflicts.py verified separately by T1 tests",
        ),
        Step(
            4,
            "BLOCKED",
            f"T2 POST /calculations/run executed ({route_checks['calculations_run']}, "
            f"{route_checks['audit_verify']}); all formulas BLOCKED on 0 accepted Decimal "
            "inputs in extract.json",
        ),
        Step(
            5,
            "BLOCKED",
            f"T2 POST /compliance/run executed ({route_checks['compliance_run']}); "
            f"policy/packs/mainboard.yaml is {pack_status} and 0 accepted inputs exist "
            "in extract.json",
        ),
        Step(
            6,
            "BLOCKED",
            f"T2 GET /readiness & /download?final=true enforced "
            f"({route_checks['final_download_gate']}, can_export_final={can_export_final}, "
            f"open_gates={','.join(open_gates)})",
        ),
        Step(
            7,
            "PARTIAL",
            f"{len(verified_outputs)}/4 output types downloaded and hash-checked "
            f"({route_checks['outputs_all']}, state_hash={state_digest[:12]}...); "
            "Excel/Note contain 0 Tonbo numeric facts due to 0 accepted Decimal inputs",
        ),
        Step(
            8,
            "BLOCKED",
            f"DealWorkflow stays at {flow.state} and blocks sign-off ({blocked_transition}: "
            "preconditions not met until mandatory fields and approved policy pack close gates)",
        ),
        Step(
            9,
            "BLOCKED",
            "0 accepted FieldCandidate versions in probe SQLite from extract.json to supersede "
            "via EvidenceGraph or test stale re-approval",
        ),
        Step(
            10,
            "BLOCKED",
            "P2 JSON summaries lack timestamped per-field version histories "
            "for app.workflow.replay.replay_as_of",
        ),
        Step(
            11,
            "BLOCKED",
            "P8 app/llm quota-out failover state machine, banner events, and approved values "
            "absent from P2 summaries and owned by the reading team",
        ),
        step12,
    )
    return SliceProbe(
        extract_sha256=extract_sha256,
        facts_sha256=facts_sha256,
        ingested_candidates=count,
        readiness_can_export_final=can_export_final,
        open_gates=open_gates,
        exception_report_hash=verified_outputs.get("exceptions", ""),
        audit_pack_hash=verified_outputs.get("audit", ""),
        steps=steps,
        route_checks=route_checks,
    )


def main() -> None:
    parser = argparse.ArgumentParser()
    root = Path(__file__).resolve().parents[2]
    parser.add_argument("--extract", type=Path, default=root / "reports/bench/extract.json")
    parser.add_argument("--facts", type=Path, default=root / "reports/bench/extract_facts.json")
    parser.add_argument("--out", type=Path, default=Path(__file__).with_suffix(".json"))
    parser.add_argument("--gold", type=Path, default=None)
    parser.add_argument("--key-map", type=Path, default=None)
    args = parser.parse_args()
    report = probe_slice(
        args.extract,
        args.facts,
        gold_path=args.gold,
        gold_key_map_path=args.key_map,
    )
    args.out.write_text(json.dumps(asdict(report), indent=2) + "\n", encoding="utf-8")
    print(f"sqlite_candidates={report.ingested_candidates}")
    print(f"extract_sha256={report.extract_sha256} facts_sha256={report.facts_sha256}")
    print(f"readiness_can_export_final={report.readiness_can_export_final}")
    for key, val in report.route_checks.items():
        print(f"route_{key}={val}")
    for step in report.steps:
        print(f"step_{step.number:02}={step.status}: {step.reason}")
    if (
        not report.exception_report_hash
        or not report.audit_pack_hash
        or "(4/4 " not in report.route_checks["outputs_all"]
    ):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
