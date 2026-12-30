from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from redis.exceptions import ConnectionError
from sqlalchemy import inspect, text
from sqlalchemy.exc import DBAPIError, OperationalError

from app.main import app
from app import models as m


@pytest.fixture
def client():
    with TestClient(app) as api:
        yield api


@pytest.mark.integration
def test_ready_and_schema(client):
    assert client.get("/api/health/live").json() == {"status": "alive"}
    assert client.get("/api/health/ready").json() == {"status": "ready"}
    assert client.get("/docs").status_code == 200
    assert "/api/health/ready" in client.get("/openapi.json").json()["paths"]
    assert set(m.metadata.tables) <= set(inspect(app.state.engine).get_table_names())
    key = f"test:{uuid4()}"
    redis = app.state.redis
    try:
        assert redis.set(key, "synthetic", ex=30, nx=True)
        assert 0 < redis.ttl(key) <= 30
    finally:
        redis.delete(key)


@pytest.mark.integration
@pytest.mark.parametrize("dependency", ["redis", "database"])
def test_outage_is_redacted(client, monkeypatch, dependency):
    def fail():
        if dependency == "redis":
            raise ConnectionError("private")
        raise OperationalError(None, None, Exception("private"))

    if dependency == "redis":
        monkeypatch.setattr(app.state.redis, "ping", fail)
    else:
        monkeypatch.setattr(app.state.engine, "connect", fail)
    result = client.get("/api/health/ready")
    assert result.status_code == 503
    assert result.json() == {"status": "unavailable"}


@pytest.mark.integration
def test_owned_relationships_and_usage_limit(client):
    with app.state.engine.connect() as conn:
        def add(table, **values):
            return conn.scalar(table.insert().values(**values).returning(table.c.id))

        owner, other = [add(m.users, login=str(uuid4()), password_hash="synthetic")
                        for _ in range(2)]
        agent = add(m.agents, owner_id=owner, name="Test", role="reader")
        resource = add(m.resources, owner_id=other, name="Resume", version=1,
                       classification="private")
        with pytest.raises(DBAPIError) as error, conn.begin_nested():
            add(m.agent_permissions, owner_id=owner, agent_id=agent, resource_id=resource,
                action="read", tool="documents")
        assert error.value.orig.args[0]["C"] == "23503"
        later = text("now() + interval '5 minutes'")
        session = add(m.sessions, owner_id=other, expires_at=later)
        second = add(m.agents, owner_id=other, name="Second", role="reader")
        task = add(m.tasks, owner_id=other, session_id=session, agent_id=second, purpose="test")
        request = add(m.approval_requests, owner_id=other, task_id=task, resource_id=resource,
                      action="read", tool="documents", destination="local",
                      sensitivity="private", context_digest="test", snapshot={})
        with pytest.raises(DBAPIError) as error, conn.begin_nested():
            add(m.consent_records, owner_id=other, request_id=request, status="approved",
                max_uses=1, uses=2, expires_at=later)
        assert error.value.orig.args[0]["C"] == "23514"
        conn.rollback()

