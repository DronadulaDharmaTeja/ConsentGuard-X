"""Select capabilities from live scope and reconstruct operations from server records."""
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select

from ..browser.interception import Payload
from ..gateway.consent import Context, Operation, WebRequest, WebOperation, deny, execute
from ..gateway.consent import ProtectedRequest, ProtectedOperation
from ..services.protected import Data
from ..models import (agent_permissions as p, approval_requests as q, tasks,
                      memory_records as memory, agent_communications as messages)
from sqlalchemy import func
from ..privacy.policy import check_labels

TOOLS = {"read": "documents", "visit": "browser", "submit": "browser", "upload": "browser",
         "store": "memory", "retrieve": "memory", "send": "messages", "receive": "messages"}


class Plan(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: UUID
    resource_id: UUID
    data: Data | None = None
    recipient_id: UUID | None = None
    destination: str | None = Field(default=None, max_length=256, pattern=r"^https://[a-zA-Z0-9./_-]+$")
    payload: Payload = Field(default_factory=Payload)


class Resume(BaseModel):
    model_config = ConfigDict(extra="forbid")
    consent_id: UUID
    data: Data | None = None
    idempotency_key: UUID
    payload: Payload = Field(default_factory=Payload)


def choices(db, agent, sid, body):
    purpose = db.scalar(select(tasks.c.purpose).where(
        tasks.c.owner_id == agent.owner_id, tasks.c.session_id == sid,
        tasks.c.agent_id == agent.id, tasks.c.id == body.task_id,
        tasks.c.completed_at.is_(None)))
    if not purpose:
        deny(db, agent, "task")
    check_labels(db, agent.owner_id, purpose)
    rows = db.execute(select(p.c.action, p.c.tool).where(
        p.c.owner_id == agent.owner_id, p.c.agent_id == agent.id,
        p.c.resource_id == body.resource_id))
    possible = set()
    if body.data is not None:
        if body.destination or body.payload != Payload():
            deny(db, agent, "mixed_input")
        if body.data.record_id is not None and not body.recipient_id:
            for table, action, identity in [(memory, "retrieve", memory.c.agent_id),
                                             (messages, "receive", messages.c.recipient_id)]:
                if db.scalar(select(table.c.id).where(table.c.owner_id == agent.owner_id,
                        table.c.id == body.data.record_id, table.c.resource_id == body.resource_id,
                        identity == agent.id, table.c.expires_at > func.clock_timestamp())):
                    possible.add(action)
        elif body.data.text is not None:
            possible.add("send" if body.recipient_id else "store")
    elif body.recipient_id:
        deny(db, agent, "missing_message")
    elif body.payload == Payload():
        possible.add("read")
        if body.destination:
            possible.add("visit")
    elif body.destination:
        possible.add("upload" if body.payload.format == "text" else "submit")
    options = sorted(action for action, tool in rows if action in possible and TOOLS.get(action) == tool)
    if not options:
        deny(db, agent, "scope")
    return purpose, options


def context(body, purpose, action):
    values = dict(task_id=body.task_id, resource_id=body.resource_id, purpose=purpose,
                  tool=TOOLS[action], action=action)
    if action == "read":
        return Context(**values, destination="local")
    if body.data is not None:
        return ProtectedRequest(**values, destination=str(body.recipient_id or "local"), data=body.data)
    return WebRequest(**values, destination=body.destination, payload=body.payload)


def resume(db, agent, request, body):
    sid = request.state.session_id
    record = db.execute(select(q).join(tasks, tasks.c.id == q.c.task_id).where(
        q.c.id == body.consent_id, q.c.owner_id == agent.owner_id, tasks.c.agent_id == agent.id,
        tasks.c.session_id == sid, tasks.c.completed_at.is_(None))).first()
    if not record or record.status != "approved":
        deny(db, agent, "not_approved")
    args = dict(record.snapshot["context"], consent_id=record.id,
                idempotency_key=body.idempotency_key)
    if body.data is not None:
        if record.tool not in {"memory", "messages"} or body.payload != Payload():
            deny(db, agent, "mixed_input")
        return execute(db, agent, sid, ProtectedOperation(**args, data=body.data),
                       request.state.token_expiry, settings=request.app.state.settings)
    if record.tool == "documents" and record.action == "read" and body.payload == Payload():
        return execute(db, agent, sid, Operation(**args), request.state.token_expiry)
    if record.tool == "browser" and record.action in {"visit", "submit", "upload"}:
        return execute(db, agent, sid, WebOperation(**args, payload=body.payload),
                       request.state.token_expiry, settings=request.app.state.settings)
    deny(db, agent, "unsupported_adapter")

