"""Restricted text storage and the same-owner message broker."""
from datetime import timedelta
from uuid import UUID, uuid4

from cryptography.exceptions import InvalidTag
from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from sqlalchemy import func, select

from ..models import (agents, agent_permissions as permissions, memory_records as memories,
                      agent_communications as messages)
from ..privacy.analyzer import inspect
from ..privacy.policy import policy
from ..security.encryption import seal, unseal, fingerprint
from ..security.identity import event

ACTIONS = {"memory": {"store", "retrieve"}, "messages": {"send", "receive"}}
WRITES = {"store", "send"}


class Data(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: SecretStr | None = Field(default=None, min_length=1, max_length=12000)
    record_id: UUID | None = None
    retention_seconds: int | None = Field(default=None, ge=1, le=604800, strict=True)


class Refused(Exception):
    pass


def screen(db, owner, text):
    if not text.strip() or "\0" in text:
        raise Refused("invalid_text")
    _, prefs = policy(db, owner)
    report = inspect(text, **prefs.model_dump())
    if report["signals"]:
        raise Refused("instruction")
    if report["classification"] == "restricted":
        raise Refused("secret")
    return report["classification"]


def recipient(db, agent, context):
    try:
        rid = UUID(context.destination)
    except ValueError:
        raise Refused("recipient") from None
    if rid == agent.id or str(rid) != context.destination:
        raise Refused("recipient")
    target = db.execute(select(agents).where(
        agents.c.id == rid, agents.c.owner_id == agent.owner_id,
        agents.c.status == "active", agents.c.deleted_at.is_(None)
    ).with_for_update(read=True)).first()
    if not target or not db.scalar(select(permissions.c.id).where(
        permissions.c.owner_id == agent.owner_id, permissions.c.agent_id == rid,
        permissions.c.resource_id == context.resource_id, permissions.c.tool == "messages",
        permissions.c.action == "receive").with_for_update(read=True)):
        raise Refused("recipient")
    return target


def lookup(db, agent, context):
    table = memories if context.tool == "memory" else messages
    where = [table.c.id == context.data.record_id, table.c.owner_id == agent.owner_id,
             table.c.resource_id == context.resource_id, table.c.expires_at > func.clock_timestamp()]
    if table is memories:
        where.append(table.c.agent_id == agent.id)
    else:
        where.extend([table.c.recipient_id == agent.id, table.c.recipient_generation == agent.generation])
    result = db.execute(select(table).where(*where).with_for_update()).mappings().first()
    if not result:
        raise Refused("record_unavailable")
    return result


def describe(db, agent, sid, context, settings, resource_class):
    data = context.data
    if context.action not in ACTIONS.get(context.tool, set()):
        raise Refused("unsupported_adapter")
    if context.action != "send" and context.destination != "local":
        raise Refused("destination")
    if context.action in WRITES:
        if not data.text or data.record_id or not data.retention_seconds:
            raise Refused("invalid_write")
        text = data.text.get_secret_value()
        detected = screen(db, agent.owner_id, text)
        level = "confidential" if "confidential" in (resource_class, detected) else (
            "personal" if detected == "personal" else "private")
        desc = dict(classification=level, detected=detected, retention_seconds=data.retention_seconds,
                    fingerprint=fingerprint(settings, agent.owner_id, text), bytes=len(text.encode()))
        if context.action == "send":
            target = recipient(db, agent, context)
            desc.update(recipient_generation=target.generation, recipient_name=target.name)
        return desc
    if not data.record_id or data.text is not None or data.retention_seconds is not None:
        raise Refused("invalid_read")
    record = lookup(db, agent, context)
    return dict(classification=record["classification"], record_id=str(record["id"]),
                source_agent=str(record["agent_id"]), cross_session=record["session_id"] != sid)


def perform(db, agent, sid, context, desc, operation_id, settings):
    """Called after conditional grant consumption, before transaction commit."""
    table = memories if context.tool == "memory" else messages
    if context.action in WRITES:
        now = db.scalar(select(func.clock_timestamp()))
        row = dict(id=uuid4(), owner_id=agent.owner_id, agent_id=agent.id, session_id=sid,
                   operation_id=operation_id, resource_id=context.resource_id, key_version=1,
                   classification=desc["classification"],
                   expires_at=now + timedelta(seconds=desc["retention_seconds"]))
        if table is messages:
            row.update(recipient_id=UUID(context.destination),
                       recipient_generation=desc["recipient_generation"])
        seal(settings, table.name, row, context.data.text.get_secret_value())
        db.execute(table.insert().values(**row))
        return {"record_id": row["id"], "expires_at": row["expires_at"]}
    try:
        record = lookup(db, agent, context)
        text = unseal(settings, table.name, record)
        screen(db, agent.owner_id, text)
        if db.scalar(select(func.clock_timestamp())) >= record["expires_at"]:
            raise Refused("expired")
    except (InvalidTag, ValueError, Refused):
        db.rollback()
        event(db, agent.owner_id, "protected_read_blocked", agent.id, "warning")
        db.commit()
        raise HTTPException(403, "Protected record unavailable") from None
    if desc["cross_session"]:
        event(db, agent.owner_id, "cross_session_read", agent.id, operation_id=operation_id)
    return {"record_id": record["id"], "untrusted_text": text}


def purge(db):
    for table in (memories, messages):
        db.execute(table.delete().where(table.c.expires_at <= func.clock_timestamp()))

