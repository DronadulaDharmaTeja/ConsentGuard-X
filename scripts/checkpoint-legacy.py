"""Verify and checkpoint legacy-only streams after migration, before API startup."""
from pathlib import Path
import sys
from sqlalchemy import select
from sqlalchemy.orm import Session

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))
from app.config import Settings
from app.database import database
from app.models import security_events
from app.services.audit import verify


def main():
    settings = Settings()
    engine = database(settings)
    try:
        with Session(engine, info={"settings": settings}) as db:
            owners = db.scalars(select(security_events.c.owner_id).distinct()).all()
            added = 0
            for owner in owners:
                with db.begin_nested():
                    result = verify(db, owner)
                    if not result["valid"]:
                        raise RuntimeError("Audit mismatch. Investigate before checkpointing.")
                    if not result["fully_checkpointed"]:
                        recent = db.scalar(select(security_events.c.id).where(
                            security_events.c.owner_id == owner,
                            security_events.c.details["legacy"].as_boolean().is_not(True)).limit(1))
                        if recent or result["checkpoint_sequence"]:
                            raise RuntimeError("Incomplete non-legacy checkpoint. Investigate separately.")
                if not result["fully_checkpointed"]:
                    db.info.setdefault("anchors", {})[owner] = (result["events"], result["head"])
                    added += 1
                db.commit()
                check = verify(db, owner)
                if not (check["valid"] and check["fully_checkpointed"]):
                    raise RuntimeError("Checkpoint verification failed")
                db.commit()
            print(f"Verified {len(owners)} streams. Added {added} legacy checkpoints.")
    finally:
        engine.dispose()


if __name__ == "__main__":
    main()

