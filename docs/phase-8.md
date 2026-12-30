# Phase 8 | Local agent planning and consent

The agent plans one action per call. LangGraph invokes SmolLM2 locally and validates its proposed action. The API reconstructs the context from authenticated records, submits a pending approval and ends the planning request. The owner decides separately. A worker can resume using the stored request ID. PostgreSQL stores the checkpoint, so no Python thread waits for a human decision.

## Windows ARM64 setup

Run in VS Code PowerShell from the project root. A fresh checkout also needs Python, Node, Edge and the [database service installation](phase-4.md). The scripts below use the existing .venv and local database setup. No system-wide Ollama installation or cloud API key is needed.

First-time installation only

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r backend/requirements-dev.txt -c backend/windows-arm64.lock
& $python -m pip check
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\install-ollama.ps1
& $python scripts/ollama-local.py --pull
```

The installer verifies the [official Windows ARM64 archive](https://github.com/ollama/ollama/releases/tag/v0.40.26) against the release checksum. The launcher fetches [SmolLM2 135M Instruct Q4_0](https://ollama.com/library/smollm2:135m-instruct-q4_0) with Ollama. Allow space for the archive, extracted runtime and model. Do not distribute model files with the repository. The model tag can change on a later pull. Only use --pull to install or deliberately update the model.

### Terminal 1 | Local inference

If the first-time command is already running, leave it open. Otherwise start from the cached model.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/ollama-local.py
```

Wait for the ready message on port 11439. The daemon binds to 127.0.0.1 and has its own ignored home, log and model directory under .local. Keep this unauthenticated port private. Local users and other processes on the same host are within the trust boundary.

### Terminal 2 | PostgreSQL and Redis

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
.\.venv\Scripts\python.exe scripts/services.py
```

### Terminal 3 | Tests and API

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini check
$env:CG_LIVE_LLAMA = '1'
& $python -m pytest backend/tests -q
Remove-Item Env:CG_LIVE_LLAMA
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Revision 0002 remains current. CG_LIVE_LLAMA is the original test flag name and now enables the configured SmolLM2 model. Without CG_LIVE_LLAMA the suite skips the real inference case and uses controlled model responses for negative tests. To run just the real inference test with the flag set, use `& $python -m pytest backend/tests/test_runtime.py::test_live_llama -v`.

### Terminal 4 | Interactive demonstration

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\agent-demo.ps1
```

The demonstration creates a synthetic user, reader, resource and task. It shows the stored approval context. Type APPROVE to grant a single local metadata read for up to 60 seconds. Any other response rejects. A model stop produces no proposal. The script logs out and retains synthetic history. No actual résumé file is opened. Stop the API, database launcher and model launcher with Ctrl+C after use.

## API and trust boundaries

| Endpoint | Caller | Contract |
|---|---|---|
| GET /api/runtime/status | Owner | Check the configured tag in the local model list. This does not verify generation. |
| POST /api/runtime/plan | Worker | Supply task_id and resource_id. Optionally provide an approved endpoint candidate and payload as destination and payload. Returns stopped or pending with consent_id, tool and action. |
| POST /api/consents/{id}/approve or reject | Owner | Review the stored proposal first. The [Phase 7 exact payload confirmation](phase-7.md) applies to outbound POST requests. |
| POST /api/runtime/resume | Worker | Supply consent_id and a fresh UUID idempotency_key. For web submissions repeat the original payload. The server reconstructs the approved context. |

The planner receives the screened task purpose and permitted action names. It sees no user tokens, submitted field values, raw file contents or browser responses. The prompt does not grant authority. The local model can choose read, visit, submit or upload when available, or stop. Unsupported choices, extra properties, incomplete responses and tool-call objects are rejected. A busy or unavailable model yields HTTP 503 without a fallback provider.

Only the existing backend adapters execute operations. Website access stays disabled by default. Owner approval is required for every new context. Worker identity is rechecked after inference and again at resume. Existing scope, expiry, revocation and use-limit checks remain active. After worker token expiry, obtain a replacement from the same active owner session. Agent activity is available through GET /api/agents/{agent_id}/activity. The returned website text is untrusted and never triggers another graph step.

## Code map

| Path | Role |
|---|---|
| backend/app/runtime/graph.py | Bounded LangGraph proposal and validation nodes with tracing disabled |
| backend/app/runtime/llama.py | Fixed loopback transport, [structured output](https://docs.ollama.com/capabilities/structured-outputs), timeout and strict parser |
| backend/app/runtime/tools.py | Database-scoped choices, operation construction and gateway resume |
| backend/app/api/runtime.py | Authenticated API, post-inference revalidation and activity events |
| backend/tests/test_runtime.py | Approval, denial, scope, suspension, revocation and optional real inference |
| backend/tests/test_llama.py | Malformed model outputs and provider failure |
| backend/tests/test_web.py | Isolated submission with a synthetic malicious response |

This is a bounded single-step workflow. Multi-agent communication and persistent agent memory are separate Phase 9 features. OS-level sandboxing of the runtime is still deployment work.

## Storage and verification

The project now uses smollm2:135m-instruct-q4_0, selected in backend/app/runtime/model.py. The local model directory including its manifest measured 91,744,311 bytes after cleanup. Ollama itself occupies about 628 MB separately. The 100 MB cap is for model storage only. The launcher checks the reported model size on startup after any requested pull. The verified model manifest SHA-256 is 045452856d4fc40b3644c8c9552c063c52f1929a0365e488ff71d5ed91ff3c8e.

All 95 backend tests passed with live inference enabled. The live case used a synthetic local document metadata task and tested denial before approval, a single approved read and denial on reuse. This verifies the workflow, not general reasoning accuracy. Other tests use controlled responses. Use the cached start command for normal operation.
