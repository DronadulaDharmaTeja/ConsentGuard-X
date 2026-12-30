from concurrent.futures import ThreadPoolExecutor
from uuid import UUID

import pytest
from sqlalchemy import select

from app import models as m
from app.main import app
from test_auth import accounts

pytestmark = pytest.mark.integration


def test_monitoring_and_scoping(accounts):
    client, signup = accounts
    _, owner = signup()
    _, other = signup()
    assert client.get("/api/audit/logs").status_code == 401
    sample = "user@example.com"
    client.post("/api/privacy/analyze", headers=owner, json={"text":sample})
    logs = client.get("/api/audit/logs?limit=1",headers=owner).json()
    assert len(logs) == 1 and logs[0]["kind"] == "privacy_personal"
    before = logs[0]["sequence"]
    older = client.get(f"/api/audit/logs?before={before}",headers=owner).json()
    assert all(e["sequence"] < before for e in older)
    for path in ("security/events","security/alerts","audit/logs","audit/verify","audit/reports"):
        response = client.get("/api/"+path,headers=owner)
        assert response.status_code == 200 and sample not in response.text
        assert client.get("/api/"+path+"?owner_id="+logs[0]["owner_id"], headers=other).status_code == 403
    check = client.get("/api/audit/verify",headers=owner).json()
    assert check["valid"] and check["fully_checkpointed"]
    assert len(client.get("/api/security/alerts",headers=owner).json()) == 1


@pytest.mark.parametrize("change",["event","gap","truncate"])
def test_detects_tampering(accounts, change):
    client, signup = accounts
    _, owner = signup()
    head = client.get("/api/audit/logs", headers=owner).json()[0]
    eid = UUID(head["id"])
    with app.state.engine.begin() as conn:
        if change == "event":
            conn.execute(m.security_events.update().where(m.security_events.c.id==eid)
                         .values(kind="synthetic_change"))
        else:
            conn.execute(m.audit_logs.delete().where(m.audit_logs.c.event_id==eid))
            if change == "truncate":
                conn.execute(m.security_events.delete().where(m.security_events.c.id==eid))
    check = client.get("/api/audit/verify",headers=owner).json()
    assert not check["valid"]
    assert check["reason"] == {"event":"modified","gap":"missing_or_reordered",
                               "truncate":"checkpoint_mismatch"}[change]


def test_concurrent_appends(accounts):
    client, signup = accounts
    data, owner = signup()
    def login(_):
        return client.post("/api/auth/login", json=data).status_code
    with ThreadPoolExecutor(4) as pool:
        assert list(pool.map(login,range(4))) == [200]*4
    check = client.get("/api/audit/verify",headers=owner).json()
    assert check["valid"] and check["fully_checkpointed"] and check["events"] == 6

