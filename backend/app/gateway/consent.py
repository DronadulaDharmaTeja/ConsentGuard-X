"""Consent checks for versioned resources. Never return a reusable capability."""
from datetime import timedelta
import hashlib
import json
from uuid import UUID

from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict, Field, SecretStr
from ..services import protected
from sqlalchemy import case, func, select

from ..models import (agent_permissions as p, agents, approval_requests as q,
                      consent_records as g, operations, resources, sessions, tasks)
from ..security.identity import event
from ..privacy.policy import check_labels
from ..browser.destinations import Blocked, validate
from ..browser.interception import Payload, prepare
from ..browser.proxy import dispatch
from ..privacy.policy import policy
from . import risk
from ..models import risk_assessments


class Context(BaseModel):
    model_config = ConfigDict(extra="forbid")
    task_id: UUID
    resource_id: UUID
    purpose: str = Field(min_length=1, max_length=200)
    tool: str = Field(pattern="^[a-z]{1,32}$")
    action: str = Field(pattern="^[a-z]{1,32}$")
    destination: str = Field(min_length=1, max_length=256, pattern=r"^[A-Za-z0-9./:_-]+$")


class Operation(Context):
    consent_id: UUID
    idempotency_key: UUID


class WebRequest(Context):
    payload: Payload = Field(default_factory=Payload)


class WebOperation(WebRequest):
    consent_id: UUID
    idempotency_key: UUID


class ProtectedRequest(Context):
    data: protected.Data


class ProtectedOperation(ProtectedRequest):
    consent_id: UUID
    idempotency_key: UUID


class Limits(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    duration_seconds: int = Field(default=300, ge=1, le=3600)
    max_uses: int = Field(default=1, ge=1, le=100)
    confirmed_payload: Payload | None = None
    confirmed_text: SecretStr | None = Field(default=None, min_length=1, max_length=12000)


def deny(db, agent, reason):
    report = risk.denial(db, agent.owner_id, reason)
    context = db.info.get("risk_context", {}).get("context", {})
    details = {"risk": report}
    if context.get("tool") in {"browser", "documents", "messages", "memory"}:
        details["tool"] = context["tool"]
    if context.get("action") in {"read", "store", "retrieve", "send", "receive", "visit", "submit", "upload"}:
        details["action"] = context["action"]
    event(db, agent.owner_id, "consent_denied_" + reason, agent.id,
          "critical" if report["band"] == "critical" else "warning", details=details)
    db.commit()
    raise HTTPException(403, "Operation denied")


def digest(snapshot):
    return hashlib.sha256(json.dumps(snapshot, sort_keys=True, separators=(",", ":")).encode()).hexdigest()


def snapshot(db, agent, sid, context, *, settings=None, approved_web=None, transport=None):
    db.info["risk_context"] = {"context":{"tool":context.tool, "action":context.action}}
    task = db.execute(select(tasks).where(
        tasks.c.id == context.task_id, tasks.c.owner_id == agent.owner_id,
        tasks.c.session_id == sid, tasks.c.agent_id == agent.id,
        tasks.c.completed_at.is_(None)).with_for_update()).first()
    if not task:
        deny(db, agent, "task")
    if task.purpose != context.purpose:
        deny(db, agent, "purpose")
    resource = db.execute(select(resources).where(
        resources.c.owner_id == agent.owner_id, resources.c.id == context.resource_id
    ).with_for_update(read=True)).first()
    permission = db.scalar(select(p.c.id).where(
        p.c.owner_id == agent.owner_id, p.c.agent_id == agent.id,
        p.c.resource_id == context.resource_id, p.c.action == context.action,
        p.c.tool == context.tool).with_for_update(read=True))
    if not permission or not resource or agent.status != "active" or agent.deleted_at:
        deny(db, agent, "scope")
    db.info["risk_context"]["sensitivity"] = resource.classification
    if isinstance(context, ProtectedRequest) and settings is not None:
        if context.tool not in protected.ACTIONS:
            deny(db, agent, "unsupported_adapter")
    elif context.tool == "browser" and settings is not None:
        if resource.classification != "public" and context.action != "visit":
            deny(db, agent, "private_resource")
    elif settings is not None or (context.tool, context.action, context.destination) != ("documents", "read", "local"):
        deny(db, agent, "unsupported_adapter")
    privacy_version = check_labels(db, agent.owner_id, agent.name, resource.name, task.purpose)
    result = dict(privacy_version=privacy_version,
                context=context.model_dump(mode="json", include=set(Context.model_fields)),
                owner=str(agent.owner_id), agent=str(agent.id), agent_name=agent.name,
                generation=agent.generation, session=str(sid), version=resource.version,
                sensitivity=resource.classification, name=resource.name,
                fields=["name", "version", "classification"], policy="metadata-read-v1")
    if isinstance(context, ProtectedRequest):
        try:
            details = protected.describe(db, agent, sid, context, settings, resource.classification)
        except protected.Refused as exc:
            deny(db, agent, str(exc))
        result.update(protected=details, sensitivity=details["classification"],
                      fields=["text"], policy="protected-text-v1")
    elif settings is not None:
        try:
            rule, ip = validate(db, agent.owner_id, context.destination, settings.web_endpoints)
            if approved_web is None:
                prepared = prepare(db, agent.owner_id, context.action, context.payload,
                                   settings.jwt_secret.get_secret_value())
                descriptor = prepared.descriptor
                if transport is not None:
                    transport.update(prepared=prepared, ip=ip, prefs=policy(db, agent.owner_id)[1])
            else:
                descriptor = approved_web["payload"]
            result.update(web={"rule": rule, "payload": descriptor},
                          fields=descriptor["fields"], policy="web-v1")
        except Blocked as exc:
            deny(db, agent, str(exc))
    db.info["risk_context"] = result
    policy_id, rules = risk.current(db, agent.owner_id)
    result["risk"] = {"policy_id":policy_id, **risk.assess(result, rules)}
    if result["risk"]["requirement"] == "deny":
        deny(db, agent, "risk_policy")
    return result


def session_deadline(db, sid):
    return db.scalar(select(sessions.c.expires_at).where(
        sessions.c.id == sid, sessions.c.revoked_at.is_(None)))


def decide(db, principal, cid, decision, limits, token_expiry, settings=None):
    # Same session lock as execution for approval. Revocation can also originate
    # in another owner session, and takes the request lock before the grant.
    row = db.execute(select(q).where(q.c.owner_id == principal.id,
        q.c.id == cid).with_for_update()).first()
    if not row:
        raise HTTPException(404, "Request unavailable")
    agent_id = UUID(row.snapshot["agent"])
    if decision == "revoked":
        changed = db.scalar(g.update().where(g.c.request_id == cid,
            g.c.status == "approved", g.c.expires_at > func.clock_timestamp())
            .values(status="revoked", revoked_at=func.clock_timestamp()).returning(g.c.id))
        if not changed:
            raise HTTPException(409, "No active grant")
    else:
        if row.status != "pending":
            raise HTTPException(409, "Already decided")
        if decision == "approved":
            if row.snapshot["session"] != str(principal.sid):
                raise HTTPException(403, "Original session required")
            agent = db.execute(select(agents).where(agents.c.id == agent_id,
                agents.c.owner_id == principal.id).with_for_update(read=True)).one()
            web = row.snapshot.get("web")
            private = row.snapshot.get("protected")
            if limits.confirmed_text is not None and not (private and row.action in protected.WRITES):
                raise HTTPException(422, "Unexpected text confirmation")
            if web and web["payload"]["method"] == "POST":
                # The owner must know the actual public values, not just field names.
                if not limits.confirmed_payload:
                    raise HTTPException(422, "Confirm the exact submitted payload")
                try:
                    confirmed = prepare(db, principal.id, row.action, limits.confirmed_payload,
                                        settings.jwt_secret.get_secret_value())
                except Blocked as exc:
                    deny(db, agent, str(exc))
                if confirmed.descriptor != web["payload"]:
                    deny(db, agent, "confirmation_mismatch")
            elif limits.confirmed_payload is not None:
                raise HTTPException(422, "Unexpected confirmation payload")
            if private:
                if row.action in protected.WRITES and not limits.confirmed_text:
                    raise HTTPException(422, "Confirm exact text")
                data = protected.Data(text=limits.confirmed_text, record_id=private.get("record_id"),
                                      retention_seconds=private.get("retention_seconds"))
                context = ProtectedRequest(**row.snapshot["context"], data=data)
            else:
                context = Context(**row.snapshot["context"])
            current = snapshot(db, agent, principal.sid, context,
                               settings=settings if web or private else None, approved_web=web)
            if current != row.snapshot or digest(current) != row.context_digest:
                deny(db, agent, "stale")
            if limits.max_uses > current["risk"]["max_uses"] or (
                    current["risk"]["band"] == "high" and limits.duration_seconds > 300):
                deny(db, agent, "risk_limits")
            deadline = session_deadline(db, principal.sid)
            now = db.scalar(select(func.clock_timestamp()))
            if not deadline or deadline <= now or now.timestamp() >= token_expiry:
                deny(db, agent, "expired")
            db.execute(g.insert().values(owner_id=principal.id, request_id=cid,
                created_at=now, status="approved", max_uses=limits.max_uses,
                expires_at=min(deadline, now + timedelta(seconds=limits.duration_seconds))))
        db.execute(q.update().where(q.c.id == cid).values(status=decision))
    event(db, principal.id, "consent_" + decision, agent_id,
          details={"request_id":str(cid), "risk":row.snapshot.get("risk")})
    db.commit()
    return {"id": cid, "status": decision}


def execute(db, agent, sid, body, token_expiry, settings=None):
    transport = {}
    current = snapshot(db, agent, sid, body, settings=settings, transport=transport)
    row = db.execute(select(q).where(q.c.id == body.consent_id,
        q.c.owner_id == agent.owner_id, q.c.status == "approved").with_for_update()).first()
    if not row or row.snapshot != current or row.context_digest != digest(current):
        deny(db, agent, "context")
    key = str(body.idempotency_key)
    if db.scalar(select(operations.c.id).where(operations.c.agent_id == agent.id,
                                               operations.c.idempotency_key == key)):
        raise HTTPException(409, "Duplicate operation")
    grant = db.scalar(select(g.c.id).where(g.c.request_id == row.id).with_for_update())
    deadline = session_deadline(db, sid)
    if not grant or not deadline:
        deny(db, agent, "missing")
    # Test the wall clock in the consuming statement after all lock waits.
    changed = db.scalar(g.update().where(
        g.c.id == grant, g.c.owner_id == agent.owner_id, g.c.status == "approved",
        g.c.max_uses <= current["risk"]["max_uses"],
        g.c.expires_at <= g.c.created_at + timedelta(
            seconds=300 if current["risk"]["band"] == "high" else 3600),
        g.c.revoked_at.is_(None), g.c.uses < g.c.max_uses,
        g.c.expires_at > func.clock_timestamp(), func.clock_timestamp() < deadline,
        func.clock_timestamp() < func.to_timestamp(token_expiry))
        .values(uses=g.c.uses+1, status=case((g.c.uses+1 == g.c.max_uses, "exhausted"),
                                          else_="approved")).returning(g.c.id))
    if not changed:
        deny(db, agent, "invalid_grant")
    outcome = "dispatching" if transport else "metadata_read"
    if "protected" in current:
        outcome = body.tool + "_" + body.action
    operation_id = db.scalar(operations.insert().values(owner_id=agent.owner_id,
        agent_id=agent.id, request_id=row.id, consent_id=grant, idempotency_key=key,
        outcome=outcome).returning(operations.c.id))
    report = current["risk"]
    db.execute(risk_assessments.insert().values(owner_id=agent.owner_id,
        operation_id=operation_id, policy_id=UUID(report["policy_id"]),
        score=report["score"], factors=report["factors"]))
    details = {"request_id": str(row.id), "risk": report, "action":body.action, "tool":body.tool}
    severity = "warning" if report["band"] == "high" else "info"
    if "protected" in current:
        result = protected.perform(db, agent, sid, body, current["protected"], operation_id, settings)
        event(db, agent.owner_id, outcome, agent.id, severity, operation_id=operation_id, details=details)
        db.commit()
        return {"operation_id": operation_id, "classification": current["sensitivity"], **result}
    event(db, agent.owner_id, "web_dispatch" if transport else "authorized_metadata_read",
          agent.id, severity, operation_id=operation_id, details=details)
    db.commit()
    if transport:
        try:
            result = dispatch(db, agent.owner_id, body.destination,
                              endpoints=settings.web_endpoints, **transport)
            outcome = "web_completed"
        except Blocked as exc:
            outcome = "web_blocked_" + str(exc)
        except Exception:
            outcome = "web_outcome_unknown"
        db.execute(operations.update().where(operations.c.id == operation_id).values(outcome=outcome))
        event(db, agent.owner_id, outcome, agent.id, "info" if outcome == "web_completed" else "warning",
              operation_id=operation_id)
        db.commit()
        if outcome != "web_completed":
            raise HTTPException(502 if outcome == "web_outcome_unknown" else 403,
                                "Gateway withheld response. Do not retry automatically.")
        return {"operation_id": operation_id, **result}
    return {"operation_id": operation_id, "name": current["name"],
            "version": current["version"], "classification": current["sensitivity"]}

