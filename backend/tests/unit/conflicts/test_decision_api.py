"""P5.3 decision route against P1 models on isolated SQLite."""

from decimal import Decimal
from pathlib import Path

import pytest
from app.api.routes_conflicts import ConflictDecisionBody, decide_conflict
from app.errors import AppError
from app.models import Base
from app.models.conflicts import Conflict, ConflictDecision, ConflictMember
from app.models.deals import Deal
from app.models.fields import FieldCandidate
from app.models.review import User
from pydantic import ValidationError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session


def test_reason_and_members_remain_after_decision(tmp_path: Path) -> None:
    engine = create_engine(f"sqlite:///{tmp_path / 'conflict.sqlite'}")
    Base.metadata.create_all(engine)
    with Session(engine) as db:
        db.add_all(
            [
                User(id="maker", display_name="Maker", role_set=["MAKER"], active=True),
                User(id="ai", display_name="AI", role_set=["AI"], active=True),
                Deal(
                    id="deal",
                    name="SYNTHETIC",
                    issuer="SYNTHETIC",
                    board="MAINBOARD",
                    created_by="maker",
                ),
                FieldCandidate(
                    id="a",
                    deal_id="deal",
                    field_key="pat",
                    reader="A",
                    value_decimal=Decimal("50.88"),
                ),
                FieldCandidate(
                    id="b",
                    deal_id="deal",
                    field_key="pat",
                    reader="B",
                    value_decimal=Decimal("52.9"),
                ),
                Conflict(id="conflict", deal_id="deal", field_key="pat", kind="VALUE"),
                ConflictMember(conflict_id="conflict", candidate_id="a", ladder_rank=1),
                ConflictMember(conflict_id="conflict", candidate_id="b", ladder_rank=2),
            ]
        )
        db.commit()
        with pytest.raises(ValidationError):
            ConflictDecisionBody(chosen_candidate_id="a", reason="too short")
        body = ConflictDecisionBody(chosen_candidate_id="a", reason="Verified against source page")
        ai = db.get(User, "ai")
        maker = db.get(User, "maker")
        assert ai is not None and maker is not None
        with pytest.raises(AppError, match="AI"):
            decide_conflict("conflict", body, db, ai)
        result = decide_conflict("conflict", body, db, maker)
        assert result["result"]["chosen_candidate_id"] == "a"
        assert len(db.scalars(select(ConflictMember)).all()) == 2
        decision = db.scalar(select(ConflictDecision))
        assert decision is not None and decision.reason == body.reason
        with pytest.raises(AppError):
            decide_conflict("conflict", body, db, maker)
