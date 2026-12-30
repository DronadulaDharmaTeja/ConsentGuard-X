"""Metadata only. Reports separate actual decisions from previews."""
from datetime import date, datetime, timedelta, timezone
from threading import BoundedSemaphore
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from sqlalchemy import func, select

from .security import scope
from ..models import (audit_logs as logs, security_events as events, operations,
                      risk_assessments as scores, agents, approval_requests, consent_records)
from ..security.identity import DB, event, user
from ..services.audit_excel import workbook
from ..services.audit import verify
from ..gateway.expiration import reconcile

router = APIRouter(prefix="/api/audit", tags=["Audit"])
export_slots = BoundedSemaphore(2)
EXPORT_ROWS = 5000


@router.get("/export.xlsx", response_class=Response)
def export_excel(request: Request, db: DB, start: date, end: date,
                 before: int | None = Query(None, ge=1), principal=Depends(user)):
    if set(request.query_params) - {"start", "end", "before"}:
        raise HTTPException(400, "Only dates and the page cursor are accepted.")
    if not 0 <= (end-start).days < 31 or end == date.max:
        raise HTTPException(422, "Choose an inclusive range of 1 to 31 days.")
    if not export_slots.acquire(blocking=False):
        raise HTTPException(429, "Export service busy", headers={"Retry-After": "5"})
    try:
        lower = datetime.combine(start, datetime.min.time(), timezone.utc)
        upper = datetime.combine(end, datetime.min.time(), timezone.utc) + timedelta(days=1)
        stmt = select(logs.c.sequence, events.c.created_at, events.c.kind, events.c.severity,
                      events.c.agent_id, events.c.id).join(events, events.c.id == logs.c.event_id).where(
            logs.c.owner_id == principal.id, events.c.owner_id == principal.id,
            events.c.created_at >= lower, events.c.created_at < upper)
        if before:
            stmt = stmt.where(logs.c.sequence < before)
        rows = db.execute(stmt.order_by(logs.c.sequence.desc()).limit(EXPORT_ROWS+1)).all()
        if not rows:
            raise HTTPException(404, "No audit events in the selected dates.")
        headers = {"Content-Disposition": f'attachment; filename="audit-{start}-{end}.xlsx"',
                   "X-Content-Type-Options": "nosniff"}
        if len(rows) > EXPORT_ROWS:
            rows = rows[:EXPORT_ROWS]
            headers["X-Next-Before"] = str(rows[-1].sequence)
        content = workbook(rows)
        event(db, principal.id, "audit_export_generated",
              details={"rows":len(rows), "start":str(start), "end":str(end)})
        db.commit()
        return Response(content, headers=headers,
                        media_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    finally:
        export_slots.release()


@router.get("/logs")
def history(db: DB, owner=Depends(scope), before: int | None = Query(None, ge=1),
            limit: int = Query(100, ge=1, le=500), agent_id: UUID | None = None):
    stmt = select(logs.c.sequence, logs.c.digest, logs.c.previous_digest, events).join(
        events, events.c.id == logs.c.event_id).where(logs.c.owner_id == owner)
    if before:
        stmt = stmt.where(logs.c.sequence < before)
    if agent_id:
        stmt = stmt.where(events.c.agent_id == agent_id)
    return db.execute(stmt.order_by(logs.c.sequence.desc()).limit(limit)).mappings().all()


@router.get("/verify")
def integrity(db: DB, owner=Depends(scope)):
    return verify(db, owner)


@router.get("/reports")
def reports(db: DB, owner=Depends(scope), days: int = Query(30, ge=1, le=365)):
    reconcile(db, owner)
    db.commit()
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)

    def window(table):
        return (table.c.owner_id == owner, table.c.created_at >= start, table.c.created_at < end)

    def groups(table, field, *conditions):
        return dict(db.execute(select(field.label("bucket"), func.count()).where(
            *conditions).group_by("bucket")).all())

    c = events.c
    kinds = groups(events, c.kind, *window(events))
    severities = groups(events, c.severity, *window(events))
    day = func.date(func.timezone("UTC", c.created_at))
    trend = db.execute(select(day.label("date"), func.count().label("events"),
        func.count().filter(c.severity != "info").label("alerts")).where(*window(events))
        .group_by("date").order_by("date")).mappings().all()
    band = c.details["risk"]["band"].as_string()
    bands = groups(events, band, *window(events), c.kind == "consent_requested", band.is_not(None))
    agent_counts = groups(agents, agents.c.status, agents.c.owner_id == owner, agents.c.deleted_at.is_(None))
    requests = groups(approval_requests, approval_requests.c.status, *window(approval_requests))
    grants = groups(consent_records, consent_records.c.status, *window(consent_records))
    outcomes = groups(operations, operations.c.outcome, *window(operations))
    stats = db.execute(select(func.count().label("count"), func.max(scores.c.score).label("peak"),
        func.avg(scores.c.score).label("mean")).where(*window(scores))).mappings().one()
    blocked_transmissions = db.scalar(select(func.count()).select_from(events).where(
        *window(events), c.kind.startswith("consent_denied_", autoescape=True),
        c.details["action"].as_string().in_(["upload", "submit", "send"])))
    return {"from":start,"until":end,"agents_now":agent_counts,"requests":requests,
            "grant_states":grants,"operations":outcomes,"operation_risk":stats,
            "blocked_transmissions":blocked_transmissions,
            "high_risk_requests":bands.get("high",0)+bands.get("critical",0),
            "request_risk_bands":bands,"event_kinds":kinds,"severity":severities,"daily_utc":trend,
            "blocked_attempts":sum(v for k,v in kinds.items() if k.startswith(
                ("consent_denied_", "metadata_blocked_", "protected_read_blocked"))),
            "sensitive_detections":sum(kinds.get("privacy_"+label,0)
                for label in ("personal","confidential","restricted"))}

