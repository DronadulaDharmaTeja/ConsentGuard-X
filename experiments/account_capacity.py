"""Local-only, bounded read workload. Creates and removes a dedicated synthetic schema."""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
from statistics import median
from time import perf_counter
from uuid import uuid4

from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import func, select, text
from sqlalchemy.engine import make_url
from sqlalchemy.schema import CreateSchema, DropSchema

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app import models as m
from app.api import audit, console, security
from app.config import Settings
from app.database import cache, database
from app.security.identity import token


def main():
    cfg = Settings()
    for url in (cfg.database_url,cfg.redis_url):
        if make_url(url.get_secret_value()).host not in ("127.0.0.1","localhost","::1"):
            raise SystemExit("Only local test services are supported.")
    schema = "cg_sample_" + uuid4().hex
    engine = database(cfg).execution_options(schema_translate_map={None:schema})
    api = FastAPI()
    for router in (console.router, security.router, audit.router):
        api.include_router(router)
    api.state.engine = engine
    api.state.redis = cache(cfg)
    api.state.settings = cfg
    api.state.key = uuid4().hex + uuid4().hex
    active = 20
    with engine.begin() as conn:
        conn.execute(CreateSchema(schema))
    try:
        with engine.begin() as conn:
            m.metadata.create_all(conn, checkfirst=False)
            conn.execute(text(f"""INSERT INTO {schema}.users (login,password_hash)
                SELECT 'sample' || n, 'disabled' FROM generate_series(1,10000) n"""))
            conn.execute(text(f"""INSERT INTO {schema}.security_events
                (owner_id, kind, severity, correlation_id)
                SELECT id,'registered','info',gen_random_uuid() FROM {schema}.users"""))
            total = conn.scalar(select(func.count()).select_from(m.users))
            assert total == 10000
            users = conn.execute(select(m.users.c.id,m.users.c.login).limit(active)).all()
            headers = []
            for uid, login in users:
                sid = conn.scalar(m.sessions.insert().values(owner_id=uid,
                    expires_at=datetime.now(timezone.utc)+timedelta(minutes=10)).returning(m.sessions.c.id))
                bearer = token(type("Context", (), {"app":api}),uid,sid)["access_token"]
                headers.append((uid,login,{"Authorization":"Bearer "+bearer}))
        with TestClient(api) as client:
            def exercise(row):
                uid, login, auth = row
                readings = []
                for _ in range(3):
                    for path in ("auth/me","security/events","audit/reports"):
                        start = perf_counter()
                        res = client.get("/api/"+path, headers=auth)
                        readings.append(1000*(perf_counter()-start))
                        assert res.status_code == 200, (path, res.status_code)
                        data = res.json()
                        if path=="auth/me":
                            assert data["login"] == login and data["id"] == str(uid)
                        elif path=="security/events":
                            assert len(data)==1 and data[0]["owner_id"]==str(uid)
                        else:
                            assert data["event_kinds"]=={"registered":1}
                return readings
            start = perf_counter()
            with ThreadPoolExecutor(active) as pool:
                times = sorted(t for batch in pool.map(exercise, headers) for t in batch)
            print(json.dumps(dict(accounts=total, active=active, passed=len(times),
                 seconds=round(perf_counter()-start,2), median_ms=round(median(times),1),
                 p95_ms=round(times[(95*len(times)+99)//100-1],1))))
    finally:
        with engine.begin() as conn:
            conn.execute(DropSchema(schema,cascade=True))
        engine.dispose()
        api.state.redis.close()


if __name__ == "__main__":
    main()

