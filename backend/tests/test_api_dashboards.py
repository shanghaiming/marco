"""Integration tests for the dashboards API."""
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import reset_settings_cache
from app.db import get_db, reset_engine_cache
from app.main import app, seed_data_sources
from app.models import Base, DataSource, Indicator


@pytest.fixture
def client():
    """In-memory DB + TestClient wired to the app's db singletons."""
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)

    reset_engine_cache()
    reset_settings_cache()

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


def _auth_header(client: TestClient) -> dict:
    resp = client.post("/api/auth/login", json={"username": "admin", "password": "test-pass"})
    assert resp.status_code == 200, resp.text
    return {"Authorization": f"Bearer {resp.json()['access_token']}"}


def _seed_indicator() -> str:
    """Seed one indicator and return its code."""
    from app.db import get_session_factory

    with get_session_factory()() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="TEST_DASH_IND",
            name="Test Indicator",
            source_id=src.id,
            frequency="D",
            category="test",
            country="US",
        )
        s.add(ind)
        s.commit()
        return ind.code


def test_dashboards_require_auth(client):
    resp = client.get("/api/dashboards")
    assert resp.status_code == 401


def test_list_dashboards_empty(client):
    h = _auth_header(client)
    resp = client.get("/api/dashboards", headers=h)
    assert resp.status_code == 200
    assert resp.json() == []
    assert resp.headers["Cache-Control"].startswith("private")
    assert "Authorization" in resp.headers["Vary"]


def test_create_and_get_dashboard(client):
    h = _auth_header(client)
    resp = client.post(
        "/api/dashboards",
        json={"name": "Macro Overview", "description": "Key rates"},
        headers=h,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "Macro Overview"
    assert body["description"] == "Key rates"
    assert body["panels"] == []
    dashboard_id = body["id"]

    resp = client.get(f"/api/dashboards/{dashboard_id}", headers=h)
    assert resp.status_code == 200
    assert resp.json()["name"] == "Macro Overview"


def test_create_dashboard_rejects_duplicate_name(client):
    h = _auth_header(client)
    client.post("/api/dashboards", json={"name": "Dup"}, headers=h)
    resp = client.post("/api/dashboards", json={"name": "Dup"}, headers=h)
    assert resp.status_code == 409


def test_update_dashboard(client):
    h = _auth_header(client)
    create = client.post("/api/dashboards", json={"name": "Old"}, headers=h).json()
    resp = client.put(
        f"/api/dashboards/{create['id']}",
        json={"name": "New", "description": "updated"},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    assert resp.json()["name"] == "New"
    assert resp.json()["description"] == "updated"


def test_update_dashboard_unknown_returns_404(client):
    h = _auth_header(client)
    resp = client.put("/api/dashboards/9999", json={"name": "X"}, headers=h)
    assert resp.status_code == 404


def test_delete_dashboard(client):
    h = _auth_header(client)
    create = client.post("/api/dashboards", json={"name": "Bye"}, headers=h).json()
    resp = client.delete(f"/api/dashboards/{create['id']}", headers=h)
    assert resp.status_code == 204
    resp = client.get(f"/api/dashboards/{create['id']}", headers=h)
    assert resp.status_code == 404


def test_add_panel_auto_position(client):
    h = _auth_header(client)
    dash = client.post("/api/dashboards", json={"name": "D"}, headers=h).json()
    code = _seed_indicator()

    p1 = client.post(
        f"/api/dashboards/{dash['id']}/panels",
        json={"indicator_code": code},
        headers=h,
    ).json()
    p2 = client.post(
        f"/api/dashboards/{dash['id']}/panels",
        json={"indicator_code": code},
        headers=h,
    ).json()
    assert p1["position"] == 0
    assert p2["position"] == 1
    assert p1["chart_type"] == "line"


def test_add_panel_rejects_unknown_indicator(client):
    h = _auth_header(client)
    dash = client.post("/api/dashboards", json={"name": "D"}, headers=h).json()
    resp = client.post(
        f"/api/dashboards/{dash['id']}/panels",
        json={"indicator_code": "DOES_NOT_EXIST"},
        headers=h,
    )
    assert resp.status_code == 404


def test_add_panel_rejects_invalid_chart_type(client):
    h = _auth_header(client)
    dash = client.post("/api/dashboards", json={"name": "D"}, headers=h).json()
    code = _seed_indicator()
    resp = client.post(
        f"/api/dashboards/{dash['id']}/panels",
        json={"indicator_code": code, "chart_type": "scatter"},
        headers=h,
    )
    assert resp.status_code == 422


def test_update_panel(client):
    h = _auth_header(client)
    dash = client.post("/api/dashboards", json={"name": "D"}, headers=h).json()
    code = _seed_indicator()
    panel = client.post(
        f"/api/dashboards/{dash['id']}/panels",
        json={"indicator_code": code, "chart_type": "line"},
        headers=h,
    ).json()
    resp = client.put(
        f"/api/dashboards/{dash['id']}/panels/{panel['id']}",
        json={"title": "My Chart", "chart_type": "area", "position": 5},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["title"] == "My Chart"
    assert body["chart_type"] == "area"
    assert body["position"] == 5


def test_delete_panel(client):
    h = _auth_header(client)
    dash = client.post("/api/dashboards", json={"name": "D"}, headers=h).json()
    code = _seed_indicator()
    panel = client.post(
        f"/api/dashboards/{dash['id']}/panels",
        json={"indicator_code": code},
        headers=h,
    ).json()
    resp = client.delete(
        f"/api/dashboards/{dash['id']}/panels/{panel['id']}", headers=h
    )
    assert resp.status_code == 204
    fetched = client.get(f"/api/dashboards/{dash['id']}", headers=h).json()
    assert fetched["panels"] == []


def test_list_dashboard_summary_includes_panel_count(client):
    h = _auth_header(client)
    dash = client.post("/api/dashboards", json={"name": "D"}, headers=h).json()
    code = _seed_indicator()
    for _ in range(3):
        client.post(
            f"/api/dashboards/{dash['id']}/panels",
            json={"indicator_code": code},
            headers=h,
        )
    rows = client.get("/api/dashboards", headers=h).json()
    assert rows[0]["panel_count"] == 3
