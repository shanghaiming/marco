"""Think-tank insights endpoint — one call, whole dashboard."""
from fastapi import APIRouter, Depends, Response

from app.analysis.engine import get_insights_cached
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
    # 全量计算 15~30s，走 10 分钟进程内 TTL 缓存（engine 启动时预热）；
    # 短私有 HTTP 缓存避免浏览器层反复打。
    response.headers["Cache-Control"] = "private, max-age=60"
    return get_insights_cached(db)
