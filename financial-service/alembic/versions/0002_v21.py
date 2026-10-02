"""v2.1: доход из документов (document_id), чеки НПД (npd_receipt), уведомления о лимите НПД

Revision ID: 0002_v21
Revises: 0001_initial
Create Date: 2026-10-03

"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0002_v21"
down_revision: str | Sequence[str] | None = "0001_initial"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("transactions", sa.Column("document_id", sa.Uuid(), nullable=True))
    op.add_column("transactions", sa.Column("npd_receipt", sa.String(length=64), nullable=True))
    op.create_index("ix_transactions_document_id", "transactions", ["document_id"], unique=False)

    op.create_table(
        "npd_limit_alerts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("year", sa.Integer(), nullable=False),
        sa.Column("threshold", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "company_id", "year", "threshold", name="uq_npd_limit_alerts_company_year_threshold"
        ),
    )


def downgrade() -> None:
    op.drop_table("npd_limit_alerts")
    op.drop_index("ix_transactions_document_id", table_name="transactions")
    op.drop_column("transactions", "npd_receipt")
    op.drop_column("transactions", "document_id")
