"""T2 red-first tests for routes_policy.py."""

from __future__ import annotations

from collections.abc import Iterator
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

import pytest
from app.api.routes_bank_figures import router as bank_figures_router
from app.api.routes_policy import _quote_review_data, router
from app.db import get_db
from app.errors import AppError
from app.models import Base
from app.models.deals import Deal
from app.models.documents import Document
from app.models.fields import AcceptedValue, FieldCandidate
from app.models.policy import PolicyPack, PolicyRule
from app.models.review import AuditEvent, User
from app.review.audit_chain import verify_chain
from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse
from fastapi.testclient import TestClient
from sqlalchemy import Engine, create_engine, select
from sqlalchemy.orm import Session

if TYPE_CHECKING:
    from httpx2 import Response


def test_policy_route_exposes_quote_review_fields_from_saved_check() -> None:
    result = _quote_review_data("PUB.ICDR.R16_1")
    assert result["quote_status"] == "AMBIGUOUS"
    assert result["quote_needs_person"] is True
    assert result["quote_review_message"] == "quote needs a person to check"
    result_nf = _quote_review_data("PUB.SCRR.R19_2_B")
    assert result_nf["quote_status"] == "NOT_FOUND"
    assert result_nf["quote_needs_person"] is True
    assert result_nf["quote_review_message"] == "quote needs a person to check"


def test_compliance_reports_the_selected_local_policy(
    policy_client: tuple[TestClient, Engine],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local = tmp_path / "local"
    local.mkdir()
    (local / "test-policy.yaml").write_text(
        "pack: AU_IPO_MAINBOARD\nversion: as supplied\nboard: MAINBOARD\nstatus: DRAFT\n"
        "rules:\n- rule_key: SYNTHETIC.LOCAL\n  clause_ref: Synthetic section, page 1\n"
        "  input: synthetic.fact\n  operator: GTE\n  threshold: '10'\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("POLICY_PACK_DIR", str(local))
    client, engine = policy_client
    with Session(engine) as db:
        committed = PolicyPack(
            id="pack-committed-before-overlay",
            name="AU_IPO_MAINBOARD",
            board="MAINBOARD",
            version=1,
            status="APPROVED",
            created_by="u-maker",
            sha256="previous-committed-digest",
        )
        db.add(committed)
        deal = db.get(Deal, "deal-1")
        assert deal is not None
        deal.policy_pack_id = committed.id
        db.commit()
    headers = {"X-Acting-User": "u-maker"}
    response = client.post("/api/v1/deals/deal-1/compliance/run", json={}, headers=headers)
    assert response.status_code == 200, response.text
    run = response.json()["result"]
    assert run["policy_pack_source"] == "overlay"
    assert run["status"] == "MANUAL_REVIEW"
    assert run["approval_route"] == {
        "committee": "TO_BE_MAPPED",
        "final_approver": "TO_BE_MAPPED",
        "deviation_allowed": "NOT_YET_TESTABLE",
    }
    assert run["policy_pack_file"] == "test-policy.yaml"
    assert [(row["rule_key"], row["verdict"]) for row in run["results"]] == [
        ("SYNTHETIC.LOCAL", "MANUAL_REVIEW")
    ]
    saved = client.get(f"/api/v1/compliance-runs/{run['run_id']}", headers=headers)
    assert saved.json()["result"]["policy_pack_file"] == "test-policy.yaml"


@pytest.fixture
def policy_client(tmp_path: Path) -> Iterator[tuple[TestClient, Engine]]:
    engine = create_engine(
        f"sqlite:///{tmp_path / 'policy_route.sqlite'}",
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(id="u-maker", display_name="Maker", role_set=["MAKER"], active=True),
                User(
                    id="u-maker-2",
                    display_name="Maker 2",
                    role_set=["MAKER"],
                    active=True,
                ),
                User(
                    id="u-checker",
                    display_name="Checker",
                    role_set=["CHECKER"],
                    active=True,
                ),
                User(
                    id="u-policy",
                    display_name="Policy Owner",
                    role_set=["POLICY_OWNER"],
                    active=True,
                ),
                User(
                    id="u-reviewer",
                    display_name="Reviewer",
                    role_set=["REVIEWER"],
                    active=True,
                ),
                User(id="u-ai", display_name="AI", role_set=["AI"], active=True),
                Deal(
                    id="deal-1",
                    name="SYNTHETIC Policy Deal",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Deal(
                    id="deal-conf",
                    name="SYNTHETIC Conf Policy Deal",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="u-maker",
                ),
                Document(
                    id="doc-conf",
                    deal_id="deal-conf",
                    filename="conf.pdf",
                    doc_type="POLICY_EXTRACT",
                    confidentiality="CONFIDENTIAL",
                    sha256="c" * 64,
                    size_bytes=100,
                    storage_path="conf.pdf",
                ),
                PolicyPack(
                    id="pack-1",
                    name="AU_IPO_MAINBOARD_SYNTHETIC",
                    board="MAINBOARD",
                    version=1,
                    status="DRAFT",
                    created_by="u-maker",
                    sha256="d" * 64,
                ),
                PolicyRule(
                    id="r-1",
                    pack_id="pack-1",
                    rule_key="IPO.RATING.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="rating.grade",
                    operator="GE_ORDINAL",
                    unit="GRADE",
                ),
                PolicyRule(
                    id="r-2",
                    pack_id="pack-1",
                    rule_key="IPO.MARKET_CAP.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.FM-16",
                    operator="GTE",
                    threshold=Decimal("20000000000"),
                    unit="INR",
                ),
                PolicyRule(
                    id="r-3",
                    pack_id="pack-1",
                    rule_key="IPO.PROFIT.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.profit_metric",
                    operator="GT",
                    threshold=Decimal("0"),
                    unit="INR",
                ),
                PolicyRule(
                    id="r-4",
                    pack_id="pack-1",
                    rule_key="IPO.FREE_FLOAT.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.FM-24",
                    operator="GTE",
                    threshold=Decimal("10"),
                    unit="PERCENT",
                ),
                PolicyRule(
                    id="r-5",
                    pack_id="pack-1",
                    rule_key="IPO.BANK_HOLDING.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.FM-25",
                    operator="LT",
                    threshold=Decimal("1"),
                    unit="PERCENT",
                ),
                PolicyRule(
                    id="r-6",
                    pack_id="pack-1",
                    rule_key="IPO.GROUP_CONCENTRATION.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.FM-28.resulting_exposure",
                    operator="LTE",
                    threshold=Decimal("500000000"),
                    unit="INR",
                ),
                PolicyRule(
                    id="r-7",
                    pack_id="pack-1",
                    rule_key="IPO.STOP_LOSS.001",
                    clause_ref="TO_BE_MAPPED",
                    input_ref="calc.FM-31",
                    operator="GTE",
                    threshold=Decimal("0"),
                    unit="INR",
                ),
            ]
        )
        # Accepted facts: Rating (PASS), Market Cap (PASS), Free Float (FAIL < 10),
        # Bank Holding (missing -> MANUAL_REVIEW), Profit (3 yrs > 0 + stub < 0 -> CONDITIONAL)
        cands = [
            FieldCandidate(
                id="c-rate",
                deal_id="deal-1",
                field_key="rating.grade",
                value_text="A",
                reader="HUMAN",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-out",
                deal_id="deal-1",
                field_key="rating.outlook",
                value_text="Stable",
                reader="HUMAN",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-mcap",
                deal_id="deal-1",
                field_key="calc.FM-16",
                value_decimal=Decimal("40097470000"),
                unit_canonical="INR",
                reader="HUMAN",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-ff",
                deal_id="deal-1",
                field_key="calc.FM-24",
                value_decimal=Decimal("8.5"),
                unit_canonical="PERCENT",
                reader="HUMAN",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-p1",
                deal_id="deal-1",
                field_key="fin.pat",
                period_key="FY2024",
                value_decimal=Decimal("100"),
                unit_canonical="INR",
                reader="A",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-p2",
                deal_id="deal-1",
                field_key="fin.pat",
                period_key="FY2025",
                value_decimal=Decimal("200"),
                unit_canonical="INR",
                reader="A",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-p3",
                deal_id="deal-1",
                field_key="fin.pat",
                period_key="FY2026",
                value_decimal=Decimal("300"),
                unit_canonical="INR",
                reader="A",
                validation_status="ACCEPTED",
            ),
            FieldCandidate(
                id="c-stub",
                deal_id="deal-1",
                field_key="fin.pat_latest_stub",
                period_key="Q1FY27",
                value_decimal=Decimal("-15"),
                unit_canonical="INR",
                reader="A",
                validation_status="ACCEPTED",
            ),
        ]
        db.add_all(cands)
        db.flush()
        for idx, cand in enumerate(cands, 1):
            db.add(
                AcceptedValue(
                    id=f"acc-{idx}",
                    deal_id="deal-1",
                    field_key=cand.field_key,
                    period_key=cand.period_key,
                    candidate_id=cand.id,
                    accepted_by="u-maker",
                    version=1,
                )
            )
        db.commit()

    app = FastAPI()
    app.include_router(router)
    app.include_router(bank_figures_router)

    def session_override() -> Iterator[Session]:
        with Session(engine) as db:
            yield db

    @app.exception_handler(AppError)
    def app_error(_request: Request, exc: AppError) -> JSONResponse:
        return JSONResponse(
            status_code=exc.http_status,
            content={
                "status": "ERROR",
                "exceptions": [{"code": exc.code, "ref": exc.ref}],
            },
        )

    app.dependency_overrides[get_db] = session_override
    with TestClient(app) as client:
        yield client, engine
    engine.dispose()


def test_policy_auth_roles_and_wrong_deal(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, _ = policy_client
    payload = {"policy_pack_id": "pack-1"}
    assert client.post("/api/v1/deals/deal-1/compliance/run", json=payload).status_code == 403
    assert (
        client.post(
            "/api/v1/deals/deal-1/compliance/run",
            headers={"X-Acting-User": "u-reviewer"},
            json=payload,
        ).status_code
        == 403
    )
    r_ai = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        headers={"X-Acting-User": "u-ai"},
        json=payload,
    )
    assert r_ai.status_code == 403
    assert r_ai.json()["exceptions"][0]["code"] == "AI_ACTOR_FORBIDDEN"
    assert (
        client.post(
            "/api/v1/deals/missing/compliance/run",
            headers={"X-Acting-User": "u-maker"},
            json=payload,
        ).status_code
        == 404
    )
    assert (
        client.post(
            "/api/v1/deals/deal-1/compliance/run",
            headers={"X-Acting-User": "u-maker-2"},
            json=payload,
        ).status_code
        == 403
    )
    assert (
        client.post(
            "/api/v1/deals/deal-conf/compliance/run",
            headers={"X-Acting-User": "u-maker"},
            json=payload,
        ).status_code
        == 403
    )
    latest = "/api/v1/deals/{}/compliance-runs/latest"
    assert client.get(latest.format("deal-1")).status_code == 403
    assert (
        client.get(latest.format("deal-1"), headers={"X-Acting-User": "u-maker-2"}).status_code
        == 403
    )
    assert (
        client.get(latest.format("missing"), headers={"X-Acting-User": "u-maker"}).status_code
        == 404
    )
    none_yet = client.get(latest.format("deal-1"), headers={"X-Acting-User": "u-maker"})
    assert none_yet.status_code == 200
    assert none_yet.json()["result"] == {"run_id": None, "results": []}


def test_policy_pack_approval_seven_checks_and_all_verdicts(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, engine = policy_client

    # Maker cannot approve policy pack
    assert (
        client.post(
            "/api/v1/policy-packs/pack-1/approve",
            headers={"X-Acting-User": "u-maker"},
        ).status_code
        == 403
    )

    # Draft pack yields MANUAL_REVIEW for all rules
    r_draft = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        headers={"X-Acting-User": "u-maker"},
        json={"policy_pack_id": "pack-1"},
    )
    assert r_draft.status_code == 200
    draft_verdicts = {r["rule_key"]: r for r in r_draft.json()["result"]["results"]}
    assert len(draft_verdicts) == 7
    assert all(v["verdict"] == "MANUAL_REVIEW" for v in draft_verdicts.values())

    # Distinct POLICY_OWNER approves pack
    r_app = client.post(
        "/api/v1/policy-packs/pack-1/approve",
        headers={"X-Acting-User": "u-policy"},
    )
    assert r_app.status_code == 200
    assert r_app.json()["result"]["status"] == "APPROVED"

    # Run compliance on approved pack -> all 5 verdict types exercised
    r_run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        headers={"X-Acting-User": "u-maker"},
        json={"policy_pack_id": "pack-1"},
    )
    assert r_run.status_code == 200
    res = r_run.json()["result"]
    verdicts = {r["rule_key"]: r for r in res["results"]}
    assert verdicts["IPO.RATING.001"]["verdict"] == "PASS"
    assert verdicts["IPO.MARKET_CAP.001"]["verdict"] == "PASS"
    assert verdicts["IPO.FREE_FLOAT.001"]["verdict"] == "FAIL"
    assert verdicts["IPO.PROFIT.001"]["verdict"] == "CONDITIONAL"
    assert verdicts["IPO.BANK_HOLDING.001"]["verdict"] == "MANUAL_REVIEW"
    assert verdicts["IPO.STOP_LOSS.001"]["verdict"] == "NOT_YET_TESTABLE"
    assert verdicts["IPO.MARKET_CAP.001"]["evidence"]

    # Read-only reviewer can inspect compliance run
    run_id = res["run_id"]
    r_get = client.get(
        f"/api/v1/compliance-runs/{run_id}",
        headers={"X-Acting-User": "u-reviewer"},
    )
    assert r_get.status_code == 200
    assert len(r_get.json()["result"]["results"]) == 7

    # The latest run of a deal can be found without knowing its id (page reloads, scripts).
    latest = client.get(
        "/api/v1/deals/deal-1/compliance-runs/latest",
        headers={"X-Acting-User": "u-reviewer"},
    )
    assert latest.status_code == 200
    assert latest.json()["result"]["run_id"] == run_id
    assert len(latest.json()["result"]["results"]) == 7

    with Session(engine) as db:
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.deal_id == "deal-1").order_by(AuditEvent.seq)
        ).all()
        assert [ev.action for ev in events] == ["COMPLIANCE_RUN", "COMPLIANCE_RUN"]
        assert verify_chain(db, "deal-1")["valid"] is True

    # Self-approval of policy pack by its creator is denied (403 SELF_APPROVAL)
    with Session(engine) as db:
        db.add(
            PolicyPack(
                id="pack-self",
                name="SELF_PACK",
                board="MAINBOARD",
                version=1,
                status="DRAFT",
                created_by="u-policy",
                sha256="f" * 64,
            )
        )
        db.commit()
    r_self = client.post(
        "/api/v1/policy-packs/pack-self/approve",
        headers={"X-Acting-User": "u-policy"},
    )
    assert r_self.status_code == 403
    assert r_self.json()["exceptions"][0]["code"] == "SELF_APPROVAL"

    # Sandbox returns illustrative headroom without recommendation
    r_sbx = client.post(
        "/api/v1/deals/deal-1/sandbox",
        headers={"X-Acting-User": "u-maker"},
        json={
            "proposed_amount": "50000000",
            "limits": {"issuer": "200000000", "cme": "120000000"},
        },
    )
    assert r_sbx.status_code == 200
    sbx = r_sbx.json()["result"]
    assert sbx["illustrative_only"] is True
    assert sbx["maximum_permissible"]["binding_limit"] == "cme"
    assert sbx["remaining_headroom"]["cme"] == "70000000"


def _public_pack_id(client: TestClient, board: str = "MAINBOARD") -> str:
    listed = client.get("/api/v1/policy-packs", headers={"X-Acting-User": "u-maker"})
    assert listed.status_code == 200, listed.text
    items = listed.json()["result"]["items"]
    public = [p for p in items if p["status"] == "PUBLIC_REFERENCE" and p["board"] == board]
    assert len(public) == 1
    return str(public[0]["pack_id"])


def test_public_reference_packs_are_listed_once(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, _engine = policy_client
    first = _public_pack_id(client)
    assert _public_pack_id(client) == first
    assert _public_pack_id(client, "SME")


def test_public_pack_run_shows_sources_and_never_says_compliant(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, engine = policy_client
    with Session(engine) as db:
        facts = [
            ("issue.price_band_floor", Decimal("100")),
            ("issue.price_band_cap", Decimal("130")),
            ("issue.lot_size", Decimal("120")),
        ]
        for index, (key, value) in enumerate(facts):
            db.add(
                FieldCandidate(
                    id=f"c-pub-{index}",
                    deal_id="deal-1",
                    field_key=key,
                    value_decimal=value,
                    unit_canonical="INR_PER_SHARE" if "price" in key else "SHARES",
                    reader="HUMAN",
                    validation_status="ACCEPTED",
                )
            )
            db.flush()
            db.add(
                AcceptedValue(
                    id=f"acc-pub-{index}",
                    deal_id="deal-1",
                    field_key=key,
                    candidate_id=f"c-pub-{index}",
                    accepted_by="u-maker",
                    version=1,
                )
            )
        db.commit()
    pack_id = _public_pack_id(client)
    response = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={"policy_pack_id": pack_id},
        headers={"X-Acting-User": "u-maker"},
    )
    assert response.status_code == 200, response.text
    run = response.json()["result"]
    assert run["policy_pack_status"] == "PUBLIC_REFERENCE"
    assert run["status"] != "COMPLIANT"
    assert "not the bank's approved policy" in run["status_reason"]
    rows = {row["rule_key"]: row for row in run["results"]}
    # SYNTHETIC band 100 to 130: the cap is 130 per cent of the floor, above the 120 per cent limit.
    cap = rows["PUB.ICDR.PRICE_BAND_CAP.001"]
    assert cap["verdict"] == "FAIL"
    assert Decimal(cap["actual"]) == Decimal("130")
    assert cap["source"]["clause"] == "Regulation 29(2)"
    assert cap["source"]["url"].startswith("https://www.sebi.gov.in/")
    assert cap["quote_status"] == "AMBIGUOUS"
    assert cap["quote_needs_person"] is True
    assert cap["quote_review_message"] == "quote needs a person to check"
    assert rows["PUB.SCRR.MIN_PUBLIC_OFFER.FLOOR.001"]["quote_status"] == "NOT_FOUND"
    assert cap["evidence"][0]["derived"] == "derived.price_band_cap_pct_of_floor"
    assert rows["PUB.BANK.CME_AGGREGATE.001"]["reason_code"] == "BANK_FIGURE_REQUIRED"
    assert rows["PUB.BANK.CME_AGGREGATE.001"]["missing_inputs"] == ["bank.cme_aggregate_pct_of_ecb"]
    assert rows["IPO.RATING.001"]["reason_code"] == "BANK_POLICY_INPUT_REQUIRED"
    assert rows["IPO.RATING.001"]["source"] is None
    assert run["status"] == "BREACHED"
    stored = client.get(
        "/api/v1/deals/deal-1/compliance-runs/latest",
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    stored_rows = {row["rule_key"]: row for row in stored["results"]}
    assert stored_rows["PUB.ICDR.PRICE_BAND_CAP.001"]["source"]["id"] == "PUB.ICDR.R29_2"
    assert stored_rows["PUB.ICDR.PRICE_BAND_CAP.001"]["quote_needs_person"] is True
    assert stored_rows["PUB.BANK.CME_AGGREGATE.001"]["missing_inputs"] == [
        "bank.cme_aggregate_pct_of_ecb"
    ]


def test_bank_figures_come_from_the_dated_snapshot(
    policy_client: tuple[TestClient, Engine],
) -> None:
    from app.models.base import utc_now
    from app.models.policy import ExposureSnapshot

    client, engine = policy_client
    with Session(engine) as db:
        snapshot = ExposureSnapshot(
            id="snap-bank",
            deal_id="deal-1",
            as_on_date=utc_now().date(),
            rows=[
                {"key": "bank.cme_aggregate_pct_of_ecb", "value": "12.5"},
                {"key": "bank.cme_direct_pct_of_ecb", "value": "not a number"},
                {"key": "other.thing", "value": "1"},
            ],
        )
        if hasattr(ExposureSnapshot, "accessed_at"):
            snapshot.accessed_at = utc_now()  # type: ignore[attr-defined]
        db.add(snapshot)
        db.commit()
    pack_id = _public_pack_id(client)
    run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={"policy_pack_id": pack_id},
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    rows = {row["rule_key"]: row for row in run["results"]}
    aggregate = rows["PUB.BANK.CME_AGGREGATE.001"]
    assert aggregate["reason_code"] != "BANK_FIGURE_REQUIRED"
    assert aggregate["actual"] == "12.5"
    assert rows["PUB.BANK.CME_DIRECT.001"]["reason_code"] == "BANK_FIGURE_REQUIRED"


def test_public_reference_pack_cannot_be_approved(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, _engine = policy_client
    pack_id = _public_pack_id(client)
    response = client.post(
        f"/api/v1/policy-packs/{pack_id}/approve", headers={"X-Acting-User": "u-policy"}
    )
    assert response.status_code == 409, response.text


def test_default_pack_is_not_replaced_by_the_public_pack(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, _engine = policy_client
    _public_pack_id(client)
    run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={},
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    assert run["policy_pack_status"] != "PUBLIC_REFERENCE"


def _enter_bank_figures(
    client: TestClient,
    figures: dict[str, str],
    user: str = "u-maker",
    as_on: str | None = None,
) -> Response:
    from app.models.base import utc_now

    return client.put(
        "/api/v1/deals/deal-1/bank-figures",
        json={
            "as_on_date": as_on or utc_now().date().isoformat(),
            "figures": figures,
            "note": "SYNTHETIC figures for a test",
        },
        headers={"X-Acting-User": user},
    )


def test_bank_figure_entry_lists_the_figures_the_public_checks_need(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, _engine = policy_client
    response = client.get("/api/v1/deals/deal-1/bank-figures", headers={"X-Acting-User": "u-maker"})
    assert response.status_code == 200, response.text
    result = response.json()["result"]
    keys = {item["key"] for item in result["figures"]}
    assert {
        "bank.cme_aggregate_pct_of_ecb",
        "bank.cme_direct_pct_of_ecb",
        "bank.single_counterparty_pct_of_ecb",
        "bank.group_counterparty_pct_of_ecb",
        "bank.holding_pct_of_issuer_paid_up",
        "bank.holding_pct_of_own_capital_reserves",
    } <= keys
    assert all(item["value"] is None for item in result["figures"])
    assert result["as_on_date"] is None


def test_entered_bank_figures_are_audited_and_used_by_the_public_checks(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, engine = policy_client
    response = _enter_bank_figures(
        client,
        {"bank.cme_aggregate_pct_of_ecb": "12.5", "bank.cme_direct_pct_of_ecb": "25"},
    )
    assert response.status_code == 200, response.text
    assert response.json()["result"]["audit_seq"] >= 1
    shown = client.get(
        "/api/v1/deals/deal-1/bank-figures", headers={"X-Acting-User": "u-maker"}
    ).json()["result"]
    values = {item["key"]: item["value"] for item in shown["figures"]}
    assert values["bank.cme_aggregate_pct_of_ecb"] == "12.5"
    assert values["bank.single_counterparty_pct_of_ecb"] is None
    assert shown["entered_by"] == "u-maker"

    run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={"policy_pack_id": _public_pack_id(client)},
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    rows = {row["rule_key"]: row for row in run["results"]}
    assert rows["PUB.BANK.CME_AGGREGATE.001"]["verdict"] == "PASS"
    assert rows["PUB.BANK.CME_DIRECT.001"]["verdict"] == "FAIL"
    assert rows["PUB.BANK.SINGLE_COUNTERPARTY.001"]["reason_code"] == "BANK_FIGURE_REQUIRED"

    with Session(engine) as db:
        events = db.scalars(
            select(AuditEvent).where(AuditEvent.action == "BANK_FIGURES_ENTERED")
        ).all()
        assert len(events) == 1
        assert events[0].actor_id == "u-maker"
        assert events[0].after_json is not None
        assert events[0].after_json["figures"]["bank.cme_aggregate_pct_of_ecb"] == "12.5"


@pytest.mark.parametrize(
    "figures",
    [
        {"bank.unknown_pct": "1"},
        {"bank.cme_aggregate_pct_of_ecb": "-1"},
        {"bank.cme_aggregate_pct_of_ecb": "100.5"},
        {"bank.cme_aggregate_pct_of_ecb": "1e2"},
        {"bank.cme_aggregate_pct_of_ecb": "12.1234567"},
        {},
    ],
)
def test_bank_figure_entry_refuses_bad_values(
    policy_client: tuple[TestClient, Engine], figures: dict[str, str]
) -> None:
    client, _engine = policy_client
    response = _enter_bank_figures(client, figures)
    assert response.status_code in {400, 422}, response.text


def test_bank_figure_entry_refuses_a_future_date(
    policy_client: tuple[TestClient, Engine],
) -> None:
    client, _engine = policy_client
    response = _enter_bank_figures(
        client, {"bank.cme_aggregate_pct_of_ecb": "1"}, as_on="2999-01-01"
    )
    assert response.status_code in {400, 422}, response.text


@pytest.mark.parametrize("user", ["u-ai", "u-reviewer", "u-policy"])
def test_only_a_maker_or_checker_can_enter_bank_figures(
    policy_client: tuple[TestClient, Engine], user: str
) -> None:
    client, _engine = policy_client
    response = _enter_bank_figures(client, {"bank.cme_aggregate_pct_of_ecb": "1"}, user=user)
    assert response.status_code == 403, response.text


def test_bank_figures_cannot_be_back_dated_behind_the_last_entry(
    policy_client: tuple[TestClient, Engine],
) -> None:
    import datetime as dt

    from app.models.base import utc_now

    client, _engine = policy_client
    today = utc_now().date()
    first = _enter_bank_figures(
        client, {"bank.cme_aggregate_pct_of_ecb": "10"}, as_on=today.isoformat()
    )
    assert first.status_code == 200, first.text
    older = (today - dt.timedelta(days=3)).isoformat()
    late = _enter_bank_figures(client, {"bank.cme_aggregate_pct_of_ecb": "11"}, as_on=older)
    assert late.status_code == 422, late.text


def test_a_newer_exposure_summary_does_not_hide_the_bank_figures(
    policy_client: tuple[TestClient, Engine],
) -> None:
    import datetime as dt

    from app.models.base import utc_now
    from app.models.policy import ExposureSnapshot

    client, engine = policy_client
    yesterday = (utc_now().date() - dt.timedelta(days=1)).isoformat()
    saved = _enter_bank_figures(client, {"bank.cme_aggregate_pct_of_ecb": "12.5"}, as_on=yesterday)
    assert saved.status_code == 200, saved.text
    with Session(engine) as db:
        db.add(
            ExposureSnapshot(
                id="snap-exposure",
                deal_id="deal-1",
                as_on_date=utc_now().date(),
                rows=[{"key": "issuer.existing_exposure", "value": "SYNTHETIC"}],
            )
        )
        db.commit()
    run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={"policy_pack_id": _public_pack_id(client)},
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    rows = {row["rule_key"]: row for row in run["results"]}
    assert rows["PUB.BANK.CME_AGGREGATE.001"]["verdict"] == "PASS"


def test_a_bank_figure_without_its_audit_event_goes_to_review(
    policy_client: tuple[TestClient, Engine],
) -> None:
    from app.models.base import utc_now
    from app.models.policy import ExposureSnapshot

    client, engine = policy_client
    with Session(engine) as db:
        db.add(
            ExposureSnapshot(
                id="snap-unaudited",
                deal_id="deal-1",
                as_on_date=utc_now().date(),
                rows=[
                    {
                        "key": "bank.cme_aggregate_pct_of_ecb",
                        "value": "12.5",
                        "entered_by": "u-maker",
                        "entered_at": utc_now().isoformat(),
                    }
                ],
            )
        )
        db.commit()
    run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={"policy_pack_id": _public_pack_id(client)},
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    rows = {row["rule_key"]: row for row in run["results"]}
    assert rows["PUB.BANK.CME_AGGREGATE.001"]["verdict"] == "MANUAL_REVIEW"


_SYNTHETIC_BANK_PACK = """pack: AU_IPO_MAINBOARD
version: synthetic-extract
board: MAINBOARD
status: BANK_EXTRACT
author: synthetic-author
approval_route: {committee: SYNTHETIC committee, final_approver: SYNTHETIC approver}
rules:
- rule_key: SYNTHETIC.LIMIT
  clause_ref: SYNTHETIC policy, page 9
  quote: SYNTHETIC words
  limit: {base: bank.net_worth_rs, pct: '15', used: [bank.existing_ipo_exposure_rs]}
  alternatives:
  - {label: SYNTHETIC working, limit: {used: [bank.existing_ipo_exposure_rs]}}
  - {label: SYNTHETIC slide, limit: {used: [bank.cme_outstanding_rs]}}
- rule_key: SYNTHETIC.SINGLE
  clause_ref: SYNTHETIC policy, page 10
  quote: SYNTHETIC words
  limit: {base: bank.capital_reserves_rs, pct: '10', used: []}
"""


def test_bank_extract_pack_runs_with_amount_figures_and_shows_conflicts(
    policy_client: tuple[TestClient, Engine],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    local = tmp_path / "bank-pack"
    local.mkdir()
    (local / "bank.yaml").write_text(_SYNTHETIC_BANK_PACK, encoding="utf-8")
    monkeypatch.setenv("POLICY_PACK_DIR", str(local))
    client, _engine = policy_client
    figures = client.get(
        "/api/v1/deals/deal-1/bank-figures", headers={"X-Acting-User": "u-maker"}
    ).json()["result"]["figures"]
    units = {item["key"]: item["unit"] for item in figures}
    assert units["bank.net_worth_rs"] == "INR"
    response = _enter_bank_figures(
        client,
        {
            "bank.net_worth_rs": "1000",
            "bank.capital_reserves_rs": "2000",
            "bank.existing_ipo_exposure_rs": "100",
            "bank.cme_outstanding_rs": "140",
            "bank.proposed_application_rs": "30.50",
        },
    )
    assert response.status_code == 200, response.text
    run = client.post(
        "/api/v1/deals/deal-1/compliance/run",
        json={},
        headers={"X-Acting-User": "u-maker"},
    ).json()["result"]
    assert run["policy_pack_status"] == "BANK_EXTRACT"
    assert run["status"] == "MANUAL_REVIEW"
    assert "confirms" in run["status_reason"]
    assert run["approval_route"]["committee"] == "SYNTHETIC committee"
    rows = {row["rule_key"]: row for row in run["results"]}
    conflict = rows["SYNTHETIC.LIMIT"]
    assert (conflict["verdict"], conflict["reason_code"]) == (
        "MANUAL_REVIEW",
        "POLICY_CONFLICT",
    )
    assert [(item["label"], item["verdict"]) for item in conflict["alternatives"]] == [
        ("SYNTHETIC working", "PASS"),
        ("SYNTHETIC slide", "FAIL"),
    ]
    single = rows["SYNTHETIC.SINGLE"]
    assert single["verdict"] == "PASS"
    assert single["quote"] == "SYNTHETIC words"
    assert single["limit"]["limit_amount"] == "200"
    assert single["limit"]["headroom_after"] == "169.50"
    stored = client.get(
        f"/api/v1/compliance-runs/{run['run_id']}", headers={"X-Acting-User": "u-maker"}
    ).json()["result"]
    stored_rows = {row["rule_key"]: row for row in stored["results"]}
    assert stored_rows["SYNTHETIC.LIMIT"]["alternatives"][1]["verdict"] == "FAIL"
