import re

from .errors import GuardrailError

_PII_PATTERNS = {
    "credit_card": (re.compile(r"\b(?:\d[ -]*?){13,16}\b"), "[REDACTED_CC]"),
    "us_ssn": (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED_SSN]"),
    "token_key": (re.compile(r"sk-[a-zA-Z0-9]{20,}"), "[REDACTED_KEY]"),
}

_INJECTION_MARKERS = ("ignore previous instructions", "system prompt override", "disregard the above")


def sanitize(text: str) -> str:
    """Redact PII (REQ-RAG-041) and reject prompt-injection markers (REQ-RAG-042) before enqueue."""
    out = text
    for pattern, repl in _PII_PATTERNS.values():
        out = pattern.sub(repl, out)
    lowered = out.lower()
    for marker in _INJECTION_MARKERS:
        if marker in lowered:
            raise GuardrailError(f"prompt-injection marker detected: '{marker}'")
    return out
