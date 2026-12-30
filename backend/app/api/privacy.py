from typing import Annotated, Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel, ConfigDict, Field, HttpUrl

from ..models import security_policies
from ..privacy.analyzer import inspect
from ..privacy.policy import Preferences, policy
from ..privacy.redaction import render
from ..security.identity import DB, event, user
from ..gateway.risk import current

router = APIRouter(prefix="/api/privacy", tags=["Privacy"])


class Sample(BaseModel):
    model_config = ConfigDict(extra="forbid")
    text: str = Field(min_length=1, max_length=12000)


class Mask(Sample):
    mode: Literal["mask", "redact"] = "mask"


class Transmission(Sample):
    destination: HttpUrl


Label = Annotated[str, Field(pattern=r"^[a-z][a-z0-9_]{0,31}$")]


class Form(BaseModel):
    model_config = ConfigDict(extra="forbid")
    fields: dict[Label, Annotated[str, Field(max_length=1000)]] = Field(min_length=1, max_length=12)
    keep: set[Label] = Field(default_factory=set, max_length=12)


@router.get("/policy")
def settings(db: DB, principal=Depends(user)):
    version, prefs = policy(db, principal.id)
    return {"version": version, **prefs.model_dump()}


@router.put("/policy")
def update(body: Preferences, db: DB, principal=Depends(user)):
    version, _ = policy(db, principal.id, writing=True)
    _, rules = current(db, principal.id)
    db.execute(security_policies.insert().values(owner_id=principal.id,
        version=version+1, rules={"privacy": body.model_dump(), "risk":rules.model_dump()}))
    event(db, principal.id, "privacy_policy_updated")
    db.commit()
    return {"version": version+1, **body.model_dump()}


def scan(db, owner, text):
    version, prefs = policy(db, owner)
    report = inspect(text, **prefs.model_dump())
    if report["findings"]:
        event(db, owner, "privacy_" + report["classification"], severity="warning")
    if report["signals"]:
        event(db, owner, "prompt_injection_signal", severity="warning")
    return {"policy_version": version, **report}


@router.post("/analyze")
def analyze(body: Sample, db: DB, principal=Depends(user)):
    report = scan(db, principal.id, body.text)
    db.commit()
    return report


@router.post("/mask")
def mask(body: Mask, db: DB, principal=Depends(user)):
    report = scan(db, principal.id, body.text)
    result = render(body.text, report, redact=body.mode == "redact")
    db.commit()
    return {**report, "text": result}


@router.post("/inspect-transmission")
def transmission(body: Transmission, db: DB, principal=Depends(user)):
    """Advisory only. No DNS, HTTP, consent issuance or outbound transmission."""
    report = scan(db, principal.id, body.text)
    if body.destination.scheme != "https" or body.destination.username or body.destination.password:
        reason = "invalid_destination"
    elif report["signals"] or report["classification"] in {"restricted", "confidential"}:
        reason = "blocked_content"
    elif report["findings"]:
        reason = "minimize_and_reinspect"
    else:
        reason = "gateway_authorization_required"
    event(db, principal.id, "inspection_" + reason)
    db.commit()
    return {**report, "authorized": False, "reason": reason}


@router.post("/minimize")
def minimize(body: Form, db: DB, principal=Depends(user)):
    """Local preview only. Omit all fields unless explicitly selected."""
    preview = {}
    for name, value in body.fields.items():
        if name not in body.keep or not value.strip():
            continue
        report = scan(db, principal.id, value)
        if report["signals"] or report["classification"] in {"restricted", "confidential"}:
            continue
        preview[name] = render(value, report)
    db.commit()
    return {"fields": preview, "omitted": len(body.fields) - len(preview), "authorized": False}

