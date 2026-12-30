"""Optional confidential-client authorization code exchange for the same-origin UI."""
import base64
import hashlib
import json
import secrets
from urllib.parse import urlencode

import httpx
import jwt
from fastapi import APIRouter, HTTPException, Request, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert

from ..models import users
from ..security.identity import DB, limit
from .auth import digest, hasher, start_session

router = APIRouter(prefix="/api/auth/oidc", tags=["OpenID Connect"])
binding = "__Host-cg-oidc"


def provider(request):
    cfg = request.app.state.settings
    endpoints = (cfg.oidc_issuer, cfg.oidc_authorize_url, cfg.oidc_token_url,
                 cfg.oidc_jwks_url, cfg.oidc_redirect_uri)
    if not (all(url.startswith("https://") for url in endpoints)
            and cfg.oidc_client_id and cfg.oidc_client_secret.get_secret_value()):
        raise HTTPException(503, "Provider not configured")
    limit(request, "oidc", request.client.host, 30)
    return cfg


@router.post("/start")
def start(request: Request, response: Response):
    cfg = provider(request)
    state, browser, nonce, verifier = [secrets.token_urlsafe(48) for _ in range(4)]
    key = "cg:oidc:" + digest(state + browser)
    request.app.state.redis.set(key, json.dumps([nonce, verifier]), ex=300)
    response.set_cookie(binding, browser, secure=True, httponly=True, samesite="lax", max_age=300)
    challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    params = dict(client_id=cfg.oidc_client_id, redirect_uri=cfg.oidc_redirect_uri,
                  response_type="code", scope="openid", state=state, nonce=nonce,
                  code_challenge=challenge, code_challenge_method="S256")
    return {"authorization_url": cfg.oidc_authorize_url + "?" + urlencode(params)}


class Callback(BaseModel):
    state: str = Field(min_length=64, max_length=64)
    code: str = Field(min_length=1, max_length=4096)


def verify(cfg, code, nonce, verifier):
    with httpx.Client(timeout=5, follow_redirects=False, trust_env=False) as client:
        result = client.post(cfg.oidc_token_url, auth=(cfg.oidc_client_id,
            cfg.oidc_client_secret.get_secret_value()), data=dict(grant_type="authorization_code",
            code=code, redirect_uri=cfg.oidc_redirect_uri, code_verifier=verifier))
        encoded = result.raise_for_status().json()["id_token"]
        keys = client.get(cfg.oidc_jwks_url).raise_for_status().json()["keys"]
    kid = jwt.get_unverified_header(encoded)["kid"]
    key, = [k for k in keys if k.get("kid") == kid and k.get("kty") == "RSA"
            and k.get("use", "sig") == "sig" and k.get("alg", "RS256") == "RS256"]
    claims = jwt.decode(encoded, jwt.PyJWK(key).key, algorithms=["RS256"],
        audience=cfg.oidc_client_id, issuer=cfg.oidc_issuer,
        options={"require": ["exp", "iat", "sub", "nonce"], "strict_aud": True})
    if (claims["nonce"] != nonce or not claims["sub"]
            or claims.get("azp", cfg.oidc_client_id) != cfg.oidc_client_id):
        raise ValueError("Invalid identity")
    return claims["sub"]


@router.post("/exchange")
def exchange(body: Callback, request: Request, response: Response, db: DB):
    cfg = provider(request)
    key = "cg:oidc:" + digest(body.state + request.cookies.get(binding, ""))
    stored = request.app.state.redis.getdel(key)
    if not stored:
        raise HTTPException(401, "Invalid authorization state")
    try:
        subject = verify(cfg, body.code, *json.loads(stored))
    except (ValueError, KeyError, TypeError, jwt.PyJWTError, httpx.HTTPError):
        raise HTTPException(401, "Provider verification failed") from None
    # Colon is excluded by local registration. Never link by email.
    login = "oidc:" + digest(json.dumps([cfg.oidc_issuer, subject]))
    db.execute(insert(users).values(login=login,
        password_hash=hasher.hash(secrets.token_urlsafe(48))).on_conflict_do_nothing())
    owner = db.scalar(select(users.c.id).where(users.c.login == login))
    response.delete_cookie(binding, secure=True, httponly=True)
    return start_session(request, response, db, owner)

