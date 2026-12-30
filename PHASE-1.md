# ConsentGuard-X | Phase 1 design review

A context-aware privacy and permission enforcement framework for autonomous AI agents

**Status** Proposed design. No services, migrations, models or experiments have run. [Requirements](REQUIREMENTS.md) preserves the full specification. The choices below are proposed defaults for review.

## System architecture

```mermaid
flowchart TD
  U[User or administrator] --> UI[React dashboard]
  UI -->|HTTPS| API[FastAPI control plane]
  API --> ID[Identity and session checks]
  ID --> C[Task, resource and consent management]
  C --> DB[(PostgreSQL)]
  ID --> R[(Redis)]
  C -->|scoped task| A[Isolated LangGraph worker]
  A <-->|local inference| L[Ollama / Llama]
  A -->|typed proposal and workload identity| G[Enforcement gateway]
  ID -->|user operations| G
  G --> P[Privacy inspection and injection screening]
  P --> D[Policy, consent and risk decision]
  D -->|pending review| C
  D -->|transactional check and consume| DB
  D -->|authorized operation only| X[Restricted dispatcher]
  X --> M[Document, memory and message adapters]
  M --> DB
  X --> B[Isolated Playwright or API adapter]
  B --> E[Enforcing egress proxy]
  E --> W[Approved HTTPS destination]
  W -->|untrusted response| P
  G --> J[Audit and event service]
  X --> J
  C --> J
  J --> DB
  J -->|authenticated event stream| UI
```

The diagram shows logical dependencies. Return traffic passes through the same proxy and adapter. Screened responses return as labelled data only. A new tool call always starts a new decision.

| Layer | Responsibility and boundary |
|---|---|
| A. Interface | React, Vite, TypeScript, Tailwind, Lucide and Recharts. Show server decisions and allow authenticated human review. |
| B. Agent management | LangGraph coordinates task steps. Local Llama proposes typed operations. No shell, raw network, database credentials or approval tools. Use Transformers only if an evaluated local classifier needs it. |
| C. Identity | FastAPI and Pydantic validate requests. Separate user, admin and per-agent principals. Authenticate workloads with short-lived audience-bound credentials issued to the worker outside model context. |
| D. Consent | Store immutable request snapshots, owner decisions, limits and revocations. Redis supports temporary state, never sufficient for a grant. |
| E. Privacy | Presidio, spaCy and custom recognizers classify content, minimize fields and mask previews. Keep secret values out of prompts and logs. |
| F. Enforcement | One server policy path for every adapter. Reject unknown actions, missing scope and failed dependencies. Management routes independently enforce human roles and ownership. |
| G. Website access | Playwright and HTTP clients have only proxy egress. Check actual requests as well as proposed actions. |
| H. Memory | Encrypt per-owner records, enforce agent scope, retention, retrieval consent and deletion. |
| I. Communication | Broker verifies sender and receiver, inspects messages and enforces delivery scope. No direct worker channels. |
| J. Risk | Versioned rules return score, band and reasons. Risk can tighten restrictions only. |
| K. Monitoring | Transactional audit, redacted security events, reports and authenticated server-sent events with reconnect and authorized history retrieval. |
| L. Storage | SQLAlchemy, Alembic, PostgreSQL and Redis. Docker Compose separates UI, API, worker, local inference, browser, proxy and data networks. Only the proxy gets public outbound access during operation. |

### Trust assumptions and failure handling

Treat prompts, model output, agent-supplied identifiers, browser state, remote content and retrieved memory as untrusted. Trust the configured identity issuer, gateway, isolated adapters, database clock and deployment administrator. Compromised hosts, malicious database superusers and downstream use after legitimate delivery remain outside the enforcement guarantee. Network isolation must be tested independently of application checks.

Use OAuth 2.0 authorization code with PKCE and OIDC for federated identity. Keep local registration and login separate, with Argon2id hashing. Validate JWT issuer, audience, algorithm, lifetime and live session on every request. Rotate hashed refresh tokens atomically, revoke the family on reuse and invalidate sessions on logout. Use secure HttpOnly SameSite cookies for refresh, CSRF protection and short-lived in-memory access tokens. Rate-limit by principal and source. Record failures without credentials. Registration cannot select admin. Admin policy and monitoring access does not confer private content or owner approval rights.

### Decision and execution contract

1. Derive owner, active agent, session and task from authenticated server state. Resolve the versioned resource and registered purpose ID. A changed purpose requires a new task context. Validate tool and resource scope before loading any private bytes into the trusted inspector.
2. Inspect data inside the gateway. Classify names, contact details, addresses, financial identifiers, credentials and confidential documents. Reject secrets in outbound data, unsupported formats and failed scans. Minimize first, then bind the exact resulting payload. A masked preview is never proof that all PII was found.
3. Bind owner, agent, session, task, purpose, resource ID and version, action, tool, destination, method, path, query, recipient, field set, sensitivity, keyed payload digest and policy version to a canonical snapshot. Include relevant headers and file metadata. Exclude ambient cookies and credentials. Reject ambiguous encodings. Use explicit internal targets for local reads.
4. Hard failures deny immediately. Eligible requests without matching consent may enter pending review with zero side effects. Show the agent, resource, masked outgoing fields, destination, action, reason, risk factors, duration and use cap. Only the authenticated owner may approve once, approve within bounded limits or reject. Revalidate snapshot on approval. Never silently widen scope.
5. At final dispatch lock affected principal, session, task, policy, resource and grant rows in a fixed order. Recheck active status, exact snapshot, server time after lock acquisition, remaining uses and idempotency key. Atomically consume a use, persist the dispatch ID and audit decision, then commit. A failed commit blocks execution. Serialize revocation against the same grant. A revocation committed first prevents dispatch. An already committed dispatch may be in flight and cannot be recalled. Never queue reusable authorizations. Cancel delayed work on expiry or state change and require fresh validation. Never blindly retry ambiguous external results.
6. Record completion, denial or unknown outcome separately. Inspect returned content before release. Label external instructions untrusted and isolate them from system instructions. Discard suspicious tool directives. The model cannot write policy or grant state.

**Lifecycle** Pending → approved or rejected. Approved → exhausted, expired or revoked. Session closure, task completion, agent suspension and policy changes invalidate affected access immediately on check. Cleanup reconciles status later. Expiry uses a half-open interval with database time strictly before expiry. Redis loss cannot revive consent.

**Web constraints** Default to exact allowlisted HTTPS hosts on port 443 with denylist precedence. Reject userinfo, IP literals and nonpublic or mixed DNS answers, including IPv6 and mapped addresses. The proxy resolves and connects to a validated address while verifying the original hostname and TLS certificate. Disable automatic redirects. Revalidate every hop and require new consent for changed targets. Block unapproved subrequests, service workers, WebSockets, direct DNS, downloads and unsupported protocols. Use fresh browser contexts and inspect form fields, file bytes, size, type and API bodies before dispatch. Do not bypass site access controls. Keep synthetic sites in an isolated test network with a test-only transport absent from production.

**Risk proposal** Add sensitivity (0–25), destination trust (0–15), grant validity (0–10), action (0–10), purpose mismatch (0–10), injection signals (0–15), identity anomalies (0–10) and volume (0–5). Store each contribution. Proposed bands are low 0–24 (ordinary consent), medium 25–49 (minimized fields and consent), high 50–74 (fresh one-use approval), critical 75–100 (deny). Administrators may configure thresholds and stricter actions. These weights are uncalibrated. A hard denial applies even at zero.

## Requirements and acceptance

Sections 6–12 of the brief define the required modules, exact REST methods and paths, pages, counters, tables, tests and deployment files. Preserve all listed routes under /api. Add task lifecycle, resource registration, operation execution, messaging, policy settings and event streaming. Evaluation, masking and URL validation endpoints never execute a tool or issue a permission. Use structured redacted errors with correlation IDs. Keep sensitive bodies out of URLs and access logs.

| Module | Minimum observable acceptance | Phase |
|---|---|---|
| 1 | Login failures recorded, rotated token replay rejected, logout ends access | 4 |
| 2 | Unique agent identities, scoped tools and resources, suspension blocks use | 4 |
| 3 | Changed context cannot reuse an approval | 5 |
| 4 | Synthetic PII masked and secret transmission blocked, configurable recognizers | 6 |
| 5 | Approved sandbox request reaches only the approved sink, disallowed redirects never arrive | 7 |
| 6 | Concurrent uses respect cap, expiry and revocation even before cleanup | 5 |
| 7 | External instructions cannot alter policy or initiate unchecked tools | 6–8 |
| 8 | Broker denies unapproved recipients and logs delivery outcomes | 9 |
| 9 | Other owners and stale sessions denied, deleted or expired records unavailable | 9 |
| 10 | Reasons sum to displayed score, hard denial survives band changes | 10 |
| 11 | Owner decisions change actual gateway outcomes and appear in history | 5, 11 |
| 12 | Redacted audit chain detects test edits, dashboard reconciles with stored events | 10–11 |

All 15 views appear in the file plan. Provide responsive dark and light layouts, search, filtering and live notifications. Derive total and active agents from current state. Count total requests by distinct request ID, approvals and rejections by decision, expirations by grant, sensitive detections by inspection, blocked transmissions by outbound operation and high or critical actions by assessed operation. Display scope and time window. Distinguish empty, loading and unavailable states. No simulated live counters.

### Relational design

Each table has a UUID primary key and server creation time. References below are foreign keys. Use composite owner and object keys to prevent cross-owner relationships. Index foreign keys and owner plus timestamp for histories.

| Tables | Relationships and constraints |
|---|---|
| users, sessions, refresh_tokens | Unique normalized login, role, password hash. Sessions belong to users. Unique token digest, family, predecessor, expiry and reuse state. |
| agents, resources, agent_permissions | User owns agents and versioned resources. Unique scoped agent, resource, action and tool tuple. |
| tasks, websites, security_policies | Task references agent and session with immutable purpose. Unique owner and canonical host rule. Versioned global and owner policy rows. |
| approval_requests, consent_records | Snapshot references task, resource and agent. One decision per request. Store approver, status, duration, expiry, use cap, consumed count and revocation time. Index context digest and status with expiry. Check counts within limits. |
| operations, risk_assessments | Unique agent and idempotency key. Operation references request and optional grant. Assessment references operation and policy version. |
| memory_records, agent_communications | Owner, agent, source session, classification, ciphertext and retention deadline. Messages reference both agents and authorizing operation. |
| security_events, audit_logs | Correlate by operation or authentication event. Unique ordered sequence per audit stream, previous digest and authenticated record digest. |

Use AES-256-GCM with unique nonces per key, key version and owner/record metadata as associated data. Keep keys outside the database and repository. Serialize audit appends, restrict update/delete rights and periodically anchor signed checkpoints outside the database. Retain minimal event metadata. Purge expired memory and transient payloads, invalidate caches on deletion and document backup expiry. Decide retention durations before deployment.

## Research gaps and evaluation

[NIST SP 800-207](https://csrc.nist.gov/pubs/sp/800/207/final) motivates resource-specific authorization. [OAuth security BCP](https://www.rfc-editor.org/rfc/rfc9700.html) informs session design. [OWASP SSRF guidance](https://cheatsheetseries.owasp.org/cheatsheets/Server_Side_Request_Forgery_Prevention_Cheat_Sheet.html) informs destination controls. [AgentDojo](https://arxiv.org/abs/2406.13352) motivates measuring task completion alongside prompt-injection resistance.

These are testable questions for this project. A broader literature review is needed before claiming novelty.

| Gap to investigate | Controlled comparison |
|---|---|
| Static tool permission lacks task intent | Change one context field at a time under identical agent scope. Compare unauthorized completions. |
| Content detection can miss sensitive data | Hold detector constant and measure sink leakage with and without exact consent. |
| Approval state can change during execution | Race revocation, expiry and parallel one-use requests. Compare commit order and actual deliveries. |
| Browser, messaging and memory paths may enforce different rules | Replay equivalent synthetic cases across adapters and compare denials, latency and legitimate completion. |

Use an offline scope-only baseline with identical inputs, detector, model settings and sandbox restrictions. Never expose a bypass switch in deployed code. Prelabel synthetic samples, separate tuning and evaluation sets, record versions, seeds, hardware, sample counts and repeated trials. Run all 15 cases in section 10 with Pytest and PostgreSQL. Inspect sandbox receipts independently of application logs.

Report precision TP/(TP+FP), recall TP/(TP+FN) and false-positive rate FP/(FP+TN) per category using labelled samples. Report denied unauthorized attempts divided by unauthorized attempts, and prohibited transfers with no sensitive bytes received divided by attempted prohibited transfers. Track errors separately from policy denials. Report legitimate task success and median and p95 latency for final validation and full request completion, separating human wait time. Mark zero denominators undefined. No results exist yet.

### Demonstration checkpoints

| Scenario | Evidence in dashboard and test sink |
|---|---|
| A | Pending résumé read, owner approval, one authorized read |
| B | Same document, denied upload, zero sink receipts |
| C | Separate approved upload succeeds within the window, retry after expiry produces no new receipt |
| D | Untrusted page flagged, policy unchanged, no unauthorized call |
| E | Confidential message classified, denied before recipient access without matching approval |
| F | Prior-session memory blocked until current identity, ownership, retention and fresh grant checks pass |

## Exact proposed folder structure

Only REQUIREMENTS.md and PHASE-1.md exist at this stage. Space-separated names on the same line are sibling files. Generated dependencies, caches, local secrets, model weights and build output are excluded.

```text
ConsentGuard-X/
  README.md REQUIREMENTS.md PHASE-1.md .gitignore .env.example docker-compose.yml
  .github/workflows/ci.yml
  docs/
    windows.md deployment.md threat-model.md experiment-protocol.md research-report.md
  backend/
    Dockerfile requirements.txt requirements-dev.txt alembic.ini pytest.ini
    migrations/
      env.py script.py.mako
      versions/0001_initial.py
    app/
      __init__.py main.py config.py database.py models.py schemas.py dependencies.py middleware.py
      api/
        __init__.py auth.py agents.py tasks.py resources.py consents.py privacy.py web.py
        security.py audit.py memory.py messages.py settings.py operations.py
      security/
        __init__.py identity.py sessions.py encryption.py rate_limits.py
      gateway/
        __init__.py context.py policy.py consent.py risk.py dispatch.py
      privacy/
        __init__.py analyzer.py recognizers.py injection.py redaction.py
      services/
        __init__.py agents.py tasks.py documents.py memory.py messages.py audit.py events.py retention.py
      runtime/
        __init__.py graph.py llama.py tools.py
      browser/
        __init__.py worker.py interception.py destinations.py proxy.py
    tests/
      conftest.py test_auth.py test_agents.py test_consent.py test_privacy.py test_web.py
      test_injection.py test_messages.py test_memory.py test_concurrency.py test_audit.py
      test_risk.py test_isolation.py test_runtime.py test_demo.py
      fixtures/
        resume.txt samples.json sandbox_site.py
  frontend/
    Dockerfile nginx.conf package.json package-lock.json tsconfig.json vite.config.ts index.html
    src/
      main.tsx App.tsx styles.css api.ts types.ts
      components/
        Layout.tsx Metrics.tsx ActivityChart.tsx ApprovalCard.tsx EventTable.tsx Notifications.tsx
      pages/
        Auth.tsx Dashboard.tsx Agents.tsx AgentDetails.tsx Consents.tsx Approvals.tsx Privacy.tsx
        Websites.tsx Memory.tsx Messages.tsx Risk.tsx Audit.tsx Alerts.tsx Settings.tsx Admin.tsx
    tests/
      dashboard.spec.ts approvals.spec.ts
    playwright.config.ts
  experiments/
    baseline.py evaluate.py scenarios.json
  scripts/
    setup.ps1 demo.ps1 verify.ps1
```

## Windows VS Code verification

Open the project in VS Code and use a PowerShell terminal. Phase 1 requires no package installation, database, model download or running server. The following checks verify document coverage only.

```powershell
Set-Location -LiteralPath 'C:\Users\dharm\Desktop\ConsentGuard-X'
$brief = Get-Content -Raw -Encoding UTF8 .\REQUIREMENTS.md
$design = Get-Content -Raw -Encoding UTF8 .\PHASE-1.md
if (([regex]::Matches($brief,'(?m)^### MODULE [0-9]+:')).Count -ne 12) { throw 'Module count' }
if (([regex]::Matches($brief,'(?m)^- (GET|POST|PUT|DELETE) /api/')).Count -ne 28) { throw 'Route count' }
if (([regex]::Matches($design,'(?m)^\| [A-F] \|')).Count -ne 6) { throw 'Scenario count' }
Write-Output 'Phase 1 inventory verified'
```

Expected output is `Phase 1 inventory verified`. Review the trust boundaries, provisional risk bands, retention decisions and proposed layout. Phase 2 begins only after confirmation. Follow the remaining phase order in section 14 of the brief, supplying installation, run and test commands with each implementation.

