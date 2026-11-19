"""Integration tests for API endpoints."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import reset_settings_cache
from app.db import get_db, reset_engine_cache
from app.main import app, seed_data_sources
from app.models import Base, Indicator, SeriesMetadata, TimeSeries


@pytest.fixture
def client():
    """In-memory DB + TestClient with auth disabled by injecting a fake user."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    reset_engine_cache()
    reset_settings_cache()

    # Bind app.db singletons to test engine so lifespan + API share the same DB.
    import app.db as db_module

    db_module._engine = engine
    db_module._session_factory = factory

    def _override_get_db():
        s = factory()
        try:
            yield s
        finally:
            s.close()

    app.dependency_overrides[get_db] = _override_get_db

    with factory() as s:
        seed_data_sources(s)

    with TestClient(app) as c:
        yield c

    app.dependency_overrides.clear()
    Base.metadata.drop_all(engine)


def _open_session():
    """Return a context-manager session tied to the same factory used by the app."""
    from app.db import get_session_factory

    return get_session_factory()()


def _auth_header(client: TestClient) -> dict:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def test_health(client):
    resp = client.get("/health")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_login_success(client):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    assert resp.status_code == 200
    body = resp.json()
    assert body["token_type"] == "bearer"
    assert body["username"] == "admin"
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["expires_in"] > 0


def test_refresh_returns_new_tokens(client):
    login = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    refresh_token = login.json()["refresh_token"]
    resp = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["access_token"]
    assert body["refresh_token"]
    assert body["username"] == "admin"


def test_refresh_decodes_to_valid_access_token(client):
    """The access token returned by /refresh must authenticate the user."""
    login = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    refresh_token = login.json()["refresh_token"]
    refresh_resp = client.post("/api/auth/refresh", json={"refresh_token": refresh_token})
    access = refresh_resp.json()["access_token"]
    who = client.get(
        "/api/auth/whoami", headers={"Authorization": f"Bearer {access}"}
    )
    assert who.status_code == 200
    assert who.json()["username"] == "admin"


def test_refresh_rejects_access_token(client):
    login = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    access_token = login.json()["access_token"]
    resp = client.post("/api/auth/refresh", json={"refresh_token": access_token})
    assert resp.status_code == 401


def test_refresh_rejects_garbage(client):
    resp = client.post("/api/auth/refresh", json={"refresh_token": "not-a-jwt"})
    assert resp.status_code == 401


def test_login_wrong_password(client):
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "WRONG"})
    assert resp.status_code == 401


def test_whoami_requires_auth(client):
    resp = client.get("/api/auth/whoami")
    assert resp.status_code == 401


def test_whoami_with_token(client):
    h = _auth_header(client)
    resp = client.get("/api/auth/whoami", headers=h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["username"] == "admin"
    assert body["is_admin"] is True


def test_list_sources(client):
    h = _auth_header(client)
    resp = client.get("/api/sources", headers=h)
    assert resp.status_code == 200
    codes = {s["code"] for s in resp.json()}
    assert {"fred", "akshare", "yahoo"}.issubset(codes)


def test_indicators_empty_list_requires_auth(client):
    resp = client.get("/api/indicators")
    assert resp.status_code == 401


def test_indicators_crud(client):
    h = _auth_header(client)

    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="TEST_CPI",
            name="Test CPI",
            source_id=src.id,
            frequency="M",
            category="inflation",
            country="US",
        )
        s.add(ind)
        s.commit()

    # List
    resp = client.get("/api/indicators", headers=h)
    assert resp.status_code == 200
    codes = {i["code"] for i in resp.json()}
    assert "TEST_CPI" in codes

    # Detail
    resp = client.get("/api/indicators/TEST_CPI", headers=h)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Test CPI"

    # Series (no data yet)
    resp = client.get("/api/indicators/TEST_CPI/series", headers=h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["observations"] == []

    # 404
    resp = client.get("/api/indicators/NOT_REAL", headers=h)
    assert resp.status_code == 404


def test_indicators_series_returns_data(client):
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="GDP_USA",
            name="US GDP",
            source_id=src.id,
            frequency="Q",
            category="gdp",
            country="US",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(
            indicator_id=ind.id, source_series_id="GDP", frequency="Q", units="bn"
        )
        s.add(sm)
        s.commit()
        s.add(
            TimeSeries(
                series_id=sm.id,
                timestamp=datetime(2024, 1, 1, tzinfo=UTC),
                value=Decimal("100.5"),
            )
        )
        s.add(
            TimeSeries(
                series_id=sm.id,
                timestamp=datetime(2024, 4, 1, tzinfo=UTC),
                value=Decimal("101.2"),
            )
        )
        s.commit()

    resp = client.get("/api/indicators/GDP_USA/series", headers=h)
    assert resp.status_code == 200
    obs = resp.json()["observations"]
    assert len(obs) == 2
    # Decimal is stored as Numeric(28, 10) → normalize for comparison
    assert float(obs[0]["value"]) == 100.5
    assert float(obs[1]["value"]) == 101.2


def test_indicators_series_limit_returns_most_recent(client):
    """limit caps the window from the NEWEST side: charts ask for the tail,
    not the first N points ever recorded."""
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="LIMIT_TEST",
            name="Limit Semantics",
            source_id=src.id,
            frequency="M",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(
            indicator_id=ind.id, source_series_id="LIMIT", frequency="M", units="x"
        )
        s.add(sm)
        s.commit()
        for i, ts in enumerate(
            datetime(2024, m, 1, tzinfo=UTC) for m in range(1, 6)  # Jan..May 2024
        ):
            s.add(TimeSeries(series_id=sm.id, timestamp=ts, value=Decimal(str(i))))
        s.commit()

    resp = client.get("/api/indicators/LIMIT_TEST/series?limit=2", headers=h)
    assert resp.status_code == 200
    obs = resp.json()["observations"]
    assert len(obs) == 2
    # newest two (Apr, May), still ascending for charting
    assert obs[0]["timestamp"].startswith("2024-04")
    assert obs[1]["timestamp"].startswith("2024-05")


def test_trigger_sync_requires_admin(client):
    # Non-admin: wrong login — we just call without auth, expect 401
    resp = client.post("/api/sources/fred/sync")
    assert resp.status_code == 401


def test_backfill_requires_admin(client):
    resp = client.post(
        "/api/sources/fred/backfill",
        json={"start": "2020-01-01"},
    )
    assert resp.status_code == 401


def test_backfill_validates_dates(client):
    h = _auth_header(client)
    # Missing start
    resp = client.post("/api/sources/fred/backfill", json={}, headers=h)
    assert resp.status_code == 422


def test_backfill_rejects_start_after_end(client):
    """Range validator: start > end must be a 422."""
    h = _auth_header(client)
    resp = client.post(
        "/api/sources/fred/backfill",
        json={"start": "2020-12-31", "end": "2020-01-01"},
        headers=h,
    )
    assert resp.status_code == 422


def test_backfill_rejects_excessive_range(client):
    """Range > 10 years must be rejected to prevent resource exhaustion."""
    h = _auth_header(client)
    resp = client.post(
        "/api/sources/fred/backfill",
        json={"start": "1900-01-01", "end": "2030-12-31"},
        headers=h,
    )
    assert resp.status_code == 422


def test_backfill_unknown_source(client):
    h = _auth_header(client)
    resp = client.post(
        "/api/sources/does_not_exist/backfill",
        json={"start": "2020-01-01", "end": "2020-12-31"},
        headers=h,
    )
    assert resp.status_code == 404


def test_backfill_happy_path(client, monkeypatch):
    """Admin posts /backfill; the endpoint dispatches to Celery with the
    custom window and returns 202 with a task_id."""
    h = _auth_header(client)

    captured: dict = {}

    class _FakeAsyncResult:
        id = "test-task-id-123"

    def _fake_delay(source_code, start=None, end=None):
        captured["source_code"] = source_code
        captured["start"] = start
        captured["end"] = end
        return _FakeAsyncResult()

    from app.api import sources as sources_api

    monkeypatch.setattr(sources_api, "sync_source_task", type("X", (), {"delay": _fake_delay}))

    resp = client.post(
        "/api/sources/fred/backfill",
        json={"start": "2015-01-01", "end": "2020-12-31"},
        headers=h,
    )
    assert resp.status_code == 202, resp.text
    body = resp.json()
    assert body["status"] == "queued"
    assert body["task_id"] == "test-task-id-123"
    assert captured["source_code"] == "fred"
    # Dates round-trip as ISO strings through the Celery task signature
    assert captured["start"] == "2015-01-01"
    assert captured["end"] == "2020-12-31"


def test_sync_endpoint_calls_sync_source_with_default_window(client, monkeypatch):
    """Plain /sync (no backfill body) exercises the default-window path."""
    h = _auth_header(client)
    from app.api import sources as sources_api

    monkeypatch.setattr(
        sources_api,
        "sync_source",
        lambda *a, **kw: {"source": "fred", "status": "success", "records": 10, "failures": 0},
    )
    resp = client.post("/api/sources/fred/sync", headers=h)
    assert resp.status_code == 200
    assert resp.json()["records"] == 10


def test_list_indicators_has_total_count_header(client):
    h = _auth_header(client)
    resp = client.get("/api/indicators", headers=h)
    assert resp.status_code == 200
    assert "X-Total-Count" in resp.headers
    assert int(resp.headers["X-Total-Count"]) >= 0
    assert resp.headers["Cache-Control"].startswith("private")
    assert "Authorization" in resp.headers["Vary"]


def test_indicator_series_etag_short_circuits(client):
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="ETAG_TEST",
            name="ETAG Test",
            source_id=src.id,
            frequency="Q",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        s.add(
            SeriesMetadata(
                indicator_id=ind.id, source_series_id="ETAG", frequency="Q", units="bn"
            )
        )
        s.commit()

    resp1 = client.get("/api/indicators/ETAG_TEST/series", headers=h)
    assert resp1.status_code == 200
    etag = resp1.headers.get("ETag")
    assert etag, "ETag should be present on series endpoint"

    resp2 = client.get(
        "/api/indicators/ETAG_TEST/series",
        headers={**h, "If-None-Match": etag},
    )
    assert resp2.status_code == 304


def test_sources_list_has_cache_control(client):
    h = _auth_header(client)
    resp = client.get("/api/sources", headers=h)
    assert resp.status_code == 200
    assert resp.headers["Cache-Control"].startswith("private")


def test_indicator_cards_enriched_summary(client):
    """Card grid endpoint returns spark + deltas alongside metadata."""
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="CARD_TEST",
            name="Card View",
            source_id=src.id,
            frequency="D",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(
            indicator_id=ind.id, source_series_id="CARD", frequency="D", units="x"
        )
        s.add(sm)
        s.commit()
        base = datetime(2026, 10, 1, tzinfo=UTC)
        # 30 ascending daily values ending at 129 → chg_1d=1, spark capped at 90
        for i in range(30):
            s.add(
                TimeSeries(
                    series_id=sm.id,
                    timestamp=base + timedelta(days=i),
                    value=Decimal(str(100 + i)),
                )
            )
        s.commit()

    resp = client.get("/api/indicators/cards", headers=h)
    assert resp.status_code == 200
    assert resp.headers["X-Total-Count"] >= "1"
    card = next(c for c in resp.json() if c["code"] == "CARD_TEST")
    assert card["latest_value"] == 129.0
    assert card["chg_1d"] == 1.0
    assert card["chg_20d"] == 20.0
    assert len(card["spark"]) == 30
    assert card["spark"][0] == 100.0


def test_indicator_cards_filter_and_no_series(client):
    """Filters apply, and an indicator without observations yields an empty card."""
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        s.add(
            Indicator(
                code="EMPTY_CARD",
                name="No Data Card",
                source_id=src.id,
                frequency="D",
                category="empty",
                country="US",
            )
        )
        s.commit()

    resp = client.get(
        "/api/indicators/cards", headers=h, params={"category": "empty"}
    )
    assert resp.status_code == 200
    cards = resp.json()
    assert len(cards) == 1
    assert cards[0]["code"] == "EMPTY_CARD"
    assert cards[0]["latest_value"] is None
    assert cards[0]["spark"] == []


def test_indicator_cards_spark_is_time_ordered(client):
    """Spark values must follow timestamp order even when the series zigzags
    (a value-ordered fetch would silently scramble the line)."""
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="ZIGZAG",
            name="Zigzag Card",
            source_id=src.id,
            frequency="D",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        sm = SeriesMetadata(
            indicator_id=ind.id, source_series_id="ZIG", frequency="D", units="x"
        )
        s.add(sm)
        s.commit()
        base = datetime(2026, 10, 1, tzinfo=UTC)
        for i, v in enumerate([90.0, 10.0, 80.0, 20.0, 70.0, 30.0, 60.0]):
            s.add(
                TimeSeries(
                    series_id=sm.id,
                    timestamp=base + timedelta(days=i),
                    value=Decimal(str(v)),
                )
            )
        s.commit()

    resp = client.get("/api/indicators/cards", headers=h, params={"q": "ZIGZAG"})
    assert resp.status_code == 200
    card = resp.json()[0]
    assert card["spark"] == [90.0, 10.0, 80.0, 20.0, 70.0, 30.0, 60.0]
    assert card["latest_value"] == 60.0


def test_indicator_facets_counts(client):
    """Facets endpoint returns per-country / per-category counts for the nav."""
    h = _auth_header(client)
    from app.models import DataSource

    with _open_session() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        s.add_all(
            [
                Indicator(
                    code="FACET_A1",
                    name="Facet A1",
                    source_id=src.id,
                    frequency="D",
                    category="facet_cat",
                    country="US",
                ),
                Indicator(
                    code="FACET_A2",
                    name="Facet A2",
                    source_id=src.id,
                    frequency="D",
                    category="facet_cat",
                    country="US",
                ),
                Indicator(
                    code="FACET_B",
                    name="Facet B",
                    source_id=src.id,
                    frequency="D",
                    category="other_cat",
                    country="CN",
                ),
            ]
        )
        s.commit()

    resp = client.get("/api/indicators/facets", headers=h)
    assert resp.status_code == 200
    countries = {c["value"]: c["count"] for c in resp.json()["countries"]}
    categories = {c["value"]: c["count"] for c in resp.json()["categories"]}
    assert countries.get("US", 0) >= 2
    assert countries.get("CN", 0) >= 1
    assert categories.get("facet_cat") == 2
    # descending by count within each facet
    counts = [c["count"] for c in resp.json()["countries"]]
    assert counts == sorted(counts, reverse=True)
