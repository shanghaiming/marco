"""Integration tests for /api/alerts endpoints."""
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
    from app.db import get_session_factory

    with get_session_factory()() as s:
        src = s.query(DataSource).filter_by(code="fred").first()
        ind = Indicator(
            code="ALERT_TEST",
            name="Alert Test Indicator",
            source_id=src.id,
            frequency="D",
        )
        s.add(ind)
        s.commit()
        return ind.code


def test_alerts_require_auth(client):
    assert client.get("/api/alerts/rules").status_code == 401
    assert client.get("/api/alerts/events").status_code == 401


def test_create_rule(client):
    h = _auth_header(client)
    code = _seed_indicator()
    resp = client.post(
        "/api/alerts/rules",
        json={
            "name": "Rate high",
            "indicator_code": code,
            "operator": "gt",
            "threshold": 5.0,
        },
        headers=h,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["name"] == "Rate high"
    assert body["operator"] == "gt"
    assert body["enabled"] is True


def test_create_rule_rejects_unknown_indicator(client):
    h = _auth_header(client)
    resp = client.post(
        "/api/alerts/rules",
        json={
            "name": "X",
            "indicator_code": "DOES_NOT_EXIST",
            "operator": "gt",
            "threshold": 1.0,
        },
        headers=h,
    )
    assert resp.status_code == 404


def test_create_rule_rejects_bad_operator(client):
    h = _auth_header(client)
    code = _seed_indicator()
    resp = client.post(
        "/api/alerts/rules",
        json={
            "name": "X",
            "indicator_code": code,
            "operator": "near",
            "threshold": 1.0,
        },
        headers=h,
    )
    assert resp.status_code == 422


def test_update_and_delete_rule(client):
    h = _auth_header(client)
    code = _seed_indicator()
    rule = client.post(
        "/api/alerts/rules",
        json={
            "name": "Old",
            "indicator_code": code,
            "operator": "gt",
            "threshold": 1.0,
        },
        headers=h,
    ).json()
    resp = client.put(
        f"/api/alerts/rules/{rule['id']}",
        json={"threshold": 2.0, "enabled": False, "name": "New"},
        headers=h,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["threshold"] == 2.0
    assert body["enabled"] is False
    assert body["name"] == "New"

    del_resp = client.delete(f"/api/alerts/rules/{rule['id']}", headers=h)
    assert del_resp.status_code == 204
    assert client.get("/api/alerts/rules", headers=h).json() == []


def test_list_rules(client):
    h = _auth_header(client)
    code = _seed_indicator()
    for i in range(3):
        client.post(
            "/api/alerts/rules",
            json={
                "name": f"Rule {i}",
                "indicator_code": code,
                "operator": "gt",
                "threshold": float(i),
            },
            headers=h,
        )
    resp = client.get("/api/alerts/rules", headers=h)
    assert resp.status_code == 200
    assert len(resp.json()) == 3


def test_scan_endpoint_no_rules(client):
    h = _auth_header(client)
    resp = client.post("/api/alerts/scan", headers=h)
    assert resp.status_code == 200
    assert resp.json() == {"events_fired": 0}
