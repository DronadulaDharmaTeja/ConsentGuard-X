"""Bounded English-language patterns registered with Presidio."""
from presidio_analyzer import Pattern, PatternRecognizer

RULES = {
    "EMAIL": r"[\w.%+-]{1,64}@[\w.-]{1,190}\.[a-z]{2,63}\b",
    "PHONE": r"(?<!\d)(?:\+?\d{1,3}[ .-]?)?(?:\(?\d{3}\)?[ .-]?\d{3}[ .-]?\d{4}|\d{5}[ .-]\d{5})(?!\d)",
    "ADDRESS": r"\b\d{1,6}\s+(?:[\w'-]{1,30}[ \t]+){1,5}(?:street|st|avenue|ave|road|rd|lane|ln|blvd|drive|dr|way|court|ct)\b\.?",
    "FINANCIAL": r"\b(?:[A-Z]{2}\d{2}(?:[ ]?[A-Z0-9]){11,30}|(?:\d[ -]?){12,18}\d|[A-Z]{5}\d{4}[A-Z]|[A-Z]{4}0[A-Z0-9]{6})\b",
    "ACCOUNT": r"\b(?:account|routing|a/c|acct)(?:\s+(?:number|no\.?))?\s*[:=#-]?\s*\d{6,20}\b",
    "API_KEY": r"\b(?:sk-[\w-]{12,}|(?:AKIA|ASIA)[A-Z0-9]{16}|gh[pousr]_[\w-]{12,}|AIza[\w-]{30,})",
    "TOKEN": r"\b(?:bearer\s+[\w./+=~-]+|eyJ[\w-]+\.[\w-]+\.[\w-]+)",
    "SECRET": r"""\b(?:api[_ -]?key|password|passwd|pwd|client[_ -]?secret|secret|(?:access[_ -]?|refresh[_ -]?)?token|authorization)["']?\s*[:=]\s*[^\r\n]+""",
    "PRIVATE_KEY": r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----",
    "CONFIDENTIAL": r"\b(?:confidential|internal use only|strictly private|do not distribute|trade secret)\b",
    "PERSON": r"\b(?:name is|name:|applicant:)\s+[a-z'-]{2,40}(?:[ \t]+[a-z'-]{2,40}){1,2}",
}


def recognizers():
    for label, expression in RULES.items():
        yield PatternRecognizer(supported_entity=label, name=f"ConsentGuard_{label}",
                                patterns=[Pattern(label, expression, 0.9)])

