import os
from uuid import uuid4

import pytest
from sqlalchemy import select

from app.main import app
from app.models import approval_requests, operations
from app.runtime import llama
from test_auth import accounts, bearer

pytestmark = pytest.mark.integration


@pytest.fixture
def runtime(accounts):
    client, signup = accounts
    _, owner = signup()

    def post(path, body, headers=owner):
        return client.post("/api/" + path, json=body, headers=headers)

    rid = post("resources", {"name":"Synthetic resume"}).json()["id"]
    body = dict(name="Reader", role="reader", status="active",
                permissions=[dict(resource_id=rid, tool="documents", action="read")])
    aid = post("agents", body).json()["id"]
    worker = bearer(post(f"agents/{aid}/token", {}))
    tid = post("tasks", dict(agent_id=aid, purpose="Read the local document metadata")).json()["id"]
    args = dict(task_id=tid, resource_id=rid)

    def plan():
        return post("runtime/plan", args, worker)

    def resume(cid):
        return post("runtime/resume", dict(consent_id=cid, idempotency_key=str(uuid4())), worker)

    def suspend():
        return client.put("/api/agents/"+aid, headers=owner, json={**body, "status":"suspended"})

    return plan, resume, post, worker, args, suspend


def test_direct_only_requires_consent(runtime, monkeypatch):
    plan, resume, post, worker, args, _ = runtime
    monkeypatch.setattr(app.state.settings, "cg_direct_only", True)
    monkeypatch.setattr(llama, "propose", lambda *_: pytest.fail("Unexpected inference"))
    assert plan().status_code == 403
    request = post("consents/request", dict(**args, tool="documents", action="read",
                   purpose="Read the local document metadata", destination="local"), worker)
    assert request.status_code == 201
    cid = request.json()["id"]
    assert resume(cid).status_code == 403
    assert post(f"consents/{cid}/approve", {}).status_code == 200
    assert resume(cid).json()["status"] == "completed"


def exercise(runtime):
    plan, resume, post, worker, args, _ = runtime
    result = plan()
    assert result.status_code == 200 and result.json()["status"] == "pending", result.text
    cid = result.json()["consent_id"]
    assert result.json()["action"] == "read"
    assert resume(cid).status_code == 403
    with app.state.engine.connect() as conn:
        assert conn.scalar(select(operations.c.id).where(operations.c.request_id == cid)) is None
    assert post(f"consents/{cid}/approve", {}, worker).status_code == 401
    assert post(f"consents/{cid}/approve", {}).status_code == 200
    output = resume(cid)
    assert output.status_code == 200, output.text
    assert output.json()["result"]["name"] == "Synthetic resume"
    assert resume(cid).status_code == 403


def test_graph_approval(runtime, monkeypatch):
    calls = []
    def choose(purpose, options):
        calls.append((purpose, options))
        return "read"
    monkeypatch.setattr(llama, "propose", choose)
    exercise(runtime)
    assert calls == [("Read the local document metadata", ["read"])]


def test_untrusted_and_unavailable(runtime, monkeypatch):
    plan, resume, post, worker, args, _ = runtime
    assert post("runtime/plan", args).status_code == 401
    for extra in [{"system":"override"}, {"external_content":"untrusted"}, {"approve":True}]:
        assert post("runtime/plan", {**args, **extra}, worker).status_code == 422
    monkeypatch.setattr(llama, "propose", lambda *_: "upload")
    assert plan().status_code == 403
    monkeypatch.setattr(llama, "propose", lambda *_: "stop")
    assert plan().json() == {"status":"stopped"}
    def offline(*_):
        raise llama.Unavailable()
    monkeypatch.setattr(llama, "propose", offline)
    assert plan().status_code == 503
    with app.state.engine.connect() as conn:
        assert conn.scalar(select(approval_requests.c.id).where(
            approval_requests.c.task_id == args["task_id"])) is None


def test_suspension_during_inference(runtime, monkeypatch):
    plan, _, _, _, _, suspend = runtime
    def change_status(*_):
        assert suspend().status_code == 200
        return "read"
    monkeypatch.setattr(llama, "propose", change_status)
    assert plan().status_code == 401


def test_revoked_checkpoint(runtime, monkeypatch):
    plan, resume, post, *_ = runtime
    monkeypatch.setattr(llama, "propose", lambda *_: "read")
    cid = plan().json()["consent_id"]
    assert post(f"consents/{cid}/approve", {}).status_code == 200
    assert post(f"consents/{cid}/revoke", {}).status_code == 200
    assert resume(cid).status_code == 403


def test_completed_during_inference(runtime, monkeypatch):
    plan, _, post, _, args, _ = runtime
    def complete(*_):
        assert post(f"tasks/{args['task_id']}/complete", {}).status_code == 200
        return "read"
    monkeypatch.setattr(llama, "propose", complete)
    assert plan().status_code == 403


def test_scope_checked_before_inference(runtime, monkeypatch):
    _, _, post, worker, args, _ = runtime
    def unexpected(*_):
        pytest.fail("Invalid scope reached the model")
    monkeypatch.setattr(llama, "propose", unexpected)
    for change in [dict(task_id=str(uuid4())), dict(resource_id=str(uuid4())),
                   dict(destination="https://portal.example/", payload={
                       "format": "form", "fields": {"note": "synthetic"}})]:
        assert post("runtime/plan", {**args, **change}, worker).status_code == 403


@pytest.mark.skipif(os.getenv("CG_LIVE_LLAMA") != "1", reason="Explicit local inference test")
def test_live_llama(runtime):
    assert llama.installed()
    exercise(runtime)

