"""Owner metadata management and consent-bound worker operations."""
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from sqlalchemy import func, select

from ..gateway.consent import ProtectedOperation, execute
from ..models import memory_records, agent_communications
from ..security.identity import DB, event, user, worker

router = APIRouter(prefix="/api", tags=["Memory and messages"])


def dispatch(tool, action, body, request, db, agent):
    if body.tool != tool or body.action != action:
        raise HTTPException(422, "Operation does not match endpoint")
    return execute(db, agent, request.state.session_id, body, request.state.token_expiry,
                   settings=request.app.state.settings)


@router.post("/memory/store")
def store(body: ProtectedOperation, request: Request, db: DB, agent=Depends(worker)):
    return dispatch("memory", "store", body, request, db, agent)


@router.post("/memory/retrieve")
def retrieve(body: ProtectedOperation, request: Request, db: DB, agent=Depends(worker)):
    return dispatch("memory", "retrieve", body, request, db, agent)


@router.post("/messages/send")
def send(body: ProtectedOperation, request: Request, db: DB, agent=Depends(worker)):
    return dispatch("messages", "send", body, request, db, agent)


@router.post("/messages/receive")
def receive(body: ProtectedOperation, request: Request, db: DB, agent=Depends(worker)):
    return dispatch("messages", "receive", body, request, db, agent)


def metadata(db, table, owner):
    c = table.c
    fields = [c.id, c.agent_id, c.resource_id, c.classification, c.created_at, c.expires_at]
    if table is agent_communications:
        fields.append(c.recipient_id)
    return db.execute(select(*fields).where(c.owner_id == owner,
        c.expires_at > func.clock_timestamp()).order_by(c.created_at.desc())).mappings().all()


@router.get("/memory")
def memories(db: DB, principal=Depends(user)):
    return metadata(db, memory_records, principal.id)


@router.get("/messages")
def messages(db: DB, principal=Depends(user)):
    return metadata(db, agent_communications, principal.id)


def remove(db, table, principal, record_id):
    aid = db.scalar(table.delete().where(table.c.owner_id == principal.id,
        table.c.id == record_id).returning(table.c.agent_id))
    if not aid:
        raise HTTPException(404, "Record unavailable")
    event(db, principal.id, table.name + "_deleted", aid)
    db.commit()


@router.delete("/memory/{memory_id}", status_code=204)
def delete_memory(memory_id: UUID, db: DB, principal=Depends(user)):
    remove(db, memory_records, principal, memory_id)


@router.delete("/messages/{message_id}", status_code=204)
def delete_message(message_id: UUID, db: DB, principal=Depends(user)):
    remove(db, agent_communications, principal, message_id)

