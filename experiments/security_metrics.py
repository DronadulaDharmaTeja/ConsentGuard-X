"""Run the local Phase 12 measurement suite and save aggregate results only."""
import json
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def main():
    result = subprocess.run(
        [sys.executable, "-m", "pytest", "-qs", "--tb=short",
         "backend/tests/test_security_metrics.py", "backend/tests/test_web.py::test_upload_deadline_at_dispatch"],
        cwd=ROOT, stdout=subprocess.PIPE, text=True, errors="replace",
    )
    print(result.stdout)
    if result.returncode:
        return result.returncode
    summary = {}
    for line in result.stdout.splitlines():
        if "CG_METRIC " in line:
            summary.update(json.loads(line.split("CG_METRIC ", 1)[1]))
    if set(summary) != {"comparison", "latency"} or summary["latency"]["permission"]["n"] != 20:
        raise RuntimeError("Incomplete measurement run")
    output = ROOT / ".local" / "security-metrics.json"
    output.parent.mkdir(exist_ok=True)
    output.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print("Saved", output)
    return 0


if __name__ == "__main__":
    sys.exit(main())

