"""Alert rules & events API."""
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.alert_scanner import scan_rules
from app.db import get_db
from app.models import AlertEvent, AlertRule, Indicator
from app.schemas.alert import (
    AlertEventOut,
    AlertRuleCreate,
    AlertRuleOut,
    AlertRuleUpdate,
)

router = APIRouter(prefix="/api/alerts", tags=["alerts"])

_CACHE_PRIVATE_30 = "private, max-age=30"


@router.get("/rules", response_model=list[AlertRuleOut])
def list_rules(
    response: Response,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertRuleOut]:
    rows = db.scalars(select(AlertRule).order_by(AlertRule.name)).all()
    response.headers["Cache-Control"] = _CACHE_PRIVATE_30
    response.headers["Vary"] = "Authorization"
    return [AlertRuleOut.model_validate(r, from_attributes=True) for r in rows]


@router.post(
    "/rules", response_model=AlertRuleOut, status_code=status.HTTP_201_CREATED
)
def create_rule(
    body: AlertRuleCreate,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertRuleOut:
    ind = db.scalar(select(Indicator).where(Indicator.code == body.indicator_code))
    if ind is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Indicator '{body.indicator_code}' not found",
        )
    rule = AlertRule(
        name=body.name,
        indicator_code=body.indicator_code,
        operator=body.operator,
        threshold=body.threshold,
        enabled=body.enabled,
        description=body.description,
    )
    db.add(rule)
    db.commit()
    db.refresh(rule)
    return AlertRuleOut.model_validate(rule, from_attributes=True)


@router.put("/rules/{rule_id}", response_model=AlertRuleOut)
def update_rule(
    rule_id: int,
    body: AlertRuleUpdate,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertRuleOut:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found"
        )
    if body.name is not None:
        rule.name = body.name
    if body.operator is not None:
        rule.operator = body.operator
    if body.threshold is not None:
        rule.threshold = body.threshold
    if body.enabled is not None:
        rule.enabled = body.enabled
    if body.description is not None:
        rule.description = body.description
    db.commit()
    db.refresh(rule)
    return AlertRuleOut.model_validate(rule, from_attributes=True)


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_rule(
    rule_id: int,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    rule = db.get(AlertRule, rule_id)
    if rule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Rule not found"
        )
    db.delete(rule)
    db.commit()


@router.get("/events", response_model=list[AlertEventOut])
def list_events(
    response: Response,
    rule_id: int | None = None,
    acknowledged: bool | None = None,
    limit: int = Query(100, ge=1, le=500),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[AlertEventOut]:
    stmt = (
        select(AlertEvent, AlertRule)
        .join(AlertRule, AlertRule.id == AlertEvent.rule_id, isouter=True)
        .order_by(AlertEvent.fired_at.desc())
        .limit(limit)
    )
    if rule_id is not None:
        stmt = stmt.where(AlertEvent.rule_id == rule_id)
    if acknowledged is not None:
        stmt = stmt.where(AlertEvent.acknowledged.is_(acknowledged))
    rows = db.execute(stmt).all()
    response.headers["Cache-Control"] = _CACHE_PRIVATE_30
    response.headers["Vary"] = "Authorization"
    out: list[AlertEventOut] = []
    for ev, rule in rows:
        out.append(
            AlertEventOut(
                id=ev.id,
                rule_id=ev.rule_id,
                fired_at=ev.fired_at,
                observation_ts=ev.observation_ts,
                value=ev.value,
                message=ev.message,
                acknowledged=ev.acknowledged,
                rule_name=rule.name if rule else None,
                indicator_code=rule.indicator_code if rule else None,
            )
        )
    return out


@router.post("/events/{event_id}/ack", response_model=AlertEventOut)
def acknowledge_event(
    event_id: int,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AlertEventOut:
    ev = db.get(AlertEvent, event_id)
    if ev is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail="Event not found"
        )
    ev.acknowledged = True
    db.commit()
    db.refresh(ev)
    rule = db.get(AlertRule, ev.rule_id)
    return AlertEventOut(
        id=ev.id,
        rule_id=ev.rule_id,
        fired_at=ev.fired_at,
        observation_ts=ev.observation_ts,
        value=ev.value,
        message=ev.message,
        acknowledged=ev.acknowledged,
        rule_name=rule.name if rule else None,
        indicator_code=rule.indicator_code if rule else None,
    )


@router.post("/scan", response_model=dict)
def trigger_scan(
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict:
    """Manually trigger a scan. Returns count of events fired."""
    n = scan_rules(db, now=datetime.now(UTC))
    return {"events_fired": n}
