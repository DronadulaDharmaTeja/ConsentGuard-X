from concurrent.futures import ThreadPoolExecutor
from uuid import uuid4
from time import sleep

import pytest
from sqlalchemy import select

from app import models as m
from app.main import app
from app.gateway.expiration import sweep
from test_auth import accounts, bearer

pytestmark = pytest.mark.integration


@pytest.fixture
def flow(accounts):
    client, signup = accounts
    credentials, owner = signup()

    def post(path, data=None, headers=owner):
        return client.post("/api/"+path, json=data, headers=headers)

    rid = post("resources", {"name":"Synthetic Resume"}).json()["id"]
    body = dict(name="Reader", role="reader", status="active",
                permissions=[dict(resource_id=rid, tool="documents", action="read")])
    aid = post("agents", body).json()["id"]
    worker = bearer(post(f"agents/{aid}/token"))
    task = post("tasks", dict(agent_id=aid, purpose="review")).json()["id"]
    context = dict(task_id=task, purpose="review", resource_id=rid,
                   tool="documents", action="read", destination="local")
    cid = post("consents/request", context, worker).json()["id"]

    def run(**changes):
        payload = dict(context, consent_id=cid, idempotency_key=str(uuid4()))
        return post("operations", {**payload, **changes}, worker)

    def history():
        response = client.get("/api/consents", headers=owner)
        assert response.status_code == 200, response.text
        return response.json()[0]

    def decision(action="approve", limits=None, headers=owner):
        return post(f"consents/{cid}/{action}", limits or {}, headers)

    return run, history, decision, dict(client=client, signup=signup, owner=owner,
        worker=worker, post=post, task=task, aid=aid, body=body, cid=cid,
        credentials=credentials, context=context)


def test_one_use_and_context(flow):
    run, history, decision, f = flow
    assert run().status_code == 403
    assert history()["status"] == "pending"
    assert decision(headers=f["worker"]).status_code == 401
    assert decision(limits={"max_uses":0}).status_code == 422
    assert decision().status_code == 200
    assert decision().status_code == 409
    for changes in [dict(purpose="other"), dict(destination="https://example.invalid"),
                    dict(resource_id=str(uuid4())), dict(task_id=str(uuid4())),
                    dict(action="upload"), dict(tool="browser"), dict(consent_id=str(uuid4()))]:
        assert run(**changes).status_code == 403
    assert history()["uses"] == 0
    result = run()
    assert result.status_code == 200, result.text
    assert result.json()["name"] == "Synthetic Resume"
    assert run().status_code == 403
    assert history()["status"] == "exhausted"


def test_ownership_and_rejection(flow):
    run, history, decision, f = flow
    _, other = f["signup"]()
    assert decision(headers=other).status_code == 404
    assert f["client"].get("/api/consents", headers=other).json() == []
    assert decision("reject").status_code == 200
    assert decision().status_code == 409
    assert run().status_code == 403
    assert history()["status"] == "rejected"


def test_expiry_before_cleanup(flow):
    run, history, decision, _ = flow
    assert decision(limits={"duration_seconds":1}).status_code == 200
    sleep(1.1)
    assert run().status_code == 403
    sweep(app.state.engine)
    assert history()["status"] == "expired"


def test_task_completion_and_retries(flow):
    run, history, decision, f = flow
    assert decision(limits={"max_uses":3}).status_code == 200
    key = str(uuid4())
    assert run(idempotency_key=key).status_code == 200
    assert run(idempotency_key=key).status_code == 409
    assert f["post"]("tasks/"+f["task"]+"/complete").status_code == 200
    assert run().status_code == 403
    assert history()["status"] == "expired"
    assert history()["uses"] == 1


def test_session_bound(flow):
    run, history, decision, f = flow
    other = bearer(f["post"]("auth/login", f["credentials"]))
    assert decision(headers=other).status_code == 403
    assert decision().status_code == 200
    assert f["post"]("auth/logout").status_code == 204
    assert run().status_code == 401
    assert f["client"].get("/api/consents", headers=other).json()[0]["status"] == "expired"


def test_change_invalidates(flow):
    run, history, decision, f = flow
    assert decision().status_code == 200
    assert f["client"].put("/api/agents/"+f["aid"], json=f["body"],
                           headers=f["owner"]).status_code == 200
    assert run().status_code == 401
    assert history()["status"] == "expired"


def test_valid_scope_cannot_substitute_another_task(flow):
    run, history, decision, f = flow
    assert decision().status_code == 200
    new_task = f["post"]("tasks", dict(agent_id=f["aid"], purpose="review")).json()["id"]
    assert run(task_id=new_task).status_code == 403
    assert history()["uses"] == 0
    assert run().status_code == 200


def test_privacy_change_invalidates_grant(flow):
    run, history, decision, f = flow
    assert decision().status_code == 200
    assert f["client"].put("/api/privacy/policy", headers=f["owner"],
                           json={"locations": True}).status_code == 200
    assert run().status_code == 403
    assert history()["status"] == "expired"


def test_stale_request_and_untrusted_fields(flow):
    run, history, decision, f = flow
    assert f["post"]("consents/request", {**f["context"], "sensitivity":"public"},
                     f["worker"]).status_code == 422
    assert f["post"]("consents/request", f["context"], f["owner"]).status_code == 401
    assert f["post"]("tasks/"+f["task"]+"/complete").status_code == 200
    assert decision().status_code == 403
    assert history()["status"] == "cancelled"
    assert run().status_code == 403


def test_concurrent_use(flow):
    run, history, decision, _ = flow
    assert decision().status_code == 200
    with ThreadPoolExecutor(4) as pool:
        assert sorted(pool.map(lambda _: run().status_code, range(4))) == [200,403,403,403]
    assert history()["uses"] == 1


def test_concurrent_revoke(flow):
    run, history, decision, f = flow
    assert decision(limits={"max_uses":4}).status_code == 200
    other = bearer(f["post"]("auth/login", f["credentials"]))
    with ThreadPoolExecutor(2) as pool:
        revocation = pool.submit(decision, "revoke", None, other)
        action = pool.submit(run)
        assert revocation.result().status_code == 200
        status = action.result().status_code
        assert status in (200, 403)
    assert run().status_code == 403
    assert history()["status"] == "revoked"
    assert history()["uses"] == int(status == 200)
    with app.state.engine.connect() as conn:
        rows = conn.execute(select(m.operations).where(
            m.operations.c.request_id == f["cid"])).all()
        assert len(rows) == int(status == 200)

