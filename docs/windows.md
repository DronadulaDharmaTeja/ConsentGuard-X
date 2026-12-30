# Phase 2 | Windows development environment

Open the ConsentGuard-X folder in VS Code and select Terminal → New Terminal → PowerShell. Tested on Windows ARM64 with Python 3.14.7, Node 26.13.0 and npm 11.17.0. Use python directly because the installed py launcher points to a missing executable. Select .venv/Scripts/python.exe as the VS Code interpreter after setup.

## Install and verify

```powershell
Set-Location -LiteralPath 'C:\Users\dharm\Desktop\ConsentGuard-X'
python --version
node --version
npm.cmd --version
git --version
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\setup.ps1
```

The setup script creates the root virtual environment if absent, installs backend/requirements-dev.txt and backend/requirements.txt under backend/windows-arm64.lock constraints, replaces frontend/node_modules using frontend/package-lock.json and runs verification. No activation or machine-wide policy changes are needed. The pg8000 driver supports the planned SQLAlchemy PostgreSQL connection without a native Psycopg binary.

## Run locally

```powershell
npm.cmd --prefix frontend run dev
```

Open http://127.0.0.1:5173/ for the ConsentGuard-X development screen. Stop with Ctrl+C. A busy port causes an explicit failure. The frontend entry point is frontend/src/main.tsx, the screen is frontend/src/App.tsx and Tailwind loads through frontend/src/styles.css and frontend/vite.config.ts.

## Repeat checks without reinstalling

```powershell
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File .\scripts\verify.ps1
```

Expect no broken Python requirements, seven passing tests from backend/tests/test_environment.py, a successful TypeScript and Vite build in frontend/dist and “Vite HTTP smoke check passed” from frontend/tests/smoke.mjs. The temporary server closes automatically. These checks cover module loading, driver initialization, compilation and local HTTP responses. They do not connect to a database or exercise a rendered browser session.

## Scope

The folder tree follows PHASE-1.md. Empty directories use .gitkeep and Python packages use __init__.py. Implementation files arrive with their respective phases. The root .env.example contains empty connection settings. Keep real settings in ignored .env files. No secrets are needed here.

Database services, migrations and FastAPI startup belong to Phase 3. Docker and Ollama were unavailable on PATH during setup. Provision service runtimes before their integration tests. Install privacy, model and browser packages in their respective phases after platform compatibility checks. Git is local only.

