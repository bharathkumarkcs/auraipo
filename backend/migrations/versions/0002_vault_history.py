"""vault_history: append-only document history and type corrections (P2.1 on SQLAlchemy)

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13 13:00:00.000000
"""

from __future__ import annotations

from collections.abc import Sequence

import app.models.base
import sqlalchemy as sa
from alembic import op

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "vault_document_history",
        sa.Column("seq", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("event", sa.String(length=64), nullable=False),
        sa.Column("actor", sa.String(length=64), nullable=False),
        sa.Column("detail", sa.Text(), nullable=False),
        sa.Column("created_at", app.models.base.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("seq"),
    )
    op.create_index("ix_vault_history_doc_seq", "vault_document_history", ["document_id", "seq"])
    op.create_table(
        "vault_type_corrections",
        sa.Column("seq", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("document_id", sa.String(length=36), nullable=False),
        sa.Column("doc_type", sa.String(length=64), nullable=False),
        sa.Column("authority_tier", sa.Integer(), nullable=False),
        sa.Column("created_at", app.models.base.UTCDateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("seq"),
    )
    op.create_index(
        "ix_vault_corrections_doc_seq", "vault_type_corrections", ["document_id", "seq"]
    )


def downgrade() -> None:
    op.drop_index("ix_vault_corrections_doc_seq", table_name="vault_type_corrections")
    op.drop_table("vault_type_corrections")
    op.drop_index("ix_vault_history_doc_seq", table_name="vault_document_history")
    op.drop_table("vault_document_history")
