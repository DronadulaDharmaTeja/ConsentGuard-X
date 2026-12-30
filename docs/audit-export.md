# Audit exports and account capacity

## Excel download

Open Audit logs, choose Export Excel, select the first and last UTC dates, and select Download .xlsx. The default range covers seven days including today. The maximum span is 31 calendar days. The date range applies to the whole account, independently of the visible page and its text search.

The workbook contains sequence, UTC timestamp, event action, outcome at the time of the event, severity, agent ID when applicable and event ID. Use the column filters in Excel to narrow the list. A request and its subsequent approval are separate events. “Recorded” indicates that no more specific outcome was inferred. A dispatch does not establish delivery.

Only the signed-in account can export its own records. No owner override is accepted. The endpoint excludes message bodies, memory text, credentials and raw event details. Treat the workbook as private because identifiers and timestamps can still be sensitive. An audit event records workbook generation, not proof that a user saved the file. The workbook is a snapshot. Use the in-app verification control to check the underlying audit chain.

Up to 5,000 rows appear per file in descending sequence order. Leave the dialog open to download older parts. If a limit is reached, wait for the displayed interval and retry the same part. The API returns HTTP 429 and Retry-After in seconds. Two files can be generated concurrently per API process.

## Request budgets

Redis counts requests in fixed 60-second windows across sessions. Narrow limits apply in addition to the broader per-account budgets. These are initial settings for local use.

| Request group | Requests per minute |
| --- | ---: |
| Console, per account | 180 |
| Worker, per account | 180 |
| Audit logs, alerts and event history combined | 60 |
| Dashboard reports | 20 |
| Planner requests | 12 |
| Live stream connections | 8 |
| Audit verification | 6 |
| Excel exports | 3 |

The live stream checks session validity and activity every five seconds. Source-based authentication limits also apply. In a deployment behind a reverse proxy, validate the trusted proxy configuration before rollout. A shared proxy address can group unrelated sign-ins under one limit. Do not trust arbitrary client-supplied forwarding headers.

## Local capacity experiment

The local database permits 20 connections. Overlapping the native suite, a running API and the initial reader test exhausted this budget. The updated pool allows five retained connections and one overflow per process with a five-second queue timeout. Budget for all workers and other clients together. Run the workload separately from regression tests.

With PostgreSQL and Redis running, use a local development installation and run these commands from the repository root.

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
.\.venv\Scripts\python.exe -m pytest backend/tests/test_excel.py -q
.\.venv\Scripts\python.exe experiments/account_capacity.py
```

The script creates a uniquely named temporary PostgreSQL schema and removes it after the run. It seeds 10,000 synthetic account rows with disabled passwords and one security event each. Twenty pre-authenticated test sessions each perform three rounds of profile, event list and dashboard report requests using the in-process FastAPI client. The test validates owner-specific responses.

The measured run completed 180 requests in 1.51 seconds, with a median of 142.7 ms and a 95th percentile of 291.7 ms. This is a short read workload. It excludes network latency, sign-in bursts, concurrent browser streams, large audit histories, parallel downloads and concurrent model inference. The local model processes one proposal at a time. These results do not certify 10,000 simultaneous users or production availability.

