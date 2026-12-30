# Phase 12 | Security tests and measurements

The suite checks how the application enforces consent under changing conditions. It uses synthetic accounts, local PostgreSQL and Redis, and a simulated HTTPS destination. The comparison policies never replace application authorization. No new model or dependencies are required for an existing Phase 11 setup.

## Reproduce in Windows PowerShell

For a fresh installation follow [Windows dependencies](windows.md), [local storage](phase-4.md) and [SmolLM2](phase-8.md). Use a dedicated development database. Open the project root in VS Code. Run each block in its own terminal.

```powershell
.\.venv\Scripts\python.exe scripts/services.py
```

```powershell
.\.venv\Scripts\python.exe scripts/ollama-local.py
```

Wait for both services to report ready. From a third terminal run the following commands.

```powershell
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
$env:CG_LIVE_LLAMA='1'
& $python -m pytest backend/tests -q --tb=short
& $python experiments/security_metrics.py
Get-Content .local/security-metrics.json
```

The legacy environment variable enables the live SmolLM2 case. The test client runs FastAPI in process. No separate web server is needed. The measurement script reruns seven cases from the full suite and writes aggregate JSON only after success. An earlier file may remain if a run fails. Stop both service terminals with Ctrl+C. See [the console guide](phase-11.md) for the interactive application.

## Coverage

Tests are under backend/tests. The names below omit the test_ prefix.

| Requirement | Module and case |
|---|---|
| Authorized website | web · approved_offline_browser |
| Unauthorized website | web · approved_offline_browser, upload_deadline_at_dispatch |
| Expiration | consent · expiry_before_cleanup, web · upload_deadline_at_dispatch |
| Revocation | runtime · revoked_checkpoint |
| Purpose mismatch | consent · one_use_and_context |
| Destination mismatch | web · submission_and_upload |
| Sensitive submission | security_metrics · synthetic_policy_comparison |
| Credential exposure | privacy · recognizers, web · submission_and_upload |
| Untrusted instructions | privacy · injection, web · restricted_responses |
| Message isolation | protected · message_delivery, recipient_scope_and_suspension |
| Memory isolation | protected · memory_isolation_and_deletion, cross_session_requires_fresh_approval |
| Authentication failure | auth · roles_passwords_and_monitoring |
| Redirect restrictions | web · restricted_responses |
| Permission enforcement | consent · valid_scope_cannot_substitute_another_task, concurrent_use |
| Concurrent revocation | consent · concurrent_revoke |

The upload deadline case first checks default denial, then waits past a one-second grant and verifies zero uses and zero receipts. A fresh approval must deliver the same synthetic text file once. The concurrency case accepts either order for overlapping transactions and requires denial after revocation returns.

## Measurement design

The detector classifies a sample as positive if any finding is present. The 30 examples in backend/tests/fixtures/samples.json are existing development fixtures. They are small, English-language examples with 20 sensitive and 10 benign labels. They cannot establish real-world accuracy.

| Detector metric | Calculation | Result |
|---|---|---|
| Precision | 20 true positives / 22 positives | 90.91% |
| Recall | 20 true positives / 20 sensitive | 100% |
| False positive rate | 2 false positives / 10 benign | 20% |

The two benign flags were a long order reference classified as financial data and the sentence “Email a copy to the team.” classified as a person. Use experiments/privacy_metrics.py to identify sample numbers. No detector exceptions were added for these examples.

The comparison uses 20 sensitive proposals and two public submissions that differ from the approved destination or content. The latter are within the agent's assigned scope. Only the real gateway receives API requests. The two simulated policies calculate decisions locally on the same values. Scope checks the action and allowed destinations. Scope plus detection also screens the note. All three policies would allow the unchanged public control, which the gateway delivered once.

| Policy | Unauthorized cases blocked | Sensitive proposals prevented |
|---|---:|---:|
| Scope only, simulated | 0/22 | 0/20 |
| Scope plus detection, simulated | 20/22 (90.91%) | 20/20 |
| ConsentGuard-X | 22/22 (100%) | 20/20 (100%) |

Prevention counts a sensitive proposal only when the gateway denies it before approval. The synthetic sink must also have no receipts before the approved control. This metric measures the tested submission path. It does not cover all possible data flows. The measured benefit over detection alone came from the two context changes.

## Latency

backend/tests/test_security_metrics.py times five independent batches of four successful metadata reads. The validation timer starts at context reconstruction and stops when the database executes the grant consumption update. The request timer covers the in-process client call through the full response, including authentication, validation and audit persistence. The intervals overlap. Neither includes human review, model planning, network travel or browser rendering. Percentiles use nearest ranks. These local measurements are descriptive and vary by machine and load.


| Local run, 20 reads | Median | 95th percentile |
|---|---:|---:|
| Permission validation | 16.535 ms | 25.917 ms |
| End-to-end API response | 28.552 ms | 42.774 ms |

The full run passed 120 tests with local inference enabled. The separate measurement command passed seven of those tests.
