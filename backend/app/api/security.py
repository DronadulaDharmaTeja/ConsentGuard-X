"""Tenant-scoped, advisory assessment and security monitoring."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import select

from ..gateway import risk
from ..gateway.expiration import reconcile
from ..models import (agents, approval_requests as q, consent_records as grants,
                      security_events as events, security_policies as policies, users,
                      risk_assessments as assessments, operations)
from ..privacy.policy import policy
from ..privacy.analyzer import inspect
from ..security.identity import DB, admin, event, user

router = APIRouter(prefix="/api/security", tags=["Security"])


def scope(owner_id: UUID | None = None, principal=Depends(user)):
    if owner_id and owner_id != principal.id and principal.role != "admin":
        raise HTTPException(403, "Administrator required")
    return owner_id or principal.id


def fetch(db, owner, *, limit, offset, alerts=False, agent_id=None, kind=None):
    c = events.c
    stmt = select(events).where(c.owner_id == owner)
    if alerts:
        stmt = stmt.where(c.severity != "info")
    if agent_id:
        stmt = stmt.where(c.agent_id == agent_id)
    if kind:
        stmt = stmt.where(c.kind == kind)
    return db.execute(stmt.order_by(c.created_at.desc(), c.id.desc())
                      .offset(offset).limit(limit)).mappings().all()


@router.get("/events")
def history(db: DB, owner=Depends(scope), agent_id: UUID | None = None,
            kind: str | None = None, limit: int = Query(100, ge=1, le=500),
            offset: int = Query(0, ge=0)):
    return fetch(db, owner, agent_id=agent_id, kind=kind, limit=limit, offset=offset)


@router.get("/alerts")
def alerts(db: DB, owner=Depends(scope), agent_id: UUID | None = None,
           limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    return fetch(db, owner, agent_id=agent_id, alerts=True, limit=limit, offset=offset)


@router.get("/policy")
def read_policy(db: DB, owner=Depends(scope)):
    policy_id, rules = risk.current(db, owner)
    return {"id": policy_id, "rules": rules}


@router.get("/risks")
def risks(db: DB, owner=Depends(scope), agent_id: UUID | None = None,
          limit: int = Query(100, ge=1, le=500), offset: int = Query(0, ge=0)):
    query = select(assessments, operations.c.agent_id, operations.c.outcome,
                   operations.c.request_id).join(operations,
        assessments.c.operation_id == operations.c.id).where(assessments.c.owner_id == owner)
    if agent_id:
        query = query.where(operations.c.agent_id == agent_id)
    return db.execute(query.order_by(assessments.c.created_at.desc(), assessments.c.id)
                      .offset(offset).limit(limit)).mappings().all()


@router.put("/policy")
def set_policy(body: risk.Rules, db: DB, principal=Depends(admin), owner=Depends(scope)):
    if not db.scalar(select(users.c.id).where(users.c.id == owner)):
        raise HTTPException(404, "Account unavailable")
    version, privacy = policy(db, owner, writing=True)
    policy_id = db.scalar(policies.insert().values(owner_id=owner, version=version+1,
        rules={"privacy":privacy.model_dump(), "risk":body.model_dump()}).returning(policies.c.id))
    event(db, owner, "risk_policy_updated", severity="warning",
          details={"administrator":str(principal.id), "policy_id":str(policy_id),
                   "rules":body.model_dump()})
    db.commit()
    return {"id": policy_id, "rules": body}


class Evaluation(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent_id: UUID
    purpose: str | None = Field(default=None, min_length=1, max_length=200)
    text: SecretStr | None = Field(default=None, min_length=1, max_length=12000)


@router.post("/evaluate")
def evaluate(body: Evaluation, db: DB, principal=Depends(user)):
    """Score a stored request or a stricter hypothetical scenario. Never issue consent."""
    version, prefs = policy(db, principal.id)
    reconcile(db, principal.id)
    record = db.execute(select(q.c.snapshot, q.c.status,
        grants.c.status.label("grant_status")).outerjoin(grants, grants.c.request_id == q.c.id)
        .where(q.c.id == body.consent_id, q.c.owner_id == principal.id)).first()
    if not record:
        raise HTTPException(404, "Request unavailable")
    data = dict(record.snapshot)
    policy_id, rules = risk.current(db, principal.id)
    active = db.scalar(select(agents.c.id).where(agents.c.id == UUID(data["agent"]),
        agents.c.owner_id == principal.id, agents.c.status == "active",
        agents.c.generation == data["generation"], agents.c.deleted_at.is_(None)))
    mismatch = body.purpose is not None and body.purpose != data["context"]["purpose"]
    invalid = (record.grant_status != "approved" or record.status != "approved"
               or version != data["privacy_version"] or data["session"] != str(principal.sid)
               or data.get("risk", {}).get("policy_id") != policy_id)
    injection = False
    if body.text is not None:
        value = body.text.get_secret_value()
        report = inspect(value, **prefs.model_dump())
        injection = bool(report["signals"])
        levels = ["unclassified", "public", "private", "personal", "confidential", "restricted"]
        data["sensitivity"] = max(data["sensitivity"], report["classification"], key=levels.index)
        data["preview_bytes"] = len(value.encode())
    result = risk.assess(data, rules, invalid=invalid, mismatch=mismatch, identity=not active,
                         injection=injection)
    event(db, principal.id, "risk_preview", UUID(data["agent"]),
          "warning" if result["requirement"] == "deny" or result["band"] == "high" else "info",
          details={"request_id":str(body.consent_id), "risk":{**result, "policy_id":policy_id}})
    db.commit()
    return {**result, "policy_id":policy_id, "authorized":False}

