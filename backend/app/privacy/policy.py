from fastapi import HTTPException
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select

from ..models import security_policies as policies, users
from ..security.identity import event
from .analyzer import inspect


class Preferences(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True)
    organizations: bool = False
    locations: bool = False


def policy(db, owner, *, writing=False):
    db.execute(select(users.c.id).where(users.c.id == owner).with_for_update(read=not writing))
    row = db.execute(select(policies.c.version, policies.c.rules).where(
        policies.c.owner_id == owner).order_by(policies.c.version.desc()).limit(1)).first()
    return (row.version, Preferences(**row.rules["privacy"])) if row else (0, Preferences())


def check_labels(db, owner, *labels):
    version, prefs = policy(db, owner)
    for label in labels:
        report = inspect(label, **prefs.model_dump())
        if report["findings"] or report["signals"]:
            kind = "instruction" if report["signals"] else report["classification"]
            event(db, owner, "metadata_blocked_" + kind, severity="warning")
            db.commit()
            raise HTTPException(403, "Use a non-sensitive descriptive label")
    return version

