# Phase 7 | Restricted website gateway

The backend performs a single authorized HTTPS request. Playwright renders returned HTML in a fresh offline Edge context on Windows. The browser never receives network access to the target site. Website data is untrusted text. No live websites are required for the demonstration.

## Windows VS Code runbook

For new installations follow the [Phase 4 setup](phase-4.md) to initialize the virtual environment, PostgreSQL and Redis. On Windows ARM64 the tested combination uses Playwright 1.66.1 and installed Microsoft Edge. The non-Windows branch expects Playwright Chromium and was not tested here.

Terminal 1 updates the existing Phase 6 environment and runs the local databases.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r backend/requirements-dev.txt -c backend/windows-arm64.lock
& $python -m pip check
& $python scripts/services.py
```

Terminal 2 runs the sandbox demonstration, regression suite and API.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini check
& $python -m pytest backend/tests/test_web.py backend/tests/test_tls.py -v
& $python -m pytest backend/tests -q
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Expect revision 0002, 31 gateway and TLS cases, and 80 tests overall. Stop Uvicorn, then the services, with Ctrl+C. Review the [local API schema](http://127.0.0.1:8000/docs) while running.

## Deployment and owner controls

The WEB_ENDPOINTS environment setting defaults to an empty JSON array. Only the deployment operator can configure exact, trusted endpoints. Leave it empty for tests. The following example is illustrative and uses a reserved example domain.

```dotenv
WEB_ENDPOINTS=["https://portal.example/apply"]
```

Restart after configuration. Require a lowercase ASCII host, explicit slash, HTTPS port 443 by default and a simple path. Credentials, IP literals, explicit ports, query strings, fragments, encoded paths, internationalized labels and ambiguous separators are rejected. Use public, non-sensitive URL paths and filename labels. Avoid endpoints that perform unintended actions on GET. Configure only sites where automated access is authorized.

| Route under /api/web | Credentials | Effect |
|---|---|---|
| GET /rules | Owner | List personal website rules. |
| PUT /rules | Owner | Set host and rule (allow or deny). Only deployment hosts are eligible. Changing a rule invalidates old grants. |
| POST /validate-url | Owner | Check url, rule and resolved addresses. Always returns authorized=false. |
| POST /inspect-submission | Owner | Check url, action and payload without sending it. |
| POST /access-request | Worker | Create a pending request bound to an active task and exact permission. |
| POST /execute | Worker | Resubmit the original request with consent_id and a fresh UUID idempotency_key. |

Use the [Phase 5 flow](phase-5.md) with an active assistant, tool browser, action visit, submit or upload, and an exact destination. For submissions and uploads the resource classification must be public. Submit the task_id, resource_id, purpose, tool, action, destination and optional payload. Payload examples follow.

| Action | Payload |
|---|---|
| visit | Omit payload for GET |
| submit | `{"format":"form","fields":{"note":"blue folder"}}` |
| submit | `{"format":"json","fields":{"note":"blue folder"}}` |
| upload | `{"format":"text","filename":"sample.txt","content":"Public sample"}` |

Review GET /api/consents with owner credentials. History includes the method, format, field names, filename, byte count and keyed fingerprint. Raw submitted values are excluded. For a POST action the owner must independently confirm the intended values at POST /api/consents/{consent_id}/approve. Do not approve data whose contents are unknown. For example, a form approval body is

```json
{"duration_seconds":60,"max_uses":1,"confirmed_payload":{"format":"form","fields":{"note":"blue folder"}}}
```

A visit accepts the normal empty approval object. Execution repeats privacy, permission, destination, DNS and payload checks. The worker cannot approve its own request. A committed dispatch consumes a use even if the response is withheld or fails. Check agent activity before considering a new request. A response block cannot undo an already delivered submission.

## Implementation boundaries

- backend/app/browser/destinations.py checks exact URLs, owner rules and every DNS answer. backend/app/browser/proxy.py pins a checked address while verifying TLS against the original hostname. It never follows redirects. Even an eligible new URL requires separate consent.
- backend/app/browser/interception.py constructs form, JSON and UTF-8 multipart bodies. Limits are ten string fields of 1,000 characters each or one inline .txt file of at most 12,000 characters. Encoded bodies cannot exceed 48,000 bytes. No filesystem paths, binary documents, credentials, custom headers or cookies are accepted. Detectors can miss sensitive data. Use synthetic public inputs.
- backend/app/browser/worker.py intercepts an offline synthetic navigation, disables scripts, blocks service workers and denies other requests. The API returns screened text only. Attachments, compressed responses, unsupported media types and responses above 12,000 bytes are withheld. Login automation, dynamic site interaction and downloads are outside this adapter.
- backend/app/api/web.py and backend/app/gateway/consent.py connect proposals and operations to the existing owner and worker roles. Security events correlate dispatch and outcome with an operation ID. The in-process broker is an application control. Independent network isolation is still needed before deployment.
- backend/tests/test_web.py uses an in-memory HTTP sink, controlled DNS results, real PostgreSQL and Redis, and a real offline Edge render. backend/tests/test_tls.py uses ephemeral certificates and a socket pair to verify hostname handling and rejection of mismatches. No public website or third-party API was used to validate delivery.

