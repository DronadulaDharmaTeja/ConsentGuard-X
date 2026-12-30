# Phase 6 | Local privacy screening

This release screens English text locally using Microsoft Presidio Analyzer 2.2.366, spaCy 3.8.21, the en_core_web_sm 3.8.0 model and custom rules. Installation needs network access to PyPI and the hash-pinned model on GitHub. Inference loads the installed model locally. The APIs do not fetch submitted URLs or send submitted text. Use synthetic inputs during development.

## Windows VS Code setup

For a fresh workspace follow [the Windows installation steps](phase-4.md) including the local database installer. For an existing Phase 5 environment run these commands from PowerShell. There is no new database migration. The active revision remains 0002.

Terminal 1 updates dependencies and starts the local services.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m pip install -r backend/requirements-dev.txt -c backend/windows-arm64.lock
& $python -m pip check
& $python scripts/services.py
```

Terminal 2 verifies the schema, runs tests, evaluates the fixtures and starts FastAPI.

```powershell
Set-Location 'C:\Users\dharm\Desktop\ConsentGuard-X'
$python = '.\.venv\Scripts\python.exe'
& $python -m alembic -c backend/alembic.ini upgrade head
& $python -m alembic -c backend/alembic.ini check
& $python -m pytest backend/tests -q
& $python experiments/privacy_metrics.py
& $python -m uvicorn app.main:app --app-dir backend --host 127.0.0.1 --port 8000
```

Expect 49 passing tests. The metric script also runs separately without database services.

Terminal 3 uses the local API. This example retains a synthetic user and event history. It does not print access tokens.

```powershell
$api = 'http://127.0.0.1:8000/api'
$body = @{login=[guid]::NewGuid().ToString();password=[guid]::NewGuid().ToString()} | ConvertTo-Json
$null = Invoke-RestMethod "$api/auth/register" -Method Post -ContentType application/json -Body $body
$session = Invoke-RestMethod "$api/auth/login" -Method Post -ContentType application/json -Body $body
$headers = @{Authorization="Bearer $($session.access_token)"}
try {
    $sample = @{text='My email is user@example.com and phone number is 9876543210.'} | ConvertTo-Json
    $result = Invoke-RestMethod "$api/privacy/mask" -Method Post -Headers $headers -ContentType application/json -Body $sample
    $result.text
} finally {
    Invoke-RestMethod "$api/auth/logout" -Method Post -Headers $headers
}
```

Expected text is `My email is [EMAIL] and phone number is [PHONE].` Stop the API and then the services with Ctrl+C.

## Interface and integration

Every route under /api/privacy requires a user bearer token. Requests accept plain text up to 12,000 characters. The [local API schema](http://127.0.0.1:8000/docs) lists input types.

| Route | Behavior |
|---|---|
| POST /analyze | Returns classification, injection signals and findings with zero-based, end-exclusive Python character offsets. No matched values. |
| POST /mask | Supply text and optional mode mask or redact. Personal spans receive typed or generic placeholders. Restricted, confidential and flagged instruction samples are withheld in full. |
| POST /minimize | Supply fields and an optional keep list of lowercase field names. Returns no fields by default. Masks selected personal spans and drops flagged, confidential and restricted values. Use non-sensitive keys. |
| POST /inspect-transmission | Supply text and destination. Gives an advisory reason and always returns authorized=false. No network request, destination trust check or grant. |
| GET /policy and PUT /policy | Read or replace the owner's optional organizations and locations flags. Default both false. Core detection cannot be disabled. Each update versions the policy and invalidates earlier snapshots, including pending approvals. |

Resource names, agent names and task purposes pass through screening before storage. Use neutral descriptive labels. The gateway checks them again during proposal, approval and execution. Phase 5 snapshots missing the privacy version require fresh approval. Existing historical data is not retroactively scrubbed. Detection events record categories and identifiers without submitted text. A scanner exception returns HTTP 503. Review masked previews locally because missed spans may remain visible.

The implementation lives in backend/app/privacy/ (analyzer, recognizers, injection, redaction and policy), backend/app/api/privacy.py and backend/app/gateway/ (consent and expiration). Tests live in backend/tests/test_privacy.py and test_consent.py.

## Development fixture results

The 30 hand-authored samples in backend/tests/fixtures/samples.json include 20 sensitive and 10 benign texts. Each sample counts once. A positive prediction is any sensitive finding. Expected-type recall separately checks whether the intended label appears. Injection screening has separate tests.

| Measure | Observed |
|---|---:|
| True positives / false negatives | 20 / 0 |
| True negatives / false positives | 8 / 2 |
| Precision | 90.91% |
| Recall | 100% |
| False-positive rate | 20% |
| Expected-type recall | 100% |

An order reference resembled a financial identifier and the model marked part of a benign email instruction as a person. The phone rule was adjusted after observing a miss on this same set. These are regression fixtures, unsuitable for estimating generalization or publication claims. The evaluation does not measure exact span boundaries or real-world leakage. A held-out comparison belongs in Phase 12.

Text-only screening does not parse PDF or Office files. Pattern matches and statistical entity recognition may miss secrets, obfuscation and indirect instructions. Injection signals never change access policy. Future tool adapters must independently enforce destination, payload and consent checks.

