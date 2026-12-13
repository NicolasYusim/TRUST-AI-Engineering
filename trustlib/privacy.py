"""Conservative display filtering. Keep the exact test identifiers for execution."""

import hashlib
import re

SENSITIVE = re.compile(
    r"[\w.%+-]+@[\w.-]+\.[a-z]{2,}"
    r"|(?:/(?:users|home)/|[a-z]:[\\/]+users[\\/]+)[^\]\r\n\"']+"
    r"|(?:gh[pousr]_|github_pat_|pypi-|sk-)[a-z0-9_-]{16,}"
    r"|(?:password|api[_-]?key|secret|access[_-]?token|token|signature)=[^\s&\]\"']+"
    r"|bearer\s+[\w.+/=-]{8,}"
    r"|[a-z][\w+.-]*://[^\s/:]+:[^\s@]+@"
    r"|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    re.IGNORECASE,
)
PRIVATE_KEY = re.compile(r"(?:api[_-]?key|password|secret|token|access[_-]?token|authorization|cookie)", re.I)
PARAMETER = re.compile(r"\[[^\[\]\n]*\]")


def _alias(value):
    return "redacted-" + hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def redact(value):
    if not SENSITIVE.search(value):
        return value
    # Hide the entire parameter group when one of its fields looks private.
    value = PARAMETER.sub(lambda m: "[" + _alias(m[0]) + "]" if SENSITIVE.search(m[0]) else m[0], value)
    return SENSITIVE.sub(lambda m: _alias(m[0]), value)


def emit(*values, **kwargs):
    print(*(redact(str(value)) for value in values), **kwargs)


def sensitive(value):
    if isinstance(value, dict):
        return any(PRIVATE_KEY.fullmatch(key) or sensitive(key) or sensitive(item) for key, item in value.items())
    if isinstance(value, list):
        return any(sensitive(item) for item in value)
    return isinstance(value, str) and bool(SENSITIVE.search(value))
