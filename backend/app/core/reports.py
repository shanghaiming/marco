"""Build and dispatch email reports.

The report content is a digest of:
- Alert events fired in the window (unacknowledged first)
- Top movers: indicators with the largest absolute daily change

Email delivery uses smtplib (stdlib). Templates are rendered with Jinja2.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from dataclasses import dataclass
from datetime import UTC, date, datetime, timedelta
from email.message import EmailMessage
from pathlib import Path

from jinja2 import Environment, FileSystemLoader, select_autoescape
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.config import Settings, get_settings
from app.models import AlertEvent, AlertRule, Indicator, SeriesMetadata, TimeSeries

logger = logging.getLogger(__name__)

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"


def _template_env() -> Environment:
    return Environment(
        loader=FileSystemLoader(TEMPLATES_DIR),
        autoescape=select_autoescape(["html", "xml"]),
        trim_blocks=True,
        lstrip_blocks=True,
    )


@dataclass(frozen=True)
class EventRow:
    fired_at: datetime
    rule_name: str
    indicator_code: str
    value: float
    message: str
    acknowledged: bool


@dataclass(frozen=True)
class MoverRow:
    code: str
    name: str
    prev_value: float | None
    last_value: float | None
    abs_change: float | None
    pct_change: float | None


@dataclass(frozen=True)
class ReportData:
    window_label: str
    window_start: datetime
    window_end: datetime
    alerts_fired: int
    alerts_unacked: int
    events: list[EventRow]
    movers: list[MoverRow]
    generated_at: datetime


def _fetch_events(session: Session, since: datetime, until: datetime) -> list[EventRow]:
    rows = session.execute(
        select(AlertEvent, AlertRule)
        .join(AlertRule, AlertRule.id == AlertEvent.rule_id)
        .where(AlertEvent.fired_at >= since, AlertEvent.fired_at < until)
        .order_by(desc(AlertEvent.fired_at))
        .limit(200)
    ).all()
    return [
        EventRow(
            fired_at=ev.fired_at,
            rule_name=rule.name,
            indicator_code=rule.indicator_code,
            value=ev.value,
            message=ev.message,
            acknowledged=ev.acknowledged,
        )
        for ev, rule in rows
    ]


def _fetch_movers(
    session: Session, lookback_days: int = 1, limit: int = 10
) -> list[MoverRow]:
    """Indicators ranked by absolute change over the last `lookback_days` day-window.

    Uses the latest two distinct observations per series inside the window. Series
    with fewer than two observations in the window are skipped.
    """
    end = datetime.now(UTC)
    start = end - timedelta(days=lookback_days + 1)

    # Pull (code, name, timestamp, value) for observations inside the window.
    rows = session.execute(
        select(
            Indicator.code,
            Indicator.name,
            TimeSeries.timestamp,
            TimeSeries.value,
        )
        .select_from(SeriesMetadata)
        .join(Indicator, Indicator.id == SeriesMetadata.indicator_id)
        .join(TimeSeries, TimeSeries.series_id == SeriesMetadata.id)
        .where(TimeSeries.timestamp >= start, TimeSeries.timestamp <= end)
        .where(TimeSeries.value.is_not(None))
        .order_by(Indicator.code, desc(TimeSeries.timestamp))
    ).all()

    by_code: dict[str, list[tuple[datetime, float]]] = {}
    for code, _name, ts, val in rows:
        by_code.setdefault(code, []).append((ts, float(val)))

    movers: list[MoverRow] = []
    for code, obs in by_code.items():
        # dedupe by date — series may have intraday noise
        seen_dates: set[date] = set()
        unique: list[tuple[datetime, float]] = []
        for ts, val in obs:
            d = ts.date() if ts.tzinfo is None else ts.astimezone(UTC).date()
            if d in seen_dates:
                continue
            seen_dates.add(d)
            unique.append((ts, val))
            if len(unique) >= 2:
                break
        if len(unique) < 2:
            continue
        last_ts, last_val = unique[0]
        prev_ts, prev_val = unique[1]
        abs_change = last_val - prev_val
        pct_change = abs_change / prev_val if prev_val else None
        name = next((n for c, n, _, _ in rows if c == code), code)
        movers.append(
            MoverRow(
                code=code,
                name=name,
                prev_value=prev_val,
                last_value=last_val,
                abs_change=abs_change,
                pct_change=pct_change,
            )
        )

    movers.sort(key=lambda m: abs(m.abs_change) if m.abs_change is not None else 0.0, reverse=True)
    return movers[:limit]


def build_report(
    session: Session,
    *,
    since: datetime,
    until: datetime,
    window_label: str,
    mover_lookback_days: int = 1,
) -> ReportData:
    """Pull data for the report window. Pure DB reads — no email sending."""
    events = _fetch_events(session, since, until)
    movers = _fetch_movers(session, lookback_days=mover_lookback_days)
    return ReportData(
        window_label=window_label,
        window_start=since,
        window_end=until,
        alerts_fired=len(events),
        alerts_unacked=sum(1 for e in events if not e.acknowledged),
        events=events,
        movers=movers,
        generated_at=datetime.now(UTC),
    )


def render_html(data: ReportData, settings: Settings) -> str:
    env = _template_env()
    template = env.get_template("daily_report.html.j2")
    return template.render(
        data=data,
        base_url=settings.report_base_url.rstrip("/") if settings.report_base_url else "",
        year=data.generated_at.year,
    )


def _build_message(
    *, subject: str, html: str, from_addr: str, to_addrs: list[str]
) -> EmailMessage:
    msg = EmailMessage()
    msg["Subject"] = subject
    msg["From"] = from_addr
    msg["To"] = ", ".join(to_addrs)
    msg.set_content("This message requires an HTML-capable email client.")
    msg.add_alternative(html, subtype="html")
    return msg


def send_email(
    *, subject: str, html: str, to_addrs: list[str], settings: Settings | None = None
) -> None:
    """Send an HTML email using the configured SMTP server.

    Raises if SMTP is not configured or the server rejects the message.
    """
    settings = settings or get_settings()
    if not settings.smtp_host:
        raise RuntimeError("SMTP host is not configured")
    if not to_addrs:
        raise RuntimeError("No recipients configured")
    from_addr = settings.smtp_from or settings.smtp_user
    if not from_addr:
        raise RuntimeError("smtp_from or smtp_user must be set")

    message = _build_message(
        subject=subject, html=html, from_addr=from_addr, to_addrs=to_addrs
    )

    context = ssl.create_default_context()
    if settings.smtp_port == 465:
        with smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, context=context, timeout=30
        ) as server:
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
            server.send_message(message)
        return

    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=30) as server:
        if settings.smtp_use_tls:
            server.starttls(context=context)
            if settings.smtp_user and settings.smtp_password:
                server.login(settings.smtp_user, settings.smtp_password)
        elif settings.smtp_user and settings.smtp_password:
            server.login(settings.smtp_user, settings.smtp_password)
        server.send_message(message)


def dispatch_report(
    *,
    kind: str,
    recipients: list[str] | None = None,
    settings: Settings | None = None,
    session: Session | None = None,
) -> dict:
    """Build, render, and send a report. Returns a small summary dict.

    `kind` is "daily" or "weekly" (controls the window length and subject).
    """
    settings = settings or get_settings()
    own_session = session is None
    if session is None:
        from app.tasks.ingestion import get_db_session

        session = get_db_session()

    try:
        until = datetime.now(UTC)
        if kind == "weekly":
            since = until - timedelta(days=7)
            window_label = "Past 7 days"
            mover_lookback = 7
            subject = f"Marco weekly macro digest — {until:%Y-%m-%d}"
        else:
            since = until - timedelta(days=1)
            window_label = "Past 24 hours"
            mover_lookback = 1
            subject = f"Marco daily macro digest — {until:%Y-%m-%d}"

        data = build_report(
            session,
            since=since,
            until=until,
            window_label=window_label,
            mover_lookback_days=mover_lookback,
        )
        html = render_html(data, settings)
        to_addrs = recipients or settings.report_recipients_list
        if not to_addrs:
            raise RuntimeError("No report recipients configured")
        send_email(subject=subject, html=html, to_addrs=to_addrs, settings=settings)
        return {
            "kind": kind,
            "recipients": to_addrs,
            "alerts_fired": data.alerts_fired,
            "alerts_unacked": data.alerts_unacked,
            "movers": len(data.movers),
        }
    finally:
        if own_session:
            session.close()
