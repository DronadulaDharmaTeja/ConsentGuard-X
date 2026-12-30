# ConsentGuard-X

Context-aware privacy and permission enforcement for autonomous AI agents.

ConsentGuard-X lets a person review an agent’s proposed action and limit its duration and use count. FastAPI checks the original task, destination, content and active grant at execution. SmolLM2 135M Instruct Q4_0 proposes actions locally through Ollama and LangGraph. Its verified model directory occupies 91,744,311 bytes. The 100 MB budget applies to model files only.

## Final project report

- [Read the report as PDF](docs/ConsentGuard-X.pdf)
- [Edit the report in Word](docs/ConsentGuard-X.docx)
- [Browse all 20 sections and references](docs/phase-14.md)
- [Review the recorded measurements](docs/security-metrics.json)

The original report recorded 121 passing tests. The subsequent native suite passed 123 tests including the Excel export checks. In synthetic evaluation the gateway blocked 22 of 22 unauthorized cases and allowed the unchanged control. The detector flagged 2 of 10 benign examples. These small development fixtures do not establish production accuracy. Docker Compose was validated offline only.

## Audit export and capacity

Open **Audit logs → Export Excel** to download your own audit metadata for a UTC date range. See [export instructions, rate limits and the 10,000-account test](docs/audit-export.md). The local capacity check exercised 20 active readers.

## Run the demonstration

Use synthetic data only. Begin with [Windows setup](docs/windows.md), [local services](docs/phase-4.md) and [model installation](docs/phase-8.md). Follow the [terminal commands and browser walkthrough](docs/phase-11.md) to start the console at http://127.0.0.1:5173. The document example reads registered metadata. External websites are disabled by default.

## Verify the documentation

Open PowerShell in the repository root. After installing the project dependencies, run the following offline checks. The documentation check uses the Python standard library. The Compose check also requires the local model and Compose CLI.

```powershell
.\.venv\Scripts\python.exe scripts/verify-report.py
.\.venv\Scripts\python.exe scripts/compose-init.py
```

Expect 20 sections, four linked references and matching aggregate results. The Compose check verifies the model and configuration without starting containers. For a fresh measurement run follow the [test guide](docs/phase-12.md). Local timings will vary. The recorded report uses the archived sample in docs/security-metrics.json.

## Implementation guides

- [Docker Compose setup and deployment checks](docs/phase-13.md)
- [Security tests and measurements](docs/phase-12.md)
- [Windows startup and browser demo](docs/phase-11.md)
- [Risk policy and audit demo](docs/phase-10.md)
- [Encrypted storage and messaging demo](docs/phase-9.md)
- [Local model installation and agent demonstration](docs/phase-8.md)
- [Website controls and sandbox tests](docs/phase-7.md)
- [Privacy API and measured fixture results](docs/phase-6.md)
- [Consent demo and tests](docs/phase-5.md)
- [Authentication and agent setup](docs/phase-4.md)

- [Phase 3 backend startup and tests](docs/phase-3.md)

- [Windows setup and verification](docs/windows.md)
- [Architecture and planned file structure](PHASE-1.md)
- [Project requirements](REQUIREMENTS.md)




