# Phase 4 | Authentication and agent identity

Run commands in VS Code PowerShell from C:\Users\dharm\Desktop\ConsentGuard-X. Use a dedicated local development database. Test fixtures insert and remove synthetic accounts. No external model or website access is enabled.

## Terminal 1

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\setup.ps1
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\install-services.ps1
.\.venv\Scripts\python.exe scripts/services.py
```

Leave the services running. Setup reinstalls frontend dependencies. Existing Phase 3 environments can instead update Python dependencies with `.\.venv\Scripts\python.exe -m pip install -r backend/requirements-dev.txt -c backend/windows-arm64.lock`. The launcher runs scripts/init-key.py to create a random signing key once in the ignored .env. Never share this file.

## Terminal 2

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini check
& $python -m pytest backend/tests -q
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Expect revision 0002, no new migration operations and 19 passing tests. [OpenAPI UI](http://127.0.0.1:8000/docs) lists request schemas. Stop the API and then the databases with Ctrl+C.

## Terminal 3 | Local bearer-token walkthrough

This example creates a synthetic account, registers an inactive agent, soft-deletes the agent and logs out. The synthetic account remains. Avoid printing tokens or passwords.

```powershell
$api = 'http://127.0.0.1:8000/api'
$body = @{login=[guid]::NewGuid().ToString(); password=[guid]::NewGuid().ToString()} | ConvertTo-Json
Invoke-RestMethod "$api/auth/register" -Method Post -ContentType application/json -Body $body
$session = Invoke-RestMethod "$api/auth/login" -Method Post -ContentType application/json -Body $body
$headers = @{Authorization="Bearer $($session.access_token)"}
$agent = Invoke-RestMethod "$api/agents" -Headers $headers -Method Post -ContentType application/json -Body '{"name":"Resume reader","role":"reader"}'
Invoke-RestMethod "$api/agents/$($agent.id)" -Headers $headers
Invoke-RestMethod "$api/agents/$($agent.id)" -Headers $headers -Method Delete
Invoke-RestMethod "$api/auth/logout" -Headers $headers -Method Post
```

Expect a user role, an inactive reader with no permissions, then two empty HTTP 204 responses.

## Contracts and limitations

- backend/app/api/auth.py accepts normalized logins and passwords of 12–256 characters. Public registration always creates a user. Only a trusted database operator should provision administrators. GET /api/auth/failures requires admin. Unknown login failures produce a generic server log. Known-account failures and refresh replay also generate owner events.
- backend/app/security/identity.py checks JWT audience, issuer, session and current role. User tokens last ten minutes. The one-day session sets a hard upper bound. The refresh cookie is Secure, HttpOnly and SameSite Strict. Use HTTPS for browser refresh tests. Send POST /api/auth/refresh with X-CG-Refresh set to 1 and the cookie. Keep CORS closed. Serialize refresh calls because replay revokes the entire session. The HTTP walkthrough uses bearer tokens only.
- backend/app/api/agents.py supports resource metadata and owner-scoped agent management. PUT replaces the whole configuration. Reader permits documents/read only. Assistant also supports browser visit/submit/upload, memory store/retrieve and messages/send. Each permission contains resource_id, tool and action. Only an active agent can obtain a two-minute worker token through the owner's POST /api/agents/{agent_id}/token. GET /api/worker/identity accepts only worker tokens. Updates invalidate prior tokens. Deletion retains historical identity and events. Scopes do not yet authorize execution.
- backend/migrations/versions/0002_agent_identity.py adds generation, deletion time and event association. backend/tests/test_auth.py checks replay, authorization, role separation, failures, throttling, agent lifecycle and synthetic OIDC.
- backend/app/api/oidc.py supports optional OAuth authorization code with PKCE and OpenID Connect. Supply all OIDC settings from .env.example using trusted fixed HTTPS endpoints, RS256, single audience and client_secret_basic. POST /api/auth/oidc/start returns the authorization URL. The same-origin frontend callback must POST code and state as JSON to /api/auth/oidc/exchange within five minutes. No real issuer or frontend callback is configured here. The integration test mocks the provider HTTP responses and verifies a locally signed token.

