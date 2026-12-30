"""Per-owner MAC chain and independent, local post-commit checkpoints."""
from datetime import timezone
import hmac
import json
import logging
from pathlib import Path
from uuid import uuid4

from sqlalchemy import event as sql_event, func, select
from sqlalchemy.orm import Session

from ..models import audit_logs as logs, security_events as events
from ..security.encryption import _key

ROOT = Path(__file__).resolve().parents[3] / ".local" / "audit"
GENESIS = "0" * 64


def lock(db, owner):
    # Serialize appends even for a tenant's first event.
    db.execute(select(func.pg_advisory_xact_lock(int.from_bytes(owner.bytes[:8], signed=True))))


def signature(settings, record, sequence, previous, log_id, created):
    owner = record["owner_id"]
    data = dict(record)
    data["created_at"] = data["created_at"].astimezone(timezone.utc).isoformat()
    data.update(sequence=sequence, previous=previous, log_id=log_id,
                logged_at=created.astimezone(timezone.utc).isoformat())
    encoded = json.dumps(data, default=str, sort_keys=True, separators=(",", ":")).encode()
    return hmac.digest(_key(settings, owner, b"audit-v1"), encoded, "sha256").hex()


def append(db, record, settings, *, checkpoint=True):
    owner = record["owner_id"]
    lock(db, owner)
    head = db.execute(select(logs.c.sequence, logs.c.digest).where(
        logs.c.owner_id == owner).order_by(logs.c.sequence.desc()).limit(1)).first()
    sequence, previous = (head.sequence+1, head.digest) if head else (1, GENESIS)
    log_id, now = uuid4(), db.scalar(select(func.clock_timestamp()))
    digest = signature(settings, record, sequence, previous, log_id, now)
    db.execute(logs.insert().values(id=log_id, owner_id=owner, event_id=record["id"],
        created_at=now, sequence=sequence, previous_digest=previous, digest=digest))
    if checkpoint:
        db.info.setdefault("anchors", {})[owner] = (sequence, digest)


@sql_event.listens_for(Session, "after_commit")
def anchor(db):
    if db.in_nested_transaction():
        return
    for owner, (sequence, digest) in db.info.pop("anchors", {}).items():
        try:
            ROOT.mkdir(parents=True, exist_ok=True)
            with (ROOT / f"{owner}.log").open("a", encoding="ascii") as f:
                f.write(f"{sequence} {digest}\n")
        except OSError:
            logging.getLogger("consentguard").error('{"event":"audit_checkpoint_failed"}')


@sql_event.listens_for(Session, "after_rollback")
def discard(db):
    db.info.pop("anchors", None)


def verify(db, owner):
    lock(db, owner)
    previous, count = GENESIS, 0
    chain = {}
    query = select(events, logs.c.id.label("log_id"), logs.c.created_at.label("logged_at"),
                   logs.c.sequence, logs.c.previous_digest, logs.c.digest).select_from(
        events.outerjoin(logs, events.c.id == logs.c.event_id)).where(
        events.c.owner_id == owner).order_by(logs.c.sequence)
    for row in db.execute(query).mappings():
        count += 1
        if row["sequence"] != count or row["previous_digest"] != previous:
            return {"valid": False, "reason": "missing_or_reordered", "sequence": count}
        record = {field.name: row[field.name] for field in events.c}
        expected = signature(db.info["settings"], record, count, previous, row["log_id"], row["logged_at"])
        if not hmac.compare_digest(expected.encode(), row["digest"].encode()):
            return {"valid": False, "reason": "modified", "sequence": count}
        previous = chain[count] = expected
    last = 0
    try:
        with (ROOT / f"{owner}.log").open(encoding="ascii") as f:
            for line in f:
                index, value = line.split()
                if chain.get(int(index)) != value:
                    return {"valid": False, "reason": "checkpoint_mismatch"}
                last = max(last, int(index))
    except FileNotFoundError:
        pass
    except (OSError, ValueError):
        return {"valid": False, "reason": "checkpoint_unreadable"}
    return {"valid": True, "events": count, "head": previous,
            "checkpoint_sequence": last, "fully_checkpointed": last == count and count > 0}

