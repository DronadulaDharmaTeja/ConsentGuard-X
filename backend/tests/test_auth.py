from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select

from app import models as m
from app.main import app

pytestmark = pytest.mark.integration
auth = "/api/auth/"
refresh = {"X-CG-Refresh": "1"}


def bearer(response):
    return {"Authorization": "Bearer " + response.json()["access_token"]}


@pytest.fixture
def accounts():
    ids = []
    # Separate synthetic sources keep repeated runs independent of Redis TTLs.
    with TestClient(app, base_url="https://testserver", client=(str(uuid4()), 50000)) as client:
        def signup():
            data = {"login": str(uuid4()), "password": str(uuid4())}
            result = client.post(auth+"register", json=data)
            assert result.status_code == 201, result.text
            ids.append(result.json()["id"])
            return data, bearer(client.post(auth+"login", json=data))

        try:
            yield client, signup
        finally:
            with app.state.engine.begin() as conn:
                for table in (m.audit_logs, m.security_events, m.risk_assessments,
                              m.memory_records, m.agent_communications,
                              m.operations, m.consent_records, m.approval_requests,
                              m.tasks, m.agent_permissions, m.agents, m.resources, m.security_policies, m.websites,
                              m.refresh_tokens, m.sessions):
                    conn.execute(table.delete().where(table.c.owner_id.in_(ids)))
                conn.execute(m.users.delete().where(m.users.c.id.in_(ids)))


def test_roles_passwords_and_monitoring(accounts):
    client, signup = accounts
    data, headers = signup()
    bad = client.post(auth+"register", json={**data, "role": "admin"})
    assert bad.status_code == 422 and data["password"] not in bad.text
    assert client.post(auth+"login", json={**data, "password": str(uuid4())}).status_code == 401
    assert client.get(auth+"failures", headers=headers).status_code == 403
    with app.state.engine.begin() as conn:
        account = conn.execute(select(m.users).where(m.users.c.login == data["login"])).one()
        assert account.password_hash.startswith("$argon2id$")
        conn.execute(m.users.update().where(m.users.c.id == account.id).values(role="admin"))
    result = client.get(auth+"failures", headers=headers)
    assert result.status_code == 200
    assert any(e["owner_id"] == str(account.id) for e in result.json())


def test_rotation_replay(accounts):
    client, signup = accounts
    _, headers = signup()
    old = client.cookies.get("__Host-cg-refresh")
    assert client.post(auth+"refresh").status_code == 403
    response = client.post(auth+"refresh", headers=refresh)
    rotated = bearer(response)
    assert client.cookies.get("__Host-cg-refresh") != old
    assert "httponly" in response.headers["set-cookie"].lower()
    client.cookies.clear()
    client.cookies.set("__Host-cg-refresh", old)
    assert client.post(auth+"refresh", headers=refresh).status_code == 401
    for token in [headers, rotated]:
        assert client.get(auth+"sessions", headers=token).status_code == 401


def test_logout(accounts):
    client, signup = accounts
    _, headers = signup()
    assert len(client.get(auth+"sessions", headers=headers).json()) == 1
    assert client.post(auth+"logout", headers=headers).status_code == 204
    assert client.get("/api/agents", headers=headers).status_code == 401
    assert client.post(auth+"refresh", headers=refresh).status_code == 401


def test_agent_isolation(accounts):
    client, signup = accounts
    _, first = signup()
    _, other = signup()
    resource = client.post("/api/resources", headers=first, json={"name": "Resume"}).json()
    body = dict(name="Reader", role="reader", permissions=[
        dict(tool="documents", action="read", resource_id=resource["id"])])
    url = "/api/agents"
    assert client.post(url, headers=other, json=body).status_code == 403
    agent = client.post(url, headers=first, json=body).json()
    path = url + "/" + agent["id"]
    assert client.get(path, headers=other).status_code == 404
    assert client.get(url, headers=other).json() == []
    assert client.post(path+"/token", headers=first).status_code == 403

    def status(value):
        assert client.put(path, headers=first, json={**body, "status": value}).status_code == 200

    status("active")
    worker = bearer(client.post(path+"/token", headers=first))
    assert client.get(url, headers=worker).status_code == 401
    assert client.get("/api/worker/identity", headers=first).status_code == 401
    assert client.get("/api/worker/identity", headers=worker).json()["id"] == agent["id"]
    status("suspended")
    assert client.get("/api/worker/identity", headers=worker).status_code == 401
    status("active")
    assert client.get("/api/worker/identity", headers=worker).status_code == 401
    assert client.get(path+"/activity", headers=first).json()
    assert client.delete(path, headers=other).status_code == 404
    assert client.delete(path, headers=first).status_code == 204
    assert client.get(path, headers=first).status_code == 404


def test_concurrent_refresh(accounts):
    from concurrent.futures import ThreadPoolExecutor
    client, signup = accounts
    _, headers = signup()
    raw = client.cookies.get("__Host-cg-refresh")
    def rotate(_):
        return client.post(auth+"refresh", headers={
            **refresh, "cookie": "__Host-cg-refresh=" + raw}).status_code
    with ThreadPoolExecutor(2) as pool:
        assert sorted(pool.map(rotate, range(2))) == [200, 401]
    assert client.get(auth+"sessions", headers=headers).status_code == 401


def test_session_revocation(accounts):
    client, signup = accounts
    _, owner = signup()
    _, stranger = signup()
    path = auth+"sessions"
    sid = client.get(path, headers=owner).json()[0]["id"]
    assert client.delete(path+"/"+sid, headers=stranger).status_code == 404
    assert client.delete(path+"/"+sid, headers=owner).status_code == 204
    assert client.get(path, headers=owner).status_code == 401


def test_rate_limit(accounts):
    from app.api.auth import digest
    client, _ = accounts
    login = str(uuid4())
    app.state.redis.set("cg:limit:login:"+digest(login), 10, ex=30)
    assert client.post(auth+"login", json={"login":login, "password":str(uuid4())}).status_code == 429


def test_oidc(accounts, monkeypatch):
    import time
    import httpx
    import jwt
    from cryptography.hazmat.primitives.asymmetric import rsa
    from urllib.parse import parse_qs, urlsplit
    from app.api.auth import digest
    import json
    client, _ = accounts
    cfg = app.state.settings.model_copy(update={
        "oidc_issuer":"https://issuer.invalid", "oidc_authorize_url":"https://issuer.invalid/auth",
        "oidc_jwks_url":"https://issuer.invalid/keys", "oidc_token_url":"https://issuer.invalid/token",
        "oidc_redirect_uri":"https://testserver/callback", "oidc_client_id":"demo"})
    from pydantic import SecretStr
    cfg.oidc_client_secret = SecretStr(str(uuid4()))
    monkeypatch.setattr(app.state, "settings", cfg)
    url = client.post(auth+"oidc/start").json()["authorization_url"]
    params = parse_qs(urlsplit(url).query)
    assert params["code_challenge_method"] == ["S256"]
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key = jwt.algorithms.RSAAlgorithm.to_jwk(private.public_key(), as_dict=True)
    subject = str(uuid4())
    claims = dict(sub=subject, iss=cfg.oidc_issuer, aud="demo", iat=int(time.time()),
                  exp=int(time.time())+60, nonce=params["nonce"][0])
    signed = jwt.encode(claims, private, algorithm="RS256", headers={"kid":"test"})
    def reply(self, request, **kwargs):
        payload = {"keys":[dict(key,kid="test")]} if request.method=="GET" else {"id_token":signed}
        return httpx.Response(200, json=payload, request=request)
    monkeypatch.setattr(httpx.Client, "send", reply)
    body = dict(code="synthetic", state=params["state"][0])
    try:
        result = client.post(auth+"oidc/exchange", json=body)
        assert client.get(auth+"sessions", headers=bearer(result)).status_code == 200
        assert client.post(auth+"oidc/exchange", json=body).status_code == 401
    finally:
        login = "oidc:" + digest(json.dumps([cfg.oidc_issuer, subject]))
        with app.state.engine.begin() as conn:
            uid = conn.scalar(select(m.users.c.id).where(m.users.c.login == login))
            if uid:
                for table in (m.audit_logs, m.security_events, m.refresh_tokens, m.sessions):
                    conn.execute(table.delete().where(table.c.owner_id == uid))
                conn.execute(m.users.delete().where(m.users.c.id == uid))



def test_console_session_and_revision(accounts):
    from uuid import UUID
    from app.api.console import revision

    client, signup = accounts
    assert client.get(auth+"me").status_code == 401
    credentials, headers = signup()
    profile = client.get(auth+"me", headers=headers).json()
    assert profile["login"] == credentials["login"]
    owner, sid = UUID(profile["id"]), UUID(profile["session"])
    state = revision(app.state.engine, owner, sid)
    assert state["pending"] == 0 and state["sequence"] > 0
    assert revision(app.state.engine, uuid4(), sid) is None
    assert client.post(auth+"logout", headers=headers).status_code == 204
    assert revision(app.state.engine, owner, sid) is None
