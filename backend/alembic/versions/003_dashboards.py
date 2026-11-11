"""add dashboard and dashboard_panel tables

Revision ID: 003
Revises: 002
Create Date: 2026-07-20

Custom user-saved layouts of indicator panels. Single-admin app, so
no user_id FK — all dashboards belong to the operator.
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op

revision: str = "003"
down_revision: Union[str, None] = "002"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "dashboard",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=128), nullable=False, unique=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_table(
        "dashboard_panel",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "dashboard_id",
            sa.Integer(),
            sa.ForeignKey("dashboard.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("indicator_code", sa.String(length=64), nullable=False),
        sa.Column("title", sa.String(length=256), nullable=True),
        sa.Column(
            "chart_type", sa.String(length=16), nullable=False, server_default="line"
        ),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("config", sa.JSON(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_dashboard_panel_dashboard_id", "dashboard_panel", ["dashboard_id"]
    )
    op.create_index(
        "ix_dashboard_panel_indicator_code", "dashboard_panel", ["indicator_code"]
    )


def downgrade() -> None:
    op.drop_index("ix_dashboard_panel_indicator_code", table_name="dashboard_panel")
    op.drop_index("ix_dashboard_panel_dashboard_id", table_name="dashboard_panel")
    op.drop_table("dashboard_panel")
    op.drop_table("dashboard")
