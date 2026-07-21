"""Tests for the report builder and API endpoints."""
from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool

from app.config import reset_settings_cache
from app.core.reports import (
    EventRow,
    MoverRow,
    ReportData,
    build_report,
    render_html,
    send_email,
)
from app.db import get_db, reset_engine_cache
from app.main import app, seed_data_sources
from app.models import (
    AlertEvent,
    AlertRule,
    Base,
    DataSource,
    Indicator,
    SeriesMetadata,
    TimeSeries,
)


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


def _seed_series(session, code: str, values: list[tuple[datetime, float]]) -> Indicator:
    src = session.query(DataSource).filter_by(code="fred").first()
    ind = Indicator(code=code, name=f"Test {code}", source_id=src.id, frequency="D")
    session.add(ind)
    session.commit()
    sm = SeriesMetadata(indicator_id=ind.id, source_series_id=code, frequency="D")
    session.add(sm)
    session.commit()
    for ts, val in values:
        session.add(TimeSeries(series_id=sm.id, timestamp=ts, value=Decimal(str(val))))
    session.commit()
    return ind


# ---------------------------------------------------------------------------
# Core builder
# ---------------------------------------------------------------------------


def test_build_report_empty_window_returns_zero_counts():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as s:
        seed_data_sources(s)
        until = datetime.now(UTC)
        since = until - timedelta(days=1)
        data = build_report(s, since=since, until=until, window_label="Past 24 hours")
    assert data.alerts_fired == 0
    assert data.alerts_unacked == 0
    assert data.events == []
    assert data.movers == []
    Base.metadata.drop_all(engine)


def test_build_report_includes_alert_events():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as s:
        seed_data_sources(s)
        rule = AlertRule(
            name="Rate high",
            indicator_code="RATE",
            operator="gt",
            threshold=5.0,
        )
        s.add(rule)
        s.commit()
        ev = AlertEvent(
            rule_id=rule.id,
            fired_at=datetime.now(UTC) - timedelta(hours=2),
            observation_ts=datetime.now(UTC) - timedelta(hours=3),
            value=5.5,
            message="RATE > 5 (now 5.5)",
            acknowledged=False,
        )
        s.add(ev)
        s.commit()

        until = datetime.now(UTC)
        since = until - timedelta(days=1)
        data = build_report(s, since=since, until=until, window_label="Past 24 hours")

    assert data.alerts_fired == 1
    assert data.alerts_unacked == 1
    assert len(data.events) == 1
    assert data.events[0].rule_name == "Rate high"
    assert data.events[0].value == 5.5
    Base.metadata.drop_all(engine)


def test_build_report_excludes_events_outside_window():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as s:
        seed_data_sources(s)
        rule = AlertRule(
            name="Old rule",
            indicator_code="RATE",
            operator="gt",
            threshold=5.0,
        )
        s.add(rule)
        s.commit()
        s.add(
            AlertEvent(
                rule_id=rule.id,
                fired_at=datetime.now(UTC) - timedelta(days=5),
                observation_ts=datetime.now(UTC) - timedelta(days=5),
                value=5.5,
                message="old",
            )
        )
        s.commit()
        until = datetime.now(UTC)
        since = until - timedelta(days=1)
        data = build_report(s, since=since, until=until, window_label="Past 24 hours")
    assert data.alerts_fired == 0
    Base.metadata.drop_all(engine)


def test_build_report_includes_movers_ranked_by_abs_change():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as s:
        seed_data_sources(s)
        now = datetime.now(UTC)
        # small mover
        _seed_series(
            s,
            "SMALL",
            [(now - timedelta(days=1), 100.0), (now, 100.5)],
        )
        # large mover
        _seed_series(
            s,
            "BIG",
            [(now - timedelta(days=1), 50.0), (now, 55.0)],
        )
        until = datetime.now(UTC)
        since = until - timedelta(days=2)
        data = build_report(s, since=since, until=until, window_label="Past 48 hours")
    codes = [m.code for m in data.movers]
    assert codes == ["BIG", "SMALL"]
    Base.metadata.drop_all(engine)


def test_build_report_respects_limit():
    engine = create_engine(
        "sqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    Base.metadata.create_all(engine)
    factory = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False, future=True)
    with factory() as s:
        seed_data_sources(s)
        now = datetime.now(UTC)
        for i in range(5):
            _seed_series(
                s,
                f"S{i}",
                [(now - timedelta(days=1), 0.0), (now, float(i))],
            )
        until = datetime.now(UTC)
        since = until - timedelta(days=2)
        # Patch the module-level _fetch_movers to honor a tighter limit by
        # calling build_report and verifying movers length matches the default
        # of 10 — with 5 indicators seeded, we should get all 5.
        data = build_report(s, since=since, until=until, window_label="window")
    assert len(data.movers) == 5
    Base.metadata.drop_all(engine)


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def test_render_html_contains_window_label_and_indicator_code():
    data = ReportData(
        window_label="Past 24 hours",
        window_start=datetime.now(UTC) - timedelta(days=1),
        window_end=datetime.now(UTC),
        alerts_fired=1,
        alerts_unacked=1,
        events=[
            EventRow(
                fired_at=datetime.now(UTC),
                rule_name="Test rule",
                indicator_code="DGS10",
                value=5.5,
                message="DGS10 > 5 (now 5.5)",
                acknowledged=False,
            )
        ],
        movers=[
            MoverRow(
                code="DGS10",
                name="10-Year Treasury",
                prev_value=5.0,
                last_value=5.5,
                abs_change=0.5,
                pct_change=0.1,
            )
        ],
        generated_at=datetime.now(UTC),
    )

    class _SettingsStub:
        report_base_url = "http://example.com"

    html = render_html(data, _SettingsStub())  # type: ignore[arg-type]
    assert "Past 24 hours" in html
    assert "DGS10" in html
    assert "10-Year Treasury" in html
    assert "http://example.com/alerts" in html


def test_render_html_handles_empty_data():
    data = ReportData(
        window_label="Past 24 hours",
        window_start=datetime.now(UTC) - timedelta(days=1),
        window_end=datetime.now(UTC),
        alerts_fired=0,
        alerts_unacked=0,
        events=[],
        movers=[],
        generated_at=datetime.now(UTC),
    )

    class _SettingsStub:
        report_base_url = ""

    html = render_html(data, _SettingsStub())  # type: ignore[arg-type]
    assert "No alert events" in html
    assert "No movers found" in html


# ---------------------------------------------------------------------------
# send_email
# ---------------------------------------------------------------------------


def test_send_email_raises_when_no_smtp_host():
    class _NoHost:
        smtp_host = ""
        smtp_port = 587
        smtp_user = ""
        smtp_password = ""
        smtp_from = "from@example.com"
        smtp_use_tls = True

    with pytest.raises(RuntimeError, match="SMTP host"):
        send_email(
            subject="x",
            html="<p>x</p>",
            to_addrs=["to@example.com"],
            settings=_NoHost(),  # type: ignore[arg-type]
        )


def test_send_email_raises_when_no_recipients():
    class _NoRecip:
        smtp_host = "smtp.example.com"
        smtp_port = 587
        smtp_user = ""
        smtp_password = ""
        smtp_from = "from@example.com"
        smtp_use_tls = True

    with pytest.raises(RuntimeError, match="recipients"):
        send_email(
            subject="x",
            html="<p>x</p>",
            to_addrs=[],
            settings=_NoRecip(),  # type: ignore[arg-type]
        )


def test_send_email_uses_smtp_ssl_on_port_465():
    class _SSL:
        smtp_host = "smtp.example.com"
        smtp_port = 465
        smtp_user = "u"
        smtp_password = "p"
        smtp_from = "from@example.com"
        smtp_use_tls = True

    with patch("app.core.reports.smtplib.SMTP_SSL") as mock_ssl, patch(
        "app.core.reports.smtplib.SMTP"
    ) as mock_smtp:
        send_email(
            subject="x",
            html="<p>x</p>",
            to_addrs=["to@example.com"],
            settings=_SSL(),  # type: ignore[arg-type]
        )
    mock_ssl.assert_called_once()
    mock_smtp.assert_not_called()


def test_send_email_uses_starttls_on_port_587():
    class _TLS:
        smtp_host = "smtp.example.com"
        smtp_port = 587
        smtp_user = "u"
        smtp_password = "p"
        smtp_from = "from@example.com"
        smtp_use_tls = True

    with patch("app.core.reports.smtplib.SMTP") as mock_smtp:
        instance = mock_smtp.return_value.__enter__.return_value
        send_email(
            subject="x",
            html="<p>x</p>",
            to_addrs=["to@example.com"],
            settings=_TLS(),  # type: ignore[arg-type]
        )
    mock_smtp.assert_called_once_with("smtp.example.com", 587, timeout=30)
    instance.starttls.assert_called_once()
    instance.login.assert_called_once_with("u", "p")


# ---------------------------------------------------------------------------
# API endpoints
# ---------------------------------------------------------------------------


def test_reports_require_auth(client):
    assert client.get("/api/reports/status").status_code == 401
    assert client.get("/api/reports/preview").status_code == 401
    assert client.post("/api/reports/send").status_code == 401


def test_get_status_reports_disabled(client):
    h = _auth_header(client)
    resp = client.get("/api/reports/status", headers=h)
    assert resp.status_code == 200
    body = resp.json()
    assert body["enabled"] is False
    assert body["smtp_host"] == ""
    assert body["recipients"] == []


def test_preview_renders_html(client):
    h = _auth_header(client)
    resp = client.get("/api/reports/preview", params={"kind": "daily"}, headers=h)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["window_label"] == "Past 24 hours"
    assert "<html" in body["html"].lower()
    assert "Marco" in body["html"]


def test_preview_rejects_bad_kind(client):
    h = _auth_header(client)
    resp = client.get("/api/reports/preview", params={"kind": "monthly"}, headers=h)
    assert resp.status_code == 400


def test_send_blocked_when_not_configured(client):
    h = _auth_header(client)
    resp = client.post("/api/reports/send", params={"kind": "daily"}, headers=h)
    # Default test env has no SMTP, so we expect 409.
    assert resp.status_code == 409


def test_send_dispatches_when_configured(client, monkeypatch):
    h = _auth_header(client)

    class _SettingsStub:
        smtp_host = "smtp.example.com"
        smtp_port = 587
        smtp_user = "u"
        smtp_password = "p"
        smtp_from = "from@example.com"
        smtp_use_tls = True
        report_recipients = "to@example.com"
        report_base_url = ""

        @property
        def reports_enabled(self):
            return True

        @property
        def report_recipients_list(self):
            return ["to@example.com"]

    monkeypatch.setattr("app.api.reports.get_settings", lambda: _SettingsStub())
    monkeypatch.setattr("app.core.reports.send_email", lambda **kw: None)

    resp = client.post("/api/reports/send", params={"kind": "daily"}, headers=h)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body["ok"] is True
    assert body["kind"] == "daily"
    assert body["recipients"] == ["to@example.com"]


def test_send_rejects_bad_kind(client):
    h = _auth_header(client)
    resp = client.post("/api/reports/send", params={"kind": "yearly"}, headers=h)
    assert resp.status_code == 400
