from typing import Literal
from uuid import uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from .consents import record_request
from ..browser.destinations import Blocked, parse, validate
from ..browser.interception import Payload, prepare
from ..gateway.consent import WebRequest, WebOperation, execute, snapshot
from ..models import websites
from ..security.identity import DB, event, user, worker

router = APIRouter(prefix="/api/web", tags=["Website gateway"])


class Rule(BaseModel):
    model_config = ConfigDict(extra="forbid")
    host: str = Field(min_length=3, max_length=253)
    rule: Literal["allow", "deny"]


class Target(BaseModel):
    model_config = ConfigDict(extra="forbid")
    url: str = Field(min_length=1, max_length=256)


class Submission(Target):
    action: Literal["submit", "upload"]
    payload: Payload


@router.get("/rules")
def rules(db: DB, principal=Depends(user)):
    return db.execute(select(websites.c.host, websites.c.rule).where(
        websites.c.owner_id == principal.id)).mappings().all()


@router.put("/rules")
def set_rule(body: Rule, request: Request, db: DB, principal=Depends(user)):
    try:
        host = parse("https://" + body.host + "/").hostname
        if host != body.host or not any(url.startswith("https://" + host + "/")
                                        for url in request.app.state.settings.web_endpoints):
            raise Blocked()
    except Blocked:
        raise HTTPException(422, "Unknown deployment host") from None
    # Rotate the row identity so removing a denial never revives old consent.
    db.execute(insert(websites).values(owner_id=principal.id, host=host, rule=body.rule)
        .on_conflict_do_update(index_elements=["owner_id", "host"],
            set_={"id": uuid4(), "rule": body.rule}))
    event(db, principal.id, "website_rule_" + body.rule)
    db.commit()
    return body


def preview(body, request, db, owner):
    settings = request.app.state.settings
    try:
        validate(db, owner, body.url, settings.web_endpoints)
        if isinstance(body, Submission):
            prepare(db, owner, body.action, body.payload, settings.jwt_secret.get_secret_value())
        reason = "consent_required"
    except Blocked as exc:
        reason = str(exc)
    event(db, owner, "web_preview_" + reason)
    db.commit()
    return {"authorized": False, "eligible": reason == "consent_required", "reason": reason}


@router.post("/validate-url")
def validate_url(body: Target, request: Request, db: DB, principal=Depends(user)):
    return preview(body, request, db, principal.id)


@router.post("/inspect-submission")
def inspect_submission(body: Submission, request: Request, db: DB, principal=Depends(user)):
    return preview(body, request, db, principal.id)


@router.post("/access-request", status_code=201)
def access(body: WebRequest, request: Request, db: DB, agent=Depends(worker)):
    data = snapshot(db, agent, request.state.session_id, body, settings=request.app.state.settings)
    return record_request(db, agent, body, data)


@router.post("/execute")
def run(body: WebOperation, request: Request, db: DB, agent=Depends(worker)):
    return execute(db, agent, request.state.session_id, body, request.state.token_expiry,
                   settings=request.app.state.settings)

