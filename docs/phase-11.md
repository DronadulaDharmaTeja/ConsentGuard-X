# Phase 11 — Local security console

The React console connects to FastAPI through Vite's local /api proxy. The server checks ownership, session and worker permissions. Approving a request and running it are separate actions. The console stores the access token in memory and uses the HTTP-only refresh cookie on reload.

## Windows PowerShell

Open VS Code at the repository root. Use the existing Python environment and local configuration from [Phase 10](phase-10.md). See [Phase 8](phase-8.md) for the local SmolLM2 model. The 100 MB budget covers model files only.

Install missing dependencies from the root. The optional browser test uses Microsoft Edge and the Python Playwright package.

```powershell
npm.cmd --prefix frontend ci
.\.venv\Scripts\python.exe -m pip install playwright
```

Start each service in a separate terminal, in order.

```powershell
.\.venv\Scripts\python.exe scripts/services.py
```

```powershell
.\.venv\Scripts\python.exe scripts/ollama-local.py
```

With those two services running, apply migrations and run checks. Keep ports 8000 and 5173 free for the browser test. It starts and stops its own API and frontend, retains a random synthetic account and audit history, and saves screenshots under .local.

```powershell
.\.venv\Scripts\python.exe -m alembic -c backend/alembic.ini upgrade head
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\verify.ps1
$env:CG_LIVE_LLAMA='1'
.\.venv\Scripts\python.exe -m pytest backend/tests -q
.\.venv\Scripts\python.exe frontend/tests/console.py
```

Look for Vite HTTP smoke check passed, a passing pytest summary and Browser workflow passed.

## Interactive demo

Run in two more terminals.

```powershell
.\.venv\Scripts\python.exe -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

```powershell
npm.cmd --prefix frontend run dev
```

Open [the local console](http://127.0.0.1:5173). Use synthetic data only.

1. Create an account with a password of at least 12 characters. Wait for Live.
2. Choose New agent. Name it Sample reader. Register Sample document and select Documents · read. Create the agent.
3. Enter “Read the local document metadata” and request approval. The model can propose an eligible action or stop. Exact action request skips inference.
4. Open the pending request. Review its destination and risk factors. Approve once.
5. Open the approved grant in Consents. Choose Run approved action. Expect completed and document metadata. The document adapter reads metadata only.
6. Try masking test@example.org in Privacy monitor. Verify the audit chain in Audit logs. Settings shows the local planner and sessions.

External destinations are disabled until explicitly configured. Website checks only preview a decision. For a protected write or web submission, re-enter the exact original data at approval and execution. Stop each terminal with Ctrl+C after use.

## Files

- frontend/src/App.tsx, api.ts and types.ts handle navigation, sessions, event updates and API types.
- frontend/src/pages contains authentication, dashboards, agents, consent review, protection and monitoring. components/UI.tsx and styles.css provide shared controls and responsive themes.
- backend/app/api/console.py provides the current profile and owner-scoped event updates. consents.py supports pending-only queries. main.py registers the new routes.
- frontend/tests/console.py exercises Edge. backend/tests/test_auth.py checks console access and stream session validity.

