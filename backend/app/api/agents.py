from typing import Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import func, select

from ..models import agents as a, agent_permissions as p, resources as r, security_events
from ..security.identity import DB, event, token, user, worker
from ..privacy.policy import check_labels

router = APIRouter(prefix="/api", tags=["Agents"])
TOOLS = {"documents": {"read"}, "browser": {"visit", "submit", "upload"},
         "memory": {"store", "retrieve"}, "messages": {"send", "receive"}}


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)


class Resource(Input):
    classification: Literal["public", "private", "confidential"] = "private"


class Scope(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource_id: UUID
    tool: str
    action: str


class Agent(Input):
    role: Literal["reader", "assistant"]
    status: Literal["inactive", "active", "suspended"] = "inactive"
    permissions: list[Scope] = Field(default_factory=list, max_length=64)


@router.post("/resources", status_code=201)
def resource(body: Resource, db: DB, principal=Depends(user)):
    from sqlalchemy.dialects.postgresql import insert
    check_labels(db, principal.id, body.name)
    rid = db.scalar(insert(r).values(owner_id=principal.id, version=1, **body.model_dump())
                    .on_conflict_do_nothing().returning(r.c.id))
    if not rid:
        raise HTTPException(409, "Resource already registered")
    db.commit()
    return {"id": rid}


@router.get("/resources")
def resources(db: DB, principal=Depends(user)):
    return db.execute(select(r).where(r.c.owner_id == principal.id)).mappings().all()


def find(db, owner, aid, lock=False):
    query = select(a).where(a.c.id == aid, a.c.owner_id == owner, a.c.deleted_at.is_(None))
    row = db.execute(query.with_for_update() if lock else query).first()
    if not row:
        raise HTTPException(404, "Agent unavailable")
    return row


def details(db, row):
    scopes = db.execute(select(p.c.resource_id, p.c.tool, p.c.action)
                        .where(p.c.agent_id == row.id)).mappings().all()
    return {"id": row.id, "name": row.name, "status": row.status,
            "role": row.role, "permissions": scopes}


def save(db, owner, body, aid=None):
    check_labels(db, owner, body.name)
    values = body.model_dump(exclude={"permissions"})
    if aid:
        find(db, owner, aid, True)
        db.execute(a.update().where(a.c.id == aid).values(**values, generation=a.c.generation+1))
        db.execute(p.delete().where(p.c.agent_id == aid))
        kind = "agent_updated"
    else:
        aid = db.scalar(a.insert().values(owner_id=owner, **values).returning(a.c.id))
        kind = "agent_created"
    ids = {item.resource_id for item in body.permissions}
    if ids != set(db.scalars(select(r.c.id).where(r.c.owner_id == owner, r.c.id.in_(ids)))):
        raise HTTPException(403, "Resource unavailable")
    seen = set()
    for item in body.permissions:
        key = (item.resource_id, item.tool, item.action)
        if (key in seen or item.action not in TOOLS.get(item.tool, set())
                or (body.role == "reader" and item.action != "read")):
            raise HTTPException(422, "Invalid permission")
        seen.add(key)
        db.execute(p.insert().values(owner_id=owner, agent_id=aid, **item.model_dump()))
    event(db, owner, kind + "_" + body.status, aid)
    result = details(db, find(db, owner, aid))
    db.commit()
    return result


@router.post("/agents", status_code=201)
def create(body: Agent, db: DB, principal=Depends(user)):
    return save(db, principal.id, body)


@router.get("/agents")
def listing(db: DB, principal=Depends(user)):
    return db.execute(select(a.c.id, a.c.name, a.c.role, a.c.status, a.c.created_at)
        .where(a.c.owner_id == principal.id, a.c.deleted_at.is_(None))).mappings().all()


@router.get("/agents/{agent_id}")
def get(agent_id: UUID, db: DB, principal=Depends(user)):
    return details(db, find(db, principal.id, agent_id))


@router.put("/agents/{agent_id}")
def update(agent_id: UUID, body: Agent, db: DB, principal=Depends(user)):
    return save(db, principal.id, body, agent_id)


@router.delete("/agents/{agent_id}", status_code=204)
def remove(agent_id: UUID, db: DB, principal=Depends(user)):
    find(db, principal.id, agent_id, True)
    db.execute(p.delete().where(p.c.agent_id == agent_id))
    db.execute(a.update().where(a.c.id == agent_id).values(
        deleted_at=func.now(), status="inactive", generation=a.c.generation+1))
    event(db, principal.id, "agent_deleted", agent_id)
    db.commit()


@router.post("/agents/{agent_id}/token")
def issue(agent_id: UUID, request: Request, db: DB, principal=Depends(user)):
    row = find(db, principal.id, agent_id, True)
    if row.status != "active":
        raise HTTPException(403, "Agent unavailable")
    result = token(request, principal.id, principal.sid, row)
    event(db, principal.id, "agent_token_issued", agent_id)
    db.commit()
    return result


@router.get("/worker/identity")
def identity(db: DB, agent=Depends(worker)):
    result = details(db, agent)
    event(db, agent.owner_id, "agent_verified", agent.id)
    db.commit()
    return result


@router.get("/agents/{agent_id}/activity")
def activity(agent_id: UUID, db: DB, principal=Depends(user)):
    find(db, principal.id, agent_id)
    e = security_events.c
    return db.execute(select(e.created_at, e.kind).where(
        e.owner_id == principal.id, e.agent_id == agent_id)
        .order_by(e.created_at.desc()).limit(100)).mappings().all()

