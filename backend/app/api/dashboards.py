"""Dashboard CRUD endpoints."""
from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.db import get_db
from app.models import Dashboard, DashboardPanel, Indicator
from app.schemas.dashboard import (
    DashboardCreate,
    DashboardOut,
    DashboardSummary,
    DashboardUpdate,
    PanelCreate,
    PanelOut,
    PanelUpdate,
)

router = APIRouter(prefix="/api/dashboards", tags=["dashboards"])

_CACHE_PRIVATE_30 = "private, max-age=30"


@router.get("", response_model=list[DashboardSummary])
def list_dashboards(
    response: Response,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[DashboardSummary]:
    stmt = (
        select(
            Dashboard,
            func.count(DashboardPanel.id).label("panel_count"),
        )
        .outerjoin(DashboardPanel, DashboardPanel.dashboard_id == Dashboard.id)
        .group_by(Dashboard.id)
        .order_by(Dashboard.name)
    )
    rows = db.execute(stmt).all()
    response.headers["Cache-Control"] = _CACHE_PRIVATE_30
    response.headers["Vary"] = "Authorization"
    return [
        DashboardSummary(
            id=d.id,
            name=d.name,
            description=d.description,
            panel_count=pc,
            created_at=d.created_at,
            updated_at=d.updated_at,
        )
        for d, pc in rows
    ]


@router.get("/{dashboard_id}", response_model=DashboardOut)
def get_dashboard(
    dashboard_id: int,
    response: Response,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOut:
    d = db.get(Dashboard, dashboard_id)
    if d is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    panels = db.scalars(
        select(DashboardPanel)
        .where(DashboardPanel.dashboard_id == dashboard_id)
        .order_by(DashboardPanel.position, DashboardPanel.id)
    ).all()
    response.headers["Cache-Control"] = _CACHE_PRIVATE_30
    response.headers["Vary"] = "Authorization"
    return DashboardOut(
        id=d.id,
        name=d.name,
        description=d.description,
        panels=[PanelOut.model_validate(p, from_attributes=True) for p in panels],
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


@router.post("", response_model=DashboardOut, status_code=status.HTTP_201_CREATED)
def create_dashboard(
    body: DashboardCreate,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOut:
    existing = db.scalar(select(Dashboard).where(Dashboard.name == body.name))
    if existing is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Dashboard with that name already exists",
        )
    d = Dashboard(name=body.name, description=body.description)
    db.add(d)
    db.commit()
    db.refresh(d)
    return DashboardOut(
        id=d.id, name=d.name, description=d.description, panels=[], created_at=d.created_at, updated_at=d.updated_at
    )


@router.put("/{dashboard_id}", response_model=DashboardOut)
def update_dashboard(
    dashboard_id: int,
    body: DashboardUpdate,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DashboardOut:
    d = db.get(Dashboard, dashboard_id)
    if d is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    if body.name is not None and body.name != d.name:
        clash = db.scalar(select(Dashboard).where(Dashboard.name == body.name))
        if clash is not None:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Dashboard with that name already exists",
            )
        d.name = body.name
    if body.description is not None:
        d.description = body.description
    db.commit()
    db.refresh(d)
    panels = db.scalars(
        select(DashboardPanel)
        .where(DashboardPanel.dashboard_id == dashboard_id)
        .order_by(DashboardPanel.position, DashboardPanel.id)
    ).all()
    return DashboardOut(
        id=d.id,
        name=d.name,
        description=d.description,
        panels=[PanelOut.model_validate(p, from_attributes=True) for p in panels],
        created_at=d.created_at,
        updated_at=d.updated_at,
    )


@router.delete("/{dashboard_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_dashboard(
    dashboard_id: int,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    d = db.get(Dashboard, dashboard_id)
    if d is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    # panels cascade via FK ondelete=CASCADE; explicit delete to keep sqlite honest
    db.execute(delete(DashboardPanel).where(DashboardPanel.dashboard_id == dashboard_id))
    db.delete(d)
    db.commit()


@router.post(
    "/{dashboard_id}/panels",
    response_model=PanelOut,
    status_code=status.HTTP_201_CREATED,
)
def add_panel(
    dashboard_id: int,
    body: PanelCreate,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PanelOut:
    d = db.get(Dashboard, dashboard_id)
    if d is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dashboard not found")
    ind = db.scalar(select(Indicator).where(Indicator.code == body.indicator_code))
    if ind is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Indicator '{body.indicator_code}' not found",
        )
    if body.position is None:
        max_pos = db.scalar(
            select(func.max(DashboardPanel.position)).where(
                DashboardPanel.dashboard_id == dashboard_id
            )
        )
        position = (max_pos if max_pos is not None else -1) + 1
    else:
        position = body.position
    panel = DashboardPanel(
        dashboard_id=dashboard_id,
        indicator_code=body.indicator_code,
        title=body.title,
        chart_type=body.chart_type,
        position=position,
        config=body.config,
    )
    db.add(panel)
    db.commit()
    db.refresh(panel)
    return PanelOut.model_validate(panel, from_attributes=True)


@router.put("/{dashboard_id}/panels/{panel_id}", response_model=PanelOut)
def update_panel(
    dashboard_id: int,
    panel_id: int,
    body: PanelUpdate,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PanelOut:
    panel = db.scalar(
        select(DashboardPanel).where(
            DashboardPanel.id == panel_id,
            DashboardPanel.dashboard_id == dashboard_id,
        )
    )
    if panel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Panel not found")
    if body.title is not None:
        panel.title = body.title
    if body.chart_type is not None:
        panel.chart_type = body.chart_type
    if body.position is not None:
        panel.position = body.position
    if body.config is not None:
        panel.config = body.config
    db.commit()
    db.refresh(panel)
    return PanelOut.model_validate(panel, from_attributes=True)


@router.delete(
    "/{dashboard_id}/panels/{panel_id}", status_code=status.HTTP_204_NO_CONTENT
)
def delete_panel(
    dashboard_id: int,
    panel_id: int,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> None:
    panel = db.scalar(
        select(DashboardPanel).where(
            DashboardPanel.id == panel_id,
            DashboardPanel.dashboard_id == dashboard_id,
        )
    )
    if panel is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Panel not found")
    db.delete(panel)
    db.commit()
