from hashlib import sha256
import logging
import secrets
from uuid import UUID, uuid4

from argon2 import PasswordHasher, Type
from argon2.exceptions import VerifyMismatchError
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator
from sqlalchemy import func, select, text
from sqlalchemy.dialects.postgresql import insert

from ..models import refresh_tokens as rt, sessions as s, users, security_events
from ..security.identity import DB, admin, event, limit, token, user

router = APIRouter(prefix="/api/auth", tags=["Authentication"])
hasher = PasswordHasher(type=Type.ID)
dummy = hasher.hash(secrets.token_urlsafe(32))
cookie = "__Host-cg-refresh"


class Credentials(BaseModel):
    model_config = ConfigDict(extra="forbid")
    login: str = Field(pattern=r"^[A-Za-z0-9][A-Za-z0-9@._+-]{2,127}$")
    password: SecretStr = Field(min_length=12, max_length=256)

    @field_validator("login")
    @classmethod
    def normalize(cls, value):
        return value.lower()


def throttle(request, login):
    limit(request, "source", request.client.host, 50)
    limit(request, "login", login, 10)


def digest(raw):
    return sha256(raw.encode()).hexdigest()


def issue(request, response, db, session, previous=None):
    raw = secrets.token_urlsafe(48)
    db.execute(rt.insert().values(owner_id=session.owner_id, session_id=session.id,
               family_id=session.id, predecessor_id=previous, digest=digest(raw),
               expires_at=session.expires_at))
    result = token(request, session.owner_id, session.id)
    db.commit()
    response.set_cookie(cookie, raw, secure=True, httponly=True, samesite="strict",
                        path="/", max_age=86400)
    return result


@router.post("/register", status_code=201)
def register(body: Credentials, request: Request, db: DB):
    throttle(request, body.login)
    uid = db.scalar(insert(users).values(login=body.login,
        password_hash=hasher.hash(body.password.get_secret_value())).on_conflict_do_nothing()
        .returning(users.c.id))
    if not uid:
        raise HTTPException(409, "Login unavailable")
    event(db, uid, "registered")
    db.commit()
    return {"id": uid, "role": "user"}


@router.post("/login")
def login(body: Credentials, request: Request, response: Response, db: DB):
    throttle(request, body.login)
    account = db.execute(select(users).where(users.c.login == body.login)).first()
    try:
        hasher.verify(account.password_hash if account else dummy, body.password.get_secret_value())
    except VerifyMismatchError:
        if account:
            event(db, account.id, "login_failed", severity="warning")
            db.commit()
        logging.getLogger("consentguard").warning('{"event":"login_failed"}')
        raise HTTPException(401, "Invalid credentials") from None
    if not account:
        raise HTTPException(401, "Invalid credentials")
    return start_session(request, response, db, account.id)


def start_session(request, response, db, owner):
    session = db.execute(s.insert().values(owner_id=owner,
        expires_at=func.now() + text("interval '1 day'")).returning(s)).one()
    event(db, owner, "login")
    return issue(request, response, db, session)


def revoke(db, owner, sid, reason):
    db.execute(s.update().where(s.c.id == sid, s.c.owner_id == owner)
               .values(revoked_at=func.clock_timestamp()))
    db.execute(rt.update().where(rt.c.session_id == sid).values(revoked_at=func.clock_timestamp()))
    event(db, owner, reason, severity="warning" if reason == "refresh_replay" else "info")
    db.commit()


@router.post("/refresh")
def refresh(request: Request, response: Response, db: DB):
    if request.headers.get("X-CG-Refresh") != "1":
        raise HTTPException(403, "Refresh header required")
    limit(request, "refresh", request.client.host, 60)
    fingerprint = digest(request.cookies.get(cookie, ""))
    sid = db.scalar(select(rt.c.session_id).where(rt.c.digest == fingerprint))
    session = db.execute(select(s).where(s.c.id == sid, s.c.revoked_at.is_(None),
        s.c.expires_at > func.clock_timestamp()).with_for_update()).first()
    if not session:
        raise HTTPException(401, "Invalid refresh")
    previous = db.execute(select(rt).where(rt.c.digest == fingerprint,
        rt.c.revoked_at.is_(None), rt.c.expires_at > func.clock_timestamp())).first()
    if not previous or previous.used_at:
        revoke(db, session.owner_id, sid, "refresh_replay")
        raise HTTPException(401, "Invalid refresh")
    db.execute(rt.update().where(rt.c.id == previous.id).values(used_at=func.clock_timestamp()))
    return issue(request, response, db, session, previous.id)


@router.post("/logout", status_code=204)
def logout(response: Response, db: DB, principal=Depends(user)):
    revoke(db, principal.id, principal.sid, "logout")
    response.delete_cookie(cookie, secure=True, httponly=True, samesite="strict")


@router.get("/sessions")
def sessions(db: DB, principal=Depends(user)):
    return db.execute(select(s.c.id, s.c.created_at, s.c.expires_at).where(
        s.c.owner_id == principal.id, s.c.revoked_at.is_(None),
        s.c.expires_at > func.now())).mappings().all()


@router.delete("/sessions/{sid}", status_code=204)
def end_session(sid: UUID, db: DB, principal=Depends(user)):
    if not db.scalar(select(s.c.id).where(s.c.id == sid, s.c.owner_id == principal.id)):
        raise HTTPException(404, "Session unavailable")
    revoke(db, principal.id, sid, "session_revoked")


@router.get("/failures")
def failures(db: DB, principal=Depends(admin)):
    e = security_events.c
    return db.execute(select(e.created_at, e.owner_id, e.kind).where(
        e.kind.in_(["login_failed", "refresh_replay"])).order_by(e.created_at.desc())
        .limit(100)).mappings().all()

