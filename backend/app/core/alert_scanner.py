"""Alert rule scanner — check rules against latest observations, fire events.

Pure functions, no Celery dependency, so it can be unit-tested in isolation
and called from anywhere (task, manual trigger, etc.).
"""
from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.connectors.derived import _load_series
from app.models import AlertEvent, AlertRule

logger = logging.getLogger(__name__)


def _to_float(v: Decimal | float | int | str | None) -> float | None:
    if v is None:
        return None
    try:
        return float(v)
    except (TypeError, ValueError):
        return None


def evaluate(
    op: str,
    current: float,
    threshold: float,
    previous: float | None,
) -> bool:
    """Return True if the rule fires for the given values."""
    if op == "gt":
        return current > threshold
    if op == "lt":
        return current < threshold
    if op == "gte":
        return current >= threshold
    if op == "lte":
        return current <= threshold
    if op == "crosses_above":
        if previous is None:
            return False
        return previous <= threshold < current
    if op == "crosses_below":
        if previous is None:
            return False
        return previous >= threshold > current
    return False


def scan_rules(session: Session, now: datetime | None = None) -> int:
    """Check every enabled rule; fire events as needed. Returns # events fired."""
    fired_at = now or datetime.now(UTC)
    rules = session.scalars(
        select(AlertRule).where(AlertRule.enabled.is_(True))
    ).all()
    n = 0
    for rule in rules:
        try:
            obs = _load_series(session, rule.indicator_code)
        except Exception:
            logger.exception("Failed to load series for rule %s", rule.id)
            continue
        if len(obs) < 1:
            continue
        latest_ts, latest_v = obs[-1]
        current = _to_float(latest_v)
        if current is None:
            continue
        previous = _to_float(obs[-2][1]) if len(obs) >= 2 else None

        if evaluate(rule.operator, current, rule.threshold, previous):
            # Deduplicate: don't refire on the same observation timestamp
            # if rule already fired for it.
            existing = session.scalar(
                select(AlertEvent).where(
                    AlertEvent.rule_id == rule.id,
                    AlertEvent.observation_ts == latest_ts,
                )
            )
            if existing is not None:
                continue
            msg = _format_message(
                rule.indicator_code,
                rule.operator,
                rule.threshold,
                current,
            )
            session.add(
                AlertEvent(
                    rule_id=rule.id,
                    fired_at=fired_at,
                    observation_ts=latest_ts,
                    value=current,
                    message=msg,
                    acknowledged=False,
                )
            )
            rule.last_fired_at = fired_at
            n += 1
    session.commit()
    return n


def _format_message(code: str, op: str, threshold: float, current: float) -> str:
    from app.schemas.alert import OP_SYMBOL

    symbol = OP_SYMBOL.get(op, op)
    return f"{code} {symbol} {threshold:g} (now {current:g})"
