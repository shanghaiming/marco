"""SeriesMetadata and TimeSeries (hypertable) models."""
from datetime import date, datetime
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class SeriesMetadata(Base, TimestampMixin):
    __tablename__ = "series_metadata"
    __table_args__ = (
        UniqueConstraint("indicator_id", "source_series_id", name="uq_series_indicator_source"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    indicator_id: Mapped[int] = mapped_column(
        ForeignKey("indicator.id"), nullable=False, index=True
    )
    source_series_id: Mapped[str] = mapped_column(String(128), nullable=False)
    frequency: Mapped[str] = mapped_column(String(8), nullable=False)
    units: Mapped[str | None] = mapped_column(String(64), nullable=True)
    observation_start: Mapped[date | None] = mapped_column(Date, nullable=True)
    observation_end: Mapped[date | None] = mapped_column(Date, nullable=True)
    last_synced_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), nullable=True
    )

    def __repr__(self) -> str:
        return f"<SeriesMetadata {self.source_series_id}>"


class TimeSeries(Base):
    """TimescaleDB hypertable. Time + value for each series."""

    __tablename__ = "time_series"

    series_id: Mapped[int] = mapped_column(
        BigInteger().with_variant(Integer, "sqlite"),
        ForeignKey("series_metadata.id"),
        primary_key=True,
        nullable=False,
    )
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), primary_key=True, nullable=False, index=True
    )
    value: Mapped[Decimal | None] = mapped_column(Numeric(28, 10), nullable=True)

    def __repr__(self) -> str:
        return f"<TimeSeries series={self.series_id} ts={self.timestamp}>"
