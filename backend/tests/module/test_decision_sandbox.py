"""R7: the policy sandbox is illustrative and isolated from stored pack versions (SYNTHETIC)."""

from decimal import Decimal

from app.api.routes_policy import (
    ComplianceRunBody,
    SandboxBody,
    run_deal_compliance,
    run_policy_sandbox,
)
from app.models.policy import ComplianceResult, ComplianceRun, PolicyPack, PolicyRule
from app.models.review import AuditEvent
from sqlalchemy import func, select
from sqlalchemy.orm import Session
from tests.module.test_decision_walkthrough import DEAL, _actor
from tests.module.test_decision_walkthrough import (
    decision_db as decision_db,
)  # noqa: F401


def _stored(db: Session) -> dict[str, object]:
    counts = {
        model.__tablename__: db.scalar(select(func.count()).select_from(model))
        for model in (
            ComplianceRun,
            ComplianceResult,
            PolicyPack,
            PolicyRule,
            AuditEvent,
        )
    }
    verdicts = sorted(
        (result.run_id, result.rule_id, result.verdict, str(result.threshold_decimal))
        for result in db.scalars(select(ComplianceResult))
    )
    packs = sorted(
        (pack.id, pack.version, pack.status, pack.sha256) for pack in db.scalars(select(PolicyPack))
    )
    return {"counts": counts, "verdicts": verdicts, "packs": packs}


def test_sandbox_writes_nothing_and_leaves_stored_versions_unchanged(
    decision_db: Session,
) -> None:
    db = decision_db
    maker = _actor(db, "maker")
    stored_run = run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)["result"]
    # A newer draft version of the same pack, with a stricter SYNTHETIC threshold.
    db.add(
        PolicyPack(
            id="synthetic-pack-v2",
            name="SYNTHETIC",
            version=2,
            status="DRAFT",
            board="MAINBOARD",
            sha256="b" * 64,
        )
    )
    db.flush()
    db.add(
        PolicyRule(
            pack_id="synthetic-pack-v2",
            rule_key="SYNTHETIC.pass",
            input_ref="pat",
            operator="GTE",
            threshold=Decimal(30),
        )
    )
    db.commit()
    before = _stored(db)

    result = run_policy_sandbox(
        DEAL,
        SandboxBody(proposed_amount="40", limits={"synthetic.limit": "100", "other": None}),
        db,
        maker,
    )["result"]

    assert result["illustrative_only"] is True
    assert result["remaining_headroom"]["synthetic.limit"] == "60"
    assert "recommendation" not in str(result).lower()
    db.expire_all()
    assert _stored(db) == before  # no run, result, pack, rule or audit row was written
    verdicts = {
        row["rule_key"]: row["verdict"]
        for row in run_deal_compliance(DEAL, ComplianceRunBody(), db, maker)["result"]["results"]
    }
    # The deal stays pinned to its approved pack; the draft v2 does not leak into verdicts.
    assert verdicts == {item["rule_key"]: item["verdict"] for item in stored_run["results"]}
    draft_pack = db.get(PolicyPack, "synthetic-pack-v2")
    assert draft_pack is not None
    assert draft_pack.status == "DRAFT"
