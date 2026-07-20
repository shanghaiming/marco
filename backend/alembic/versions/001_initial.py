"""initial schema with timescaledb hypertable

Revision ID: 001
Revises:
Create Date: 2026-07-20
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "001"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # data_source
    op.create_table(
        "data_source",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(32), nullable=False, unique=True),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("connector", sa.String(256), nullable=False),
        sa.Column("base_url", sa.String(512), nullable=True),
        sa.Column("api_key_env", sa.String(64), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_data_source_code", "data_source", ["code"])

    # indicator
    op.create_table(
        "indicator",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("name", sa.String(256), nullable=False),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("data_source.id"), nullable=False),
        sa.Column("frequency", sa.String(8), nullable=False),
        sa.Column("unit", sa.String(64), nullable=True),
        sa.Column("category", sa.String(64), nullable=True),
        sa.Column("country", sa.String(8), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("tags", sa.JSON(), nullable=True),
        sa.Column("first_observed", sa.Date(), nullable=True),
        sa.Column("last_observed", sa.Date(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_indicator_code", "indicator", ["code"])
    op.create_index("ix_indicator_source_id", "indicator", ["source_id"])
    op.create_index("ix_indicator_category", "indicator", ["category"])
    op.create_index("ix_indicator_country", "indicator", ["country"])

    # series_metadata
    op.create_table(
        "series_metadata",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("indicator_id", sa.Integer(), sa.ForeignKey("indicator.id"), nullable=False),
        sa.Column("source_series_id", sa.String(128), nullable=False),
        sa.Column("frequency", sa.String(8), nullable=False),
        sa.Column("units", sa.String(64), nullable=True),
        sa.Column("observation_start", sa.Date(), nullable=True),
        sa.Column("observation_end", sa.Date(), nullable=True),
        sa.Column("last_synced_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.UniqueConstraint("indicator_id", "source_series_id", name="uq_series_indicator_source"),
    )
    op.create_index("ix_series_metadata_indicator_id", "series_metadata", ["indicator_id"])

    # time_series (hypertable on postgres; regular table on sqlite)
    op.create_table(
        "time_series",
        sa.Column("series_id", sa.BigInteger().with_variant(sa.Integer(), "sqlite"), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Numeric(28, 10), nullable=True),
        sa.ForeignKeyConstraint(["series_id"], ["series_metadata.id"]),
        sa.PrimaryKeyConstraint("series_id", "timestamp"),
    )
    op.create_index("ix_time_series_timestamp", "time_series", ["timestamp"])

    # Make time_series a hypertable (no-op on sqlite, real on pg+timescaledb)
    bind = op.get_bind()
    if bind.dialect.name == "postgresql":
        bind.execute(
            sa.text(
                "SELECT create_hypertable('time_series', 'timestamp', "
                "chunk_time_interval => INTERVAL '7 days', if_not_exists => TRUE)"
            )
        )

    # ingestion_log
    op.create_table(
        "ingestion_log",
        sa.Column(
            "id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            primary_key=True,
            autoincrement=True,
        ),
        sa.Column("source_id", sa.Integer(), sa.ForeignKey("data_source.id"), nullable=False),
        sa.Column(
            "series_id",
            sa.BigInteger().with_variant(sa.Integer(), "sqlite"),
            sa.ForeignKey("series_metadata.id"),
            nullable=True,
        ),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("records_fetched", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_message", sa.Text(), nullable=True),
    )
    op.create_index("ix_ingestion_log_source_id", "ingestion_log", ["source_id"])
    op.create_index("ix_ingestion_log_series_id", "ingestion_log", ["series_id"])
    op.create_index("ix_ingestion_log_started_at", "ingestion_log", ["started_at"])


def downgrade() -> None:
    op.drop_table("ingestion_log")
    op.drop_table("time_series")
    op.drop_table("series_metadata")
    op.drop_table("indicator")
    op.drop_table("data_source")
