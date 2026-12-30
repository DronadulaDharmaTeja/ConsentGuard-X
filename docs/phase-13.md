# Phase 13 | Docker Compose deployment

This is a single-host deployment for synthetic data. Offline checks passed on Windows ARM64. Docker Desktop could not start its Linux engine on this machine. Image availability, target CPU support, container builds, health checks, Linux browser sandbox support and the live proxy path remain unverified. Do not treat this configuration as a production acceptance test.

## Layout

- Dockerfile builds the non-root Python API with the locked direct requirements, spaCy English model and Playwright Chromium headless shell. The migration job uses the same image.
- frontend/Dockerfile builds the React application using npm ci. frontend/nginx.conf serves the assets and forwards /api/ including the unbuffered event stream.
- docker-compose.yml exposes only 127.0.0.1:8080. PostgreSQL, Redis, Ollama, migrations and the API use an internal network. The UI joins that network and an edge network. Outbound website access is disabled.
- Named volumes persist PostgreSQL, Redis and audit checkpoints. This database starts independently of the native Windows setup. No existing accounts are copied.
- scripts/compose-init.py checks the model manifest and SHA-256 hashes, enforces the decimal 100 MB directory budget, creates separate random credentials once, and validates the effective configuration. It does not start Docker. The two .dockerignore files keep local data and credentials out of image build inputs.

## Offline verification in VS Code

From the project root use Python 3.11 or later, Docker Compose and the existing [local SmolLM2 model](phase-8.md). The preflight requires only the Python standard library. For a new checkout follow [Windows setup](windows.md). On this machine the per-user installation needs its command directory on the current shell path.

```powershell
$env:Path = "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin;$env:Path"
.\.venv\Scripts\python.exe scripts/compose-init.py
docker-compose --env-file .local/compose.env config --quiet
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
```

Expected results include a verified model directory (91,744,311 bytes here), offline configuration confirmation, exit code zero from config and a Vite production build. The model budget excludes images, application dependencies and database storage. Ollama reads .local/models directly without a second model download. Use [Phase 12](phase-12.md) to reproduce native regression tests. The latest run passed 121 tests.

Protect .local/compose.env with account-only file permissions and a separate encrypted backup. Do not share expanded Compose output. Anyone with Docker administration privileges can inspect container environment variables. The native .env is separate. If an existing deployment loses its credentials, restore its original file before running initialization. Newly generated keys cannot decrypt existing records.

## Live deployment when the engine is available

These commands require a working Linux container engine and network access for image and dependency downloads. Run from the repository root after preflight. If using a standard Docker CLI installation, replace docker-compose with docker compose.

```powershell
docker info --format '{{.OSType}}/{{.Architecture}}'
docker-compose --env-file .local/compose.env build api ui
docker-compose --env-file .local/compose.env up -d --no-build
docker-compose --env-file .local/compose.env ps -a
docker-compose --env-file .local/compose.env logs --tail 40 migrate
Invoke-RestMethod http://127.0.0.1:8080/api/health/live
Invoke-RestMethod http://127.0.0.1:8080/api/health/ready
```

Expect the migration job to exit with code 0 and the remaining five services to become healthy. Wait for startup before testing. The two HTTP responses should report alive and ready. Open [the console](http://127.0.0.1:8080) and repeat the [Phase 11 demo](phase-11.md) with a fresh synthetic account. Verify Live, reload, planner status, approval, execution and audit verification. Restart the stack and verify the same account and audit history persist.

```powershell
docker-compose --env-file .local/compose.env down
docker-compose --env-file .local/compose.env up -d --no-build
```

Use down alone to stop. Avoid deleting volumes. On failure check ps -a and the relevant service logs locally. If the model is unhealthy, verify the read-only mount and manifest before changing the service. Keep the Chromium sandbox enabled. If the target host blocks its user namespaces, keep HTML rendering disabled until an isolated, tested browser runtime is available.

## Production rollout checklist

1. Stage the target architecture first. Review and scan the images, record tested digests, pin those digests before promotion and verify dependency provenance. Restrict Docker access. Use managed secrets for a shared deployment.
2. Keep port 8080 loopback-only. Terminate HTTPS on a trusted host reverse proxy, preserve Host, disable buffering for /api/security/stream and use a timeout above 60 seconds. Restrict access to approved users. Current source throttles see the internal proxy address, so enforce per-client limits at the edge. Do not trust arbitrary forwarded headers.
3. Before upgrades stop writes and take coordinated PostgreSQL, Redis and audit backups. Store the matching storage key separately. Test restoration on an isolated host. Keep the previous image digests and matching data snapshots. Roll back by restoring the matched set if migrations are incompatible.
4. Run the live checks and security scenarios before admitting traffic. Monitor health, storage, checkpoint failures and repeated authorization denials. Keep external website rules empty for this isolated deployment.

