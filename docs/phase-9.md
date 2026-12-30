# Phase 9 | Encrypted memory and agent messages

The backend supports private text memories and a same-owner message broker. SmolLM2 proposes one scoped action at a time. It never receives stored content or message bodies. A successful read returns authenticated plaintext to the authorized worker as untrusted_text. The worker must treat this as data and must not reuse it as system instructions.

## Windows VS Code runbook

For a fresh installation follow the [database setup](phase-4.md) and [local model installation](phase-8.md). Existing Phase 8 installations need no new packages or model downloads. Start each PowerShell terminal in the project root.

### Terminal 1 | Storage

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/services.py
```

Restart this launcher if it was running before Phase 9. It calls scripts/init-key.py to add a random 32-byte STORAGE_KEY in the ignored .env. Keep this key private and back it up separately from the database. If configuring services manually, populate .env with database and Redis settings first and run `.\.venv\Scripts\python.exe scripts/init-key.py` once. A lost key makes earlier ciphertext unreadable. Restore the matching key before starting against an existing encrypted database.

### Terminal 2 | Cached local model

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/ollama-local.py
```

Wait for smollm2:135m-instruct-q4_0 on port 11439.

### Terminal 3 | Migration, tests and FastAPI

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini current
& $python -m alembic -c backend/alembic.ini check
$env:CG_LIVE_LLAMA = '1'
& $python -m pytest backend/tests -q
Remove-Item Env:CG_LIVE_LLAMA
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Migration 0003 adds required resource and operation links. Both protected tables were empty on the verified Phase 8 installation. A custom installation with preexisting rows needs an ownership and provenance backfill before these non-null constraints are applied. Do not discard existing records to force migration.

Expected results are revision 0003 (head), no new upgrade operations and 104 tests passed with live inference. CG_LIVE_LLAMA is the existing flag for the configured model. To isolate Phase 9, run `& $python -m pytest backend/tests/test_protected.py -v` with the flag set.

### Terminal 4 | Interactive synthetic demonstration

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\protected-demo.ps1
```

Review each proposed step. Type APPROVE at each of the four prompts to store, retrieve, send and receive. Any other response rejects the current request and stops the walkthrough. Each grant permits one use within 60 seconds. The record retention period is 300 seconds. Expect “Verified both protected round trips.” The script requests deletion of the records and logs out. Synthetic accounts, tasks, consent metadata and event history remain. Stop the API, model and database launchers with Ctrl+C.

## API usage

[OpenAPI](http://127.0.0.1:8000/docs) exposes request schemas. Give an active assistant only the required action scopes on the same resource. Use separate worker tokens for sender and recipient.

| Worker endpoint | Tool and action | Destination | data object |
|---|---|---|---|
| POST /api/memory/store | memory / store | local | text and retention_seconds |
| POST /api/memory/retrieve | memory / retrieve | local | record_id |
| POST /api/messages/send | messages / send | Exact recipient agent UUID | text and retention_seconds |
| POST /api/messages/receive | messages / receive | local | record_id |

For direct requests, send task_id, resource_id, purpose, tool, action, destination and data to POST /api/consents/request. The owner reviews GET /api/consents. For writes the owner supplies confirmed_text with the exact value to POST /api/consents/{id}/approve. For reads approve the specific record with an empty object or [bounded grant](phase-5.md). Execute with the same context and data plus consent_id and a fresh UUID idempotency_key.

For planning, POST /api/runtime/plan takes task_id, resource_id, data and optional recipient_id for sending. After approval, POST /api/runtime/resume accepts consent_id, a fresh idempotency_key and the original data. The model only sees a screened task purpose and action names. Secrets and suspicious instructions are denied. Personal and confidential text require explicit approval. Use synthetic text of 1–12,000 characters. Retention is 1–604,800 seconds.

Owners can inspect metadata with GET /api/memory and GET /api/messages, and delete records with DELETE /api/memory/{id} or DELETE /api/messages/{id}. Reads check expiry immediately. The existing background sweep removes expired rows every minute while FastAPI runs. Deletion covers active database rows. It cannot remove earlier copies from backups or a recipient. A new session requires a new task and approval for the same memory owner and agent. Sending creates an encrypted record. Receiving requires a separate, active recipient scope and approval. New recipient generations cannot access messages addressed to previous generations.

## Implementation and limits

- backend/app/security/encryption.py uses AES-256-GCM with random 96-bit nonces and separate HKDF-derived per-owner keys for storage and consent fingerprints. Authenticated metadata binds the table, owner, agent, recipient, record, session, resource, operation, classification, expiry and key version.
- backend/app/services/protected.py validates roles through scoped gateway checks, inspects text, checks the recipient, encrypts writes and verifies reads. backend/app/gateway/consent.py commits operations, events and usage together. A failed authentication tag blocks release and rolls back consumption.
- backend/app/api/protected.py exposes scoped operations and owner deletion. backend/app/runtime/tools.py integrates the planner. backend/app/gateway/expiration.py handles cleanup and invalidated approvals.
- backend/migrations/versions/0003_protected_records.py and backend/app/models.py define the storage relationships. backend/tests/test_protected.py exercises isolation, fresh consent, tamper detection, expiry, deletion, delivery and live inference.

Only text bodies are encrypted. Routing, classification and approval metadata remain queryable. Avoid private information in labels. This development setup uses one master-key version in a local file. Managed key custody, rotation, backup policy and independent security review remain deployment work. The tests use synthetic text and are not evidence of production readiness.

