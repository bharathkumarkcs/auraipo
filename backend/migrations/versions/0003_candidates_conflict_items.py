"""candidates: conflict item detail (page and both values behind a conflict)

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-13 10:00:00
"""

from __future__ import annotations

from collections.abc import Sequence

import app.models.base
import sqlalchemy as sa
from alembic import op

revision: str = "0003"
down_revision: str | Sequence[str] | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "conflict_item_details",
        sa.Column("conflict_id", sa.String(length=36), nullable=False),
        sa.Column("deal_id", sa.String(length=36), nullable=False),
        sa.Column("kind", sa.String(length=32), nullable=False),
        sa.Column("field_key", sa.String(length=128), nullable=False),
        sa.Column("period_key", sa.String(length=32), nullable=False),
        sa.Column("scope", sa.String(length=32), nullable=True),
        sa.Column("page_a", sa.Integer(), nullable=True),
        sa.Column("page_b", sa.Integer(), nullable=True),
        sa.Column("value_a", app.models.base.ExactNumeric(38, 10), nullable=True),
        sa.Column("value_b", app.models.base.ExactNumeric(38, 10), nullable=True),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("created_at", app.models.base.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["conflict_id"], ["conflicts.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["deal_id"], ["deals.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("conflict_id"),
    )
    op.create_index(
        op.f("ix_conflict_item_details_deal_id"), "conflict_item_details", ["deal_id"], unique=False
    )


def downgrade() -> None:
    op.drop_index(op.f("ix_conflict_item_details_deal_id"), table_name="conflict_item_details")
    op.drop_table("conflict_item_details")
