from typing import Annotated
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ..gateway.consent import Context, Limits, Operation, ProtectedRequest, decide, digest, execute, snapshot
from ..gateway.expiration import reconcile
from ..models import agents, approval_requests as q, consent_records as g, tasks
from ..security.identity import DB, event, user, worker
from ..privacy.policy import check_labels

router = APIRouter(prefix="/api", tags=["Consent"])


class Task(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    agent_id: UUID
    purpose: str = Field(min_length=1, max_length=200)


@router.post("/tasks", status_code=201)
def create_task(body: Task, db: DB, principal=Depends(user)):
    check_labels(db, principal.id, body.purpose)
    agent = db.scalar(select(agents.c.id).where(agents.c.owner_id == principal.id,
        agents.c.id == body.agent_id, agents.c.deleted_at.is_(None),
        agents.c.status == "active").with_for_update(read=True))
    if not agent:
        raise HTTPException(404, "Active agent required")
    tid = db.scalar(tasks.insert().values(owner_id=principal.id, session_id=principal.sid,
        agent_id=agent, purpose=body.purpose).returning(tasks.c.id))
    event(db, principal.id, "task_started", agent)
    db.commit()
    return {"id": tid, "purpose": body.purpose}


@router.get("/tasks")
def list_tasks(db: DB, principal=Depends(user)):
    return db.execute(select(tasks).where(tasks.c.owner_id == principal.id)
                      .order_by(tasks.c.created_at.desc())).mappings().all()


@router.post("/tasks/{task_id}/complete")
def complete(task_id: UUID, db: DB, principal=Depends(user)):
    aid = db.scalar(tasks.update().where(tasks.c.id == task_id,
        tasks.c.owner_id == principal.id, tasks.c.session_id == principal.sid,
        tasks.c.completed_at.is_(None)).values(completed_at=func.clock_timestamp())
        .returning(tasks.c.agent_id))
    if not aid:
        raise HTTPException(404, "Active task unavailable")
    event(db, principal.id, "task_completed", aid)
    db.commit()
    return {"status": "completed"}


@router.post("/consents/request", status_code=201)
def propose(body: ProtectedRequest | Context, request: Request, db: DB, agent=Depends(worker)):
    settings = request.app.state.settings if isinstance(body, ProtectedRequest) else None
    data = snapshot(db, agent, request.state.session_id, body, settings=settings)
    return record_request(db, agent, body, data)


def record_request(db, agent, body, data):
    cid = db.scalar(q.insert().values(owner_id=agent.owner_id, task_id=body.task_id,
        resource_id=body.resource_id, action=body.action, tool=body.tool,
        destination=body.destination, sensitivity=data["sensitivity"],
        context_digest=digest(data), snapshot=data).returning(q.c.id))
    event(db, agent.owner_id, "consent_requested", agent.id,
          "warning" if data["risk"]["band"] == "high" else "info",
          details={"request_id":str(cid), "risk":data["risk"]})
    db.commit()
    return {"id": cid, "status": "pending", "risk":data["risk"]}


@router.get("/consents")
def history(db: DB, principal=Depends(user), offset: Annotated[int, Query(ge=0)] = 0,
            pending: bool = False):
    reconcile(db, principal.id)
    db.commit()
    return db.execute(select(q.c.id, q.c.created_at, q.c.snapshot,
        func.coalesce(g.c.status, q.c.status).label("status"),
        g.c.created_at.label("approved_at"), g.c.max_uses, g.c.uses,
        g.c.expires_at, g.c.revoked_at).outerjoin(g, g.c.request_id == q.c.id)
        .where(q.c.owner_id == principal.id, q.c.status == "pending" if pending else True)
        .order_by(q.c.created_at.desc(), q.c.id)
        .offset(offset).limit(100)).mappings().all()


@router.post("/consents/{consent_id}/approve")
def approve(consent_id: UUID, body: Limits, request: Request, db: DB, principal=Depends(user)):
    return decide(db, principal, consent_id, "approved", body, request.state.token_expiry,
                  request.app.state.settings)


@router.post("/consents/{consent_id}/reject")
def reject(consent_id: UUID, request: Request, db: DB, principal=Depends(user)):
    return decide(db, principal, consent_id, "rejected", None, request.state.token_expiry)


@router.post("/consents/{consent_id}/revoke")
def revoke(consent_id: UUID, request: Request, db: DB, principal=Depends(user)):
    return decide(db, principal, consent_id, "revoked", None, request.state.token_expiry)


@router.post("/operations")
def operate(body: Operation, request: Request, db: DB, agent=Depends(worker)):
    return execute(db, agent, request.state.session_id, body, request.state.token_expiry)

