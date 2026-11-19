"""Think-tank insights endpoint — one call, whole dashboard."""
from fastapi import APIRouter, Depends, Response

from app.analysis.engine import build_insights
from app.api.deps import get_current_user
from app.db import get_db
from app.schemas.insights import InsightsPayload
from sqlalchemy.orm import Session

router = APIRouter(prefix="/api/insights", tags=["insights"])


@router.get("", response_model=InsightsPayload)
def get_insights(
    response: Response,
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> InsightsPayload:
    # Recomputed cheaply from local DB; short private cache avoids hammering
    # while keeping per-user auth semantics.
    response.headers["Cache-Control"] = "private, max-age=60"
    return build_insights(db)
