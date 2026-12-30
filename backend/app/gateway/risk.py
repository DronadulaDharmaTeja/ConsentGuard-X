"""Explainable, versioned rules. No score grants a permission."""
from pydantic import BaseModel, ConfigDict, Field, model_validator
from sqlalchemy import select
from ..models import security_policies as policies


class Rules(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    medium: int = Field(default=25, ge=1, le=25)
    high: int = Field(default=50, ge=2, le=50)
    critical: int = Field(default=75, ge=3, le=75)
    low_uses: int = Field(default=100, ge=1, le=100)
    medium_uses: int = Field(default=10, ge=1, le=10)

    @model_validator(mode="after")
    def ordered(self):
        if not self.medium < self.high < self.critical or self.medium_uses > self.low_uses:
            raise ValueError("Expected ordered thresholds and decreasing use limits")
        return self


def current(db, owner):
    row = db.execute(select(policies).where(policies.c.owner_id == owner)
        .order_by(policies.c.version.desc()).limit(1)).first()
    if not row or "risk" not in row.rules:
        row = db.execute(select(policies).where(policies.c.owner_id.is_(None))
                         .order_by(policies.c.version.desc()).limit(1)).one()
    return str(row.id), Rules(**row.rules["risk"])


def assess(snapshot, rules, *, invalid=False, mismatch=False, injection=False,
           identity=False, untrusted=False, hard_denial=None):
    context = snapshot.get("context", {})
    action = context.get("action")
    protected = snapshot.get("protected", {})
    size = snapshot.get("web", {}).get("payload", {}).get("bytes", protected.get("bytes", 0))
    size = max(size, snapshot.get("preview_bytes", 0))
    points = {
        "sensitivity": {"public":0, "private":12, "personal":20,
                        "confidential":25, "restricted":25}.get(snapshot.get("sensitivity"), 0),
        "destination": 15 if untrusted or context.get("tool") == "browser" else
                       10 if action == "send" else 0,
        "permission": 10 if invalid else 0,
        "action": {"read":2, "visit":4, "store":5, "retrieve":6, "receive":6,
                   "submit":8, "upload":10, "send":10}.get(action, 0),
        "purpose_mismatch": 10 if mismatch else 0,
        "prompt_injection": 15 if injection else 0,
        "identity": 10 if identity else 0,
        "volume": 5 if size >= 4096 else 2 if size >= 1024 else 0,
    }
    score = sum(points.values())
    band = ("critical" if score >= rules.critical else "high" if score >= rules.high else
            "medium" if score >= rules.medium else "low")
    blocked = bool(hard_denial or invalid or mismatch or injection or identity or untrusted
                   or band == "critical" or snapshot.get("sensitivity") == "restricted")
    cap = {"critical":0, "high":1, "medium":rules.medium_uses, "low":rules.low_uses}[band]
    return {"score":score, "band":band, "factors":points,
            "max_uses":0 if blocked else cap,
            "requirement":"deny" if blocked else {"low":"consent", "medium":"minimize_and_confirm",
                "high":"fresh_single_use"}[band],
            "reason":hard_denial or ("risk_policy" if blocked else None)}


def denial(db, owner, reason):
    policy_id, rules = current(db, owner)
    state = db.info.get("risk_context", {})
    if reason in {"secret", "credential_field"}:
        state = {**state, "sensitivity":"restricted"}
    if reason == "sensitive_data":
        state = {**state, "sensitivity":"personal"}
    return {"policy_id":policy_id, **assess(state, rules, hard_denial=reason,
        invalid=reason in {"invalid_grant","missing","not_approved","scope","context","task"},
        mismatch=reason == "purpose", injection=reason in {"instruction","invalid_proposal"},
        identity=reason in {"recipient","identity"},
        untrusted=reason in {"invalid_url","unsafe_address","host_not_allowed","endpoint_not_enabled"})}

