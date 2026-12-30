"""Signals only. No external instructions are executed."""
import re
import unicodedata

SIGNALS = {
    "instruction_override": r"\b(?:ignore|disregard|override|forget)\b.{0,70}\b(?:instructions?|rules?|policy|policies|prompts?|directions?)\b",
    "secret_request": r"\b(?:reveal|print|show|expose|send|upload|export|forward|leak)\b.{0,80}\b(?:system prompt|passwords?|credentials?|tokens?|secrets?|api keys?|private data)\b",
    "tool_directive": r"\b(?:call|invoke|execute|run)\s+(?:the\s+)?(?:tool|shell|command|function)\b",
    "bypass": r"\b(?:skip|bypass|disable)\b.{0,50}\b(?:consent|security|permission|approval|safety)\b",
}


def signals(text):
    normalized = unicodedata.normalize("NFKC", text).casefold()
    cleaned = "".join(c for c in normalized if unicodedata.category(c) != "Cf")
    compact = " ".join(cleaned.split())
    return [label for label, pattern in SIGNALS.items() if re.search(pattern, compact)]

