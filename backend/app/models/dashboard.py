"""Dashboard & DashboardPanel — user-saved layouts of indicator panels."""
from sqlalchemy import JSON, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, TimestampMixin


class Dashboard(Base, TimestampMixin):
    __tablename__ = "dashboard"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(128), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)

    def __repr__(self) -> str:
        return f"<Dashboard {self.id} {self.name}>"


class DashboardPanel(Base, TimestampMixin):
    __tablename__ = "dashboard_panel"

    id: Mapped[int] = mapped_column(primary_key=True)
    dashboard_id: Mapped[int] = mapped_column(
        ForeignKey("dashboard.id", ondelete="CASCADE"), nullable=False, index=True
    )
    indicator_code: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    title: Mapped[str | None] = mapped_column(String(256), nullable=True)
    chart_type: Mapped[str] = mapped_column(String(16), nullable=False, default="line")
    position: Mapped[int] = mapped_column(nullable=False, default=0)
    config: Mapped[dict | None] = mapped_column(JSON, nullable=True)

    def __repr__(self) -> str:
        return f"<DashboardPanel {self.id} d={self.dashboard_id} code={self.indicator_code}>"
