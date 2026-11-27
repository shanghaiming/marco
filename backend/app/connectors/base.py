"""Abstract base connector. All source connectors inherit from this."""
import sys
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import date, datetime
from decimal import Decimal
from typing import Any


@dataclass(frozen=True)
class Observation:
    """One observation in a time series."""

    source_series_id: str
    timestamp: datetime
    value: Decimal | None
    raw: dict[str, Any] | None = field(default=None, repr=False)


@dataclass(frozen=True)
class IndicatorDef:
    """Definition of an indicator that a connector can provide."""

    source_series_id: str
    code: str
    name: str
    frequency: str  # D,W,M,Q,A
    unit: str | None = None
    category: str | None = None
    country: str | None = None
    description: str | None = None
    tags: dict[str, Any] | None = None


class BaseConnector(ABC):
    """Abstract connector. Subclasses implement fetch_series and list_indicators."""

    source_code: str = ""

    @abstractmethod
    def fetch_series(
        self,
        series_id: str,
        start: date | None = None,
        end: date | None = None,
    ) -> list[Observation]:
        """Fetch observations for series_id between start and end (inclusive)."""

    @abstractmethod
    def list_indicators(self) -> list[IndicatorDef]:
        """Return indicator definitions provided by this connector."""

    @property
    def enabled(self) -> bool:
        """Override to disable based on env (e.g., missing API key)."""
        return True

    def reset_cache(self) -> None:
        """Clear every module-level lru_cache'd fetcher of the connector's module.

        The celery worker is long-lived (solo pool); without this, cached shared
        tables (bond_zh_us_rate, freight_index, ...) keep serving the first
        sync day's rows forever and those series silently go stale.
        """
        for obj in vars(sys.modules[type(self).__module__]).values():
            if hasattr(obj, "cache_parameters") and hasattr(obj, "cache_clear"):
                obj.cache_clear()
