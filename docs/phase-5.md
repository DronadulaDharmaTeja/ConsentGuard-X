# Phase 5 | Context-aware consent

The first adapter reads the registered name, version and classification of a local resource. The worker never receives those values through the operation until its exact consent is consumed. File contents, websites, uploads, memory and messaging remain unavailable through this gateway. This phase uses the existing revision 0002 tables and adds no dependencies.

## Windows VS Code terminals

Run from the workspace root with the Phase 4 environment. For a fresh installation follow [the Windows setup](phase-4.md) through service installation first.

Terminal 1 starts loopback PostgreSQL and Redis.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/services.py
```

Terminal 2 checks the schema, runs the suite and starts the API.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini check
& $python -m pytest backend/tests -q
& $python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --app-dir backend
```

Expect no upgrade differences and 29 passing tests. Terminal 3 exercises both principals against the local API.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\consent-demo.ps1
```

Expected output

```text
Request status pending
Owner decision approved
Read Synthetic resume version 1
Second read denied (403)
Final status exhausted
```

The demo creates a synthetic account and records in the development database. It uses separate owner and worker credentials, scripts the owner decision, ends the task and logs out. It retains the synthetic history. Do not adapt automatic approval to real requests. Stop the API and then the services with Ctrl+C.

## API contract

All paths below start with /api. Use bearer tokens. The [Swagger interface](http://127.0.0.1:8000/docs) lists complete input schemas. Use only synthetic labels and purpose descriptions. Never include private content in metadata.

| Method and route | Principal | Behavior |
|---|---|---|
| POST /tasks | Owner | Bind active agent to the current session and an immutable purpose. |
| GET /tasks | Owner | List owned tasks. |
| POST /tasks/{task_id}/complete | Owner in original session | Close the task immediately. |
| POST /consents/request | Worker | Propose task_id, resource_id, purpose, tool, action and destination. Currently only documents, read and local are supported. |
| GET /consents | Owner | View snapshots, decision status, use counts and timestamps. Offset pagination returns up to 100 rows. |
| POST /consents/{consent_id}/approve | Owner in original session | Supply {} for one use within five minutes or specify duration_seconds (1–3600) and max_uses (1–100). Session expiry caps duration. |
| POST /consents/{consent_id}/reject | Owner | Reject a pending request. |
| POST /consents/{consent_id}/revoke | Owner | Stop an approved grant, including from another owner session. |
| POST /operations | Worker | Repeat the exact proposal with consent_id and a new UUID idempotency_key. Returns metadata after commit. |

The public consent ID is the request ID throughout. A changed purpose needs a new task and approval. Complete the original task to retire its purpose. Changed input cannot consume the original grant. Agent updates invalidate prior snapshots. A rejected or consumed request cannot be reapproved.

## Enforcement and verification

- backend/app/api/consents.py handles tasks, proposals, owner decisions and history. backend/app/security/identity.py provides the authenticated session and token expiry.
- backend/app/gateway/consent.py binds identity, session, task, purpose, agent generation, resource version, classification, fields, destination and adapter policy. The snapshot digest covers metadata only. Future adapters must bind inspected payloads before any transmission.
- Session and agent locks precede the task and request checks. Execution and revocation serialize on the request and grant. A committed read cannot be recalled. A revocation committed first prevents any later consumption. A conditional database update checks wall time and remaining uses. A duplicate operation key returns 409. Successful consumption, operation record and event commit together.
- backend/app/gateway/expiration.py reconciles pending and approved states every 60 seconds and during history retrieval. It preserves history. Execution independently checks current state even if the sweep has not run.
- backend/tests/test_consent.py covers denied operations, exact binding, role isolation, replay, expiry, task closure, session changes, agent updates, usage races and revocation. The test fixture in backend/tests/test_auth.py isolates synthetic sources without disabling throttling.

