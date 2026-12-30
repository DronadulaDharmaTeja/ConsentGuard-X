import hashlib
import time
from typing import Annotated
from uuid import UUID, uuid4

import jwt
from fastapi import Depends, HTTPException, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..database import session_for
from ..models import agents, security_events, sessions, users
from ..services.audit import append

DB = Annotated[Session, Depends(session_for)]
Bearer = Annotated[HTTPAuthorizationCredentials, Depends(HTTPBearer())]
ISSUER = "consentguard-x"


def event(db, owner, kind, agent=None, severity="info", *, operation_id=None, details=None):
    record = db.execute(security_events.insert().values(
        owner_id=owner, agent_id=agent, kind=kind, severity=severity,
        operation_id=operation_id, correlation_id=operation_id or uuid4(), details=details or {}
    ).returning(security_events)).mappings().one()
    append(db, record, db.info["settings"])


def limit(request, category, value, maximum):
    key = f"cg:limit:{category}:" + hashlib.sha256(value.encode()).hexdigest()
    pipe = request.app.state.redis.pipeline()
    count, _, ttl = pipe.incr(key).expire(key, 60, nx=True).ttl(key).execute()
    if count > maximum:
        raise HTTPException(429, "Rate limit reached. Try again shortly.",
                            headers={"Retry-After": str(max(1, ttl))})


# Fixed one-minute windows. All sessions of an account share these budgets.
DATA_LIMITS = {
    "/api/audit/export.xlsx": ("audit-export", 3),
    "/api/audit/verify": ("audit-verify", 6),
    "/api/audit/reports": ("audit-report", 20),
    "/api/audit/logs": ("history", 60),
    "/api/security/events": ("history", 60),
    "/api/security/alerts": ("history", 60),
    "/api/security/stream": ("stream", 8),
    "/api/runtime/plan": ("planner", 12),
}


def token(request, owner, sid, agent=None):
    now = int(time.time())
    lifetime = 120 if agent else 600
    claims = dict(iss=ISSUER, sub=str(owner), sid=str(sid), iat=now, exp=now+lifetime,
                  aud="worker" if agent else "console", jti=str(uuid4()))
    if agent:
        claims.update(agent=str(agent.id), generation=agent.generation)
    return {"access_token": jwt.encode(claims, request.app.state.key, algorithm="HS256"),
            "token_type": "bearer", "expires_in": lifetime}


def authenticate(request, auth, db, audience):
    try:
        claims = jwt.decode(auth.credentials, request.app.state.key, algorithms=["HS256"],
                            issuer=ISSUER, audience=audience,
                            options={"require": ["exp", "iat", "sub", "sid", "jti"]})
        owner, sid = UUID(claims["sub"]), UUID(claims["sid"])
    except (jwt.InvalidTokenError, ValueError, TypeError):
        raise HTTPException(401, "Invalid credentials") from None
    # Charge once per request, including when the planner rechecks a worker.
    if not getattr(request.state, "budget_checked", False):
        limit(request, audience, str(owner), 180)
        budget = DATA_LIMITS.get(request.scope["route"].path)
        if budget:
            limit(request, budget[0], str(owner), budget[1])
        request.state.budget_checked = True
    principal = db.execute(select(users.c.id, users.c.role, sessions.c.id.label("sid"))
        .join(sessions, sessions.c.owner_id == users.c.id).where(
            users.c.id == owner, sessions.c.id == sid, sessions.c.revoked_at.is_(None),
            sessions.c.expires_at > func.clock_timestamp()).with_for_update(of=sessions)).first()
    if not principal:
        raise HTTPException(401, "Session unavailable")
    request.state.token_expiry = claims["exp"]
    return principal, claims


def user(request: Request, auth: Bearer, db: DB):
    return authenticate(request, auth, db, "console")[0]


def admin(principal=Depends(user)):
    if principal.role != "admin":
        raise HTTPException(403, "Administrator required")
    return principal


def worker(request: Request, auth: Bearer, db: DB):
    principal, claims = authenticate(request, auth, db, "worker")
    request.state.session_id = principal.sid
    row = db.execute(select(agents).where(
        agents.c.owner_id == principal.id, agents.c.id == UUID(claims["agent"]),
        agents.c.generation == claims["generation"], agents.c.status == "active",
        agents.c.deleted_at.is_(None)).with_for_update(read=True)).first()
    if not row:
        raise HTTPException(401, "Agent unavailable")
    return row

