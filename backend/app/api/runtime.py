from fastapi import APIRouter, Depends, HTTPException, Request

from .consents import record_request
from ..gateway.consent import ProtectedRequest, WebRequest, deny, snapshot
from ..runtime import llama, tools
from ..security.identity import Bearer, DB, event, user, worker

router = APIRouter(prefix="/api/runtime", tags=["Local agent"])


@router.get("/status")
def status(request: Request, principal=Depends(user)):
    if request.app.state.settings.cg_direct_only:
        return {"model": "", "installed": False, "direct_only": True}
    return {"model": llama.MODEL, "installed": llama.installed()}


@router.post("/plan")
def plan(body: tools.Plan, request: Request, auth: Bearer, db: DB, agent=Depends(worker)):
    if request.app.state.settings.cg_direct_only:
        raise HTTPException(403, "AI planning is disabled. Request the exact action instead.")
    from ..runtime import graph
    purpose, options = tools.choices(db, agent, request.state.session_id, body)
    event(db, agent.owner_id, "planner_started", agent.id)
    db.commit()  # Do not hold session or agent locks during model inference.
    try:
        result = graph.plan(purpose, options)
    except llama.Unavailable:
        event(db, agent.owner_id, "planner_unavailable", agent.id, "warning")
        db.commit()
        raise HTTPException(503, "Local planner unavailable") from None
    except llama.InvalidProposal:
        deny(db, agent, "invalid_proposal")
    agent = worker(request, auth, db)
    if result["outcome"] == "stopped":
        event(db, agent.owner_id, "planner_stopped", agent.id)
        db.commit()
        return {"status": "stopped"}
    if result["outcome"] != "needs_consent" or result["action"] not in options:
        deny(db, agent, "invalid_proposal")
    proposal = tools.context(body, purpose, result["action"])
    settings = request.app.state.settings if isinstance(proposal, (WebRequest, ProtectedRequest)) else None
    data = snapshot(db, agent, request.state.session_id, proposal, settings=settings)
    event(db, agent.owner_id, "planner_proposed_" + proposal.action, agent.id)
    pending = record_request(db, agent, proposal, data)
    return {"consent_id": pending["id"], "status": pending["status"],
            "action": proposal.action, "tool": proposal.tool, "risk":pending["risk"]}


@router.post("/resume")
def resume(body: tools.Resume, request: Request, db: DB, agent=Depends(worker)):
    result = tools.resume(db, agent, request, body)
    return {"status": "completed", "result": result}

