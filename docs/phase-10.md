# Phase 10 | Risk assessment and audit

A score can restrict a request. Only the backend grant transaction can authorize execution. The new assessment, monitoring and audit endpoints use the same identity and session checks as the rest of the API.

## Windows PowerShell

For a fresh checkout, install the [development environment](windows.md), [database services](phase-4.md) and [local model](phase-8.md). Existing Phase 9 installations do not need new dependencies or model downloads. Use a synthetic development database. Back up the database and matching STORAGE_KEY separately before upgrading. Stop older API processes first. Migration 0004 authenticates a baseline of existing events and refuses downgrade because reverting would break the chain. Restore a matching pre-upgrade backup to roll back.

Terminal 1 starts local storage.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/services.py
```

Terminal 2 starts the cached model for live tests.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/ollama-local.py
```

Terminal 3 runs the migration, full suite and API.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini current
& $python -m alembic -c backend/alembic.ini check
& $python scripts/checkpoint-legacy.py
& $python -m pip check
$env:CG_LIVE_LLAMA = '1'
& $python -m pytest backend/tests -q
Remove-Item Env:CG_LIVE_LLAMA
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Expect 0004 (head), no schema drift and no broken requirements. The local run passed 112 tests with live SmolLM2 enabled. To run only the new risk and integrity cases use `& $python -m pytest backend/tests/test_risk.py backend/tests/test_audit.py -v`.

Terminal 4 runs a scripted synthetic approval and verifies the resulting report.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\consent-demo.ps1
```

Observed output before logout

```text
Request status pending
Request risk 14/100 (low)
Owner decision approved
Read Synthetic resume version 1
Second read denied (403)
Final status exhausted
Blocked attempts 1
Verified 10 chained events through checkpoint 10
```

The script retains the synthetic account and history. Stop Uvicorn, Ollama and the database launcher with Ctrl+C.

## Scoring and enforcement

The fixed contributions sum to 0–100. The weights are design assumptions awaiting independent evaluation. The score does not estimate the probability of an incident.

| Factor | Points |
|---|---|
| Sensitivity | Public 0, private 12, personal 20, confidential or restricted 25 |
| Destination | Browser or untrusted 15, sending to another agent 10, other local actions 0 |
| Permission failure | 10 |
| Action | Read 2, visit 4, store 5, retrieve or receive 6, submit 8, send or upload 10 |
| Purpose mismatch | 10 |
| Injection indicator | 15 |
| Identity anomaly | 10 |
| Payload volume | 2 from 1,024 bytes, 5 from 4,096 bytes |

A pending request is scored for its proposed operation. Evaluation of an unapproved or expired request separately includes a permission failure. Hard denials record the available factors at the point of failure. Unknown factors contribute zero. The reason and decision take precedence over the numeric band. A missing identity cannot be attributed to an owner and is not automatically assigned to an audit chain.

| Default band | Requirement |
|---|---|
| 0–24 low | Exact consent, at most 100 uses |
| 25–49 medium | Existing adapter minimization and confirmation checks, at most 10 uses |
| 50–74 high | One use, at most 300 seconds |
| 75–100 critical | Denied |

Administrators can lower thresholds and use caps per account. The policy version and assessment are part of the consent snapshot. Policy changes invalidate previous approvals. Re-request consent after upgrading older snapshots. Example stricter policy JSON for PUT /api/security/policy

```json
{"medium":20,"high":40,"critical":65,"low_uses":20,"medium_uses":3}
```

## Monitoring endpoints

Use a user access token with [Swagger UI](http://127.0.0.1:8000/docs). Monitoring defaults to the signed-in owner. Administrators can supply owner_id for another account on monitoring and policy routes. This does not confer consent approval authority.

| Route | Purpose |
|---|---|
| POST /api/security/evaluate | Provide consent_id and optional purpose or text. Checks a stored request or hypothetical change. Always returns authorized=false. No grant consumption or dispatch. |
| GET /api/security/policy, PUT /api/security/policy | Read rules or apply administrator-only updates. |
| GET /api/security/events, GET /api/security/alerts | Paginated history or non-info events. Filter by agent_id. Events also support exact kind. |
| GET /api/security/risks | Operation assessments with outcome, factors and policy ID. Denied attempts appear in events. |
| GET /api/audit/logs | Newest first. Use before and limit for sequence pagination. |
| GET /api/audit/verify | Validate event linkage, authenticated digests and available independent checkpoints. |
| GET /api/audit/reports | Rolling window, days=1–365, default 30. Current agent counts, request and grant cohorts by creation date, risk, recorded operations and UTC event totals. |

Request bands count scored proposals, excluding critical attempts denied before request creation. The operation mean and peak cover recorded dispatches, including uncertain or blocked outcomes. Blocked transmissions count pre-dispatch consent denials for send, submit and upload. A blocked response does not imply the submission was prevented. Sensitive detection counts cover privacy scan events. No historical metrics are estimated for pre-upgrade events lacking risk metadata.

## Audit guarantees and limits

backend/app/services/audit.py serializes each owner's appends with a PostgreSQL transaction advisory lock. The event and HMAC-SHA-256 link commit together. The digest covers event metadata, sequence, previous digest and log identifiers and timestamps. A separate owner-specific key is derived from STORAGE_KEY. Payloads, submitted text, credentials and model prompts are excluded. Migration 0004 marks preexisting events with legacy=true. Their integrity is only checkable from migration onward.

After commit, a local checkpoint is appended to .local/audit/{owner UUID}.log. Preserve that directory independently of database backups. Verify both valid and fully_checkpointed. A missing or delayed checkpoint reduces coverage. A failed file append logs an error and cannot reverse a committed transaction. Verification scans the owner's history, so run it on demand. The authenticated chain covers events, not every application table. Run scripts/checkpoint-legacy.py before starting the upgraded API to verify and checkpoint preexisting legacy-only streams. It refuses incomplete non-legacy streams. In the development database six streams verified and five migrated streams needed checkpoints. Running the command again added none.

The local runtime uses a development database owner. The files are on the same machine and are not immutable. Host compromise, loss of the signing root or coordinated database and checkpoint rollback are outside this guarantee. Production deployment needs separate migration and application roles, restricted update/delete privileges on audit records, off-host write-protected checkpoints and monitored backup recovery.

Code paths include backend/app/gateway/risk.py for rules, backend/app/gateway/consent.py for transactional enforcement, backend/app/security/identity.py for event writes, backend/app/api/security.py and backend/app/api/audit.py for the API, and backend/migrations/versions/0004_risk_audit.py for the schema baseline.

