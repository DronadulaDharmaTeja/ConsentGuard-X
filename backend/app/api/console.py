"""Owner-scoped console bootstrap and change notifications."""
import asyncio
import json
import time

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from sqlalchemy import func, select

from ..models import audit_logs, users, sessions, approval_requests
from ..security.identity import DB, user

router = APIRouter(prefix="/api", tags=["Console"])


@router.get("/auth/me")
def profile(request: Request, db: DB, principal=Depends(user)):
    login = db.scalar(select(users.c.login).where(users.c.id == principal.id))
    return {"id": principal.id, "login": login, "role": principal.role,
            "session": principal.sid, "endpoints": request.app.state.settings.web_endpoints}


def revision(engine, owner, sid):
    with engine.connect() as conn:
        if not conn.scalar(select(sessions.c.id).where(
                sessions.c.id == sid, sessions.c.owner_id == owner,
                sessions.c.revoked_at.is_(None), sessions.c.expires_at > func.clock_timestamp())):
            return None
        head = conn.scalar(select(func.max(audit_logs.c.sequence)).where(audit_logs.c.owner_id == owner))
        pending = conn.scalar(select(func.count()).select_from(approval_requests).where(
            approval_requests.c.owner_id == owner, approval_requests.c.status == "pending"))
        return {"sequence": head or 0, "pending": pending}


@router.get("/security/stream")
def updates(request: Request, db: DB, principal=Depends(user)):
    db.commit()  # Release the auth session lock before streaming.
    async def stream():
        for _ in range(10):
            if time.time() >= request.state.token_expiry:
                return
            data = await asyncio.to_thread(revision, request.app.state.engine,
                                           principal.id, principal.sid)
            if data is None:
                return
            yield "data: " + json.dumps(data) + "\n\n"
            await asyncio.sleep(5)
    return StreamingResponse(stream(), media_type="text/event-stream",
                             headers={"X-Accel-Buffering":"no"})

