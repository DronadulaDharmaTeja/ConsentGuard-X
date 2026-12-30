"""Render non-overlapping masks without copying identified values into reports."""
SECRETS = {"SECRET", "TOKEN", "API_KEY", "PRIVATE_KEY"}


def render(text, report, redact=False):
    findings = report["findings"]
    if report["signals"]:
        return "[UNTRUSTED]"
    if report["classification"] in {"restricted", "confidential"}:
        return "[REDACTED]" if redact else "[" + report["classification"].upper() + "]"
    parts, cursor = [], 0
    for hit in findings:
        start, end = hit["start"], hit["end"]
        if start >= cursor:
            parts.extend([text[cursor:start], "[REDACTED]" if redact else f"[{hit['type']}]"])
        cursor = max(cursor, end)
    return "".join(parts) + text[cursor:]

