"""add health monitoring columns to data_source

Revision ID: 002
Revises: 001
Create Date: 2026-07-20

Adds per-source health fields populated by the ingestion tasks so the
frontend can show Healthy/Degraded/Failing badges and operators can
see the latest error message without grepping ingestion_log.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "002"
down_revision: Union[str, None] = "001"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "data_source",
        sa.Column("last_success_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "data_source",
        sa.Column("last_failure_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.add_column(
        "data_source",
        sa.Column(
            "failure_count",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )
    op.add_column(
        "data_source",
        sa.Column("last_error_message", sa.Text(), nullable=True),
    )
    op.add_column(
        "data_source",
        sa.Column(
            "last_records_fetched",
            sa.Integer(),
            nullable=False,
            server_default="0",
        ),
    )


def downgrade() -> None:
    op.drop_column("data_source", "last_records_fetched")
    op.drop_column("data_source", "last_error_message")
    op.drop_column("data_source", "failure_count")
    op.drop_column("data_source", "last_failure_at")
    op.drop_column("data_source", "last_success_at")
