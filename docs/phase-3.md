# Phase 3 | Local storage and FastAPI

Historical snapshot. Use [Phase 4](phase-4.md) for the current revision and test counts.

The backend now exposes liveness and readiness. No agent or user routes are enabled. The PostgreSQL schema stores application state. Redis is ephemeral. This Windows configuration is only for isolated development with synthetic data. The local PostgreSQL bootstrap account owns the cluster. Separate migration and least-privilege runtime roles before deployment.

## Terminal 1 in VS Code

After [Phase 2 setup](windows.md), run from the workspace root in PowerShell.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\install-services.ps1
.\.venv\Scripts\python.exe scripts/services.py
```

The installer skips existing binaries. It uses the npm lock under scripts/postgres for the x64 PostgreSQL distribution (package 19.0.0-beta.20, executable reports 19.0) and checks the SHA-256 of the community Redis Windows 8.12.2 MSYS2 archive. Windows ARM64 requires x64 emulation. No system service is installed.

Wait for “Local PostgreSQL and Redis ready”. Keep this terminal open. The launcher creates .local/pg, .local/pgpass, .local/redis.conf and a root .env if absent. Protect these local files. An existing .env or environment variable can point elsewhere, so verify the target before migrating. Loopback ports are 15432 and 16379. Review .local/postgres.log and .local/redis.log if startup fails.

## Terminal 2 in VS Code

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini current
& $python -m alembic -c backend/alembic.ini check
& $python -m pytest backend/tests -q
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Expect revision 0001 (head), no new upgrade operations and 11 passing tests. Tests use rolled-back PostgreSQL records and a temporary Redis key. Two simulated outages verify HTTP 503 response redaction. Stop Uvicorn first with Ctrl+C, then stop terminal 1 with Ctrl+C. PostgreSQL persists and Redis resets.

## Terminal 3

```powershell
Invoke-RestMethod http://127.0.0.1:8000/api/health/live
Invoke-RestMethod http://127.0.0.1:8000/api/health/ready
```

Expect alive and ready. [Swagger UI](http://127.0.0.1:8000/docs) loads external documentation assets. [OpenAPI JSON](http://127.0.0.1:8000/openapi.json) is local.

## Files and maintenance

Under backend, app/config.py loads settings, app/database.py builds clients, app/models.py defines 17 SQLAlchemy Core tables and app/main.py owns FastAPI lifespan and probes. migrations/env.py loads metadata, migrations/versions/0001_initial.py freezes the initial schema and tests/test_storage.py checks integration. Update the readiness revision with subsequent migrations. Do not downgrade a populated database without a backup. Future phases must enforce authorization, encryption, audit integrity and retention in application code.

