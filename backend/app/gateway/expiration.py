"""Reconcile display states. Authorization never depends on this job running."""
import asyncio
import logging

from sqlalchemy import String, cast, func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from ..models import agents as a, approval_requests as q, consent_records as g, sessions as s, tasks as t
from ..models import security_policies as policies, websites, memory_records, agent_communications
from ..services.protected import purge


def reconcile(db, owner=None):
    record_id = q.c.snapshot["protected"]["record_id"].as_string()
    memory_live = select(memory_records.c.id).where(
        memory_records.c.owner_id == q.c.owner_id, cast(memory_records.c.id, String) == record_id,
        memory_records.c.expires_at > func.clock_timestamp()).correlate(q).exists()
    message_live = select(agent_communications.c.id).where(
        agent_communications.c.owner_id == q.c.owner_id,
        cast(agent_communications.c.id, String) == record_id,
        agent_communications.c.expires_at > func.clock_timestamp()).correlate(q).exists()
    target = a.alias("target")
    recipient_live = select(target.c.id).where(
        target.c.owner_id == q.c.owner_id, cast(target.c.id, String) == q.c.destination,
        target.c.status == "active", target.c.deleted_at.is_(None),
        target.c.generation == q.c.snapshot["protected"]["recipient_generation"].as_integer()
    ).correlate(q).exists()
    rule_current = select(websites.c.id).where(
        websites.c.owner_id == q.c.owner_id, websites.c.rule == "allow",
        cast(websites.c.id, String) == q.c.snapshot["web"]["rule"].as_string()
    ).correlate(q).exists()
    version = select(func.coalesce(func.max(policies.c.version), 0)).where(
        policies.c.owner_id == q.c.owner_id).correlate(q).scalar_subquery()
    active = select(t.c.id).join(s, t.c.session_id == s.c.id).join(
        a, t.c.agent_id == a.c.id).where(
        t.c.id == q.c.task_id, t.c.completed_at.is_(None),
        s.c.revoked_at.is_(None), s.c.expires_at > func.clock_timestamp(),
        a.c.status == "active", a.c.deleted_at.is_(None),
        a.c.generation == q.c.snapshot["generation"].as_integer(),
        q.c.snapshot["privacy_version"].as_integer() == version,
        (q.c.action != "retrieve") | memory_live,
        (q.c.action != "receive") | message_live,
        (q.c.action != "send") | recipient_live,
        (q.c.tool != "browser") | rule_current).exists()
    scope = q.c.owner_id == owner if owner else True
    db.execute(q.update().where(scope, q.c.status == "pending", ~active)
               .values(status="cancelled"))
    ended = select(q.c.id).where(scope, ~active)
    db.execute(g.update().where(g.c.owner_id == owner if owner else True,
        g.c.status == "approved", (g.c.expires_at <= func.clock_timestamp()) |
        g.c.request_id.in_(ended)).values(status="expired"))


def sweep(engine):
    with Session(engine) as db, db.begin():
        purge(db)
        reconcile(db)


async def cleanup(engine):
    while True:
        await asyncio.sleep(60)
        try:
            await asyncio.to_thread(sweep, engine)
        except SQLAlchemyError:
            logging.getLogger("consentguard").warning('{"event":"consent_cleanup_failed"}')

