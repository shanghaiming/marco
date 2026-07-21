"""Analytics endpoints — cross-indicator correlation."""
from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.connectors.derived import _as_date_key, _load_series
from app.core.stats import pearson, rolling_pearson, to_float
from app.db import get_db
from app.models import Indicator
from app.schemas.analytics import CorrelationResponse

router = APIRouter(prefix="/api/analytics", tags=["analytics"])

_CACHE_PRIVATE_60 = "private, max-age=60"


@router.get("/correlation", response_model=CorrelationResponse)
def correlation(
    response: Response,
    a: str = Query(..., min_length=1, max_length=64),
    b: str = Query(..., min_length=1, max_length=64),
    start: date | None = None,
    end: date | None = None,
    rolling: int = Query(0, ge=0, le=1000),
    limit: int = Query(2000, ge=10, le=10_000),
    _: str = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> CorrelationResponse:
    """Pearson correlation between two indicators over an aligned window.

    Both series are inner-joined on calendar date (daily indicators align
    cleanly; monthly indicators also align on first-of-month). The scatter
    payload (x, y) is returned for visualization.
    """
    if a == b:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="indicators must differ",
        )
    for code in (a, b):
        exists = db.scalar(select(Indicator).where(Indicator.code == code))
        if exists is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Indicator '{code}' not found",
            )

    series_a = _load_series(db, a)
    series_b = _load_series(db, b)
    if not series_a or not series_b:
        return CorrelationResponse(
            indicator_a=a,
            indicator_b=b,
            n=0,
            pearson_r=None,
            window_start=None,
            window_end=None,
            rolling_window=rolling or None,
            rolling=[],
            scatter=[],
        )

    # Inner join on date
    bmap = {_as_date_key(ts): v for ts, v in series_b}
    joined: list[tuple[date, float, float]] = []
    for ts, av in series_a:
        d = _as_date_key(ts)
        if start and d < start:
            continue
        if end and d > end:
            continue
        bv = bmap.get(d)
        if bv is None:
            continue
        af = to_float(av)
        bf = to_float(bv)
        if af is None or bf is None:
            continue
        joined.append((d, af, bf))

    if len(joined) > limit:
        joined = joined[-limit:]

    if not joined:
        return CorrelationResponse(
            indicator_a=a,
            indicator_b=b,
            n=0,
            pearson_r=None,
            window_start=None,
            window_end=None,
            rolling_window=rolling or None,
            rolling=[],
            scatter=[],
        )

    pairs = [(x, y) for _, x, y in joined]
    r = pearson(pairs)

    from datetime import UTC, datetime

    window_start = datetime.combine(joined[0][0], datetime.min.time(), tzinfo=UTC)
    window_end = datetime.combine(joined[-1][0], datetime.min.time(), tzinfo=UTC)

    scatter_pts = [
        {
            "timestamp": datetime.combine(d, datetime.min.time(), tzinfo=UTC),
            "x": x,
            "y": y,
        }
        for d, x, y in joined
    ]

    rolling_pts: list[dict] = []
    if rolling >= 2:
        from datetime import UTC
        from datetime import datetime as _dt

        rolling_input = [
            (datetime.combine(d, _dt.min.time(), tzinfo=UTC), x, y)
            for d, x, y in joined
        ]
        rolling_pts = [
            {"timestamp": ts.isoformat(), "x": None, "y": float(rv)}
            for ts, rv in rolling_pearson(rolling_input, rolling)
        ]

    response.headers["Cache-Control"] = _CACHE_PRIVATE_60
    response.headers["Vary"] = "Authorization"

    return CorrelationResponse(
        indicator_a=a,
        indicator_b=b,
        n=len(joined),
        pearson_r=r,
        window_start=window_start,
        window_end=window_end,
        rolling_window=rolling or None,
        rolling=rolling_pts,
        scatter=scatter_pts,
    )
