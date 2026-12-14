"""Conservative display filtering. Keep the exact test identifiers for execution."""

import hashlib
import re
from contextvars import ContextVar

PUBLIC = ContextVar("trust_public", default=False)

SENSITIVE = re.compile(
    r"[\w.%+-]+@[\w.-]+\.[a-z]{2,}"
    r"|(?:/(?:users|home)/|[a-z]:[\\/]+users[\\/]+)[^\]\r\n\"']+"
    r"|(?<![\w-])(?:\+\d{1,3}[ .()-]*)?(?:\(\d{2,4}\)|\d{2,4})[ .-]\d{3}[ .-]\d{2}[ .-]?\d{2}(?![\w-])"
    r"|\+\d(?:[ ().-]{0,2}\d){9,14}(?!\d)"
    r"|(?<![\w.-])\d{10,11}(?![\w-])"
    r"|(?:https?|wss?)://[^\s\]\x22\x27]*[?&](?:sig|signature|token|key|auth|access_token|x-amz-signature)=[^\s\]\x22\x27]+"
    r"|(?:https?|wss?)://(?:localhost|[\w.-]+\.(?:local|internal|private)|(?:127|10)\.\d+\.\d+\.\d+|192\.168\.\d+\.\d+|172\.(?:1[6-9]|2\d|3[01])\.\d+\.\d+)(?:[:/?#]\S*)?"
    r"|(?<![\w.-])(?:[a-z0-9_-]+\.)+(?:local|internal|private)(?![\w.-])"
    r"|(?<![\w.])(?:10\.\d{1,3}|192\.168|172\.(?:1[6-9]|2\d|3[01]))(?:\.\d{1,3}){2}(?![\w.])"
    r"|(?:gh[pousr]_|github_pat_|pypi-|sk-)[a-z0-9_-]{16,}"
    r"|(?:aws_secret_access_key|aws_access_key_id|password|(?:db|mysql|pg|redis|smtp|database)[_.-]?(?:pass|pwd|passwd)|api[_-]?key|secret|access[_-]?token|token|signature|sig|x-amz-signature|session[_-]?id|cookie|auth|private[_-]?key)[\"']?\s*[=:]\s*(?:\"[^\"\n]+\"|'[^'\n]+'|[^\s&\]\"']+)"
    r"|bearer\s+[\w.+/=-]{8,}"
    r"|[a-z][\w+.-]*://[^\s/:]+:[^\s@]+@"
    r"|-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----",
    re.IGNORECASE,
)
PRIVATE_KEY = re.compile(r"(?:[a-z0-9]+[._-])*(?:api[_-]?key|password|(?:db|mysql|pg|redis|smtp|database)[_.-]?(?:pass|pwd|passwd)|passwd|pwd|secret|secret[_-]?access[_-]?key|access[_-]?key[_-]?id|connection[_-]?string|(?:access[_-]?|refresh[_-]?|id[_-]?)?token|authorization|cookie|private[_-]?key|session[_-]?id|client[_-]?secret|signature)", re.I)
PARAMETER = re.compile(r"\[[^\[\]\n]*\]")


def portable_id(test):
    """Keep the pytest module and function, pin the full parameter group by digest."""
    name, sep, parameters = test.partition("[")
    if "::" not in name or not sep or re.fullmatch(r"sha256-[0-9a-f]{64}\]", parameters):
        return test
    return name + "[sha256-" + hashlib.sha256(parameters.encode()).hexdigest() + "]"


def match_tests(required, outcomes):
    """Keep existing literal bindings, resolve digests without reducing the test set."""
    matched = {}
    for name, status in outcomes.items():
        key = portable_id(name)
        if name in required or key not in required and not (PUBLIC.get() or sensitive(name)):
            key = name
        if key in matched:
            raise ValueError("ambiguous pytest parameter IDs")
        matched[key] = status
    return matched


def _alias(value):
    return "redacted-" + hashlib.sha256(value.encode("utf-8", "surrogatepass")).hexdigest()[:16]


def redact(value):
    if not PUBLIC.get() and not SENSITIVE.search(value):
        return value
    # Hide the entire parameter group when one of its fields looks private.
    if PUBLIC.get():
        # pytest parameter IDs may themselves contain brackets.
        value = re.sub(r"(::[^\s\[]+)\[([^\n]*)\]", lambda m: m[1] + "[" + _alias(m[2]) + "]", value)
    value = PARAMETER.sub(lambda m: "[" + _alias(m[0]) + "]" if SENSITIVE.search(m[0]) else m[0], value)
    return SENSITIVE.sub(lambda m: _alias(m[0]), value)


def emit(*values, **kwargs):
    print(*(redact(str(value)) for value in values), **kwargs)


def diagnostic_value(path, value):
    # Never interpolate a container or private setting into a free-form message.
    if (isinstance(value, (dict, list)) or any(PRIVATE_KEY.fullmatch(k) for k in path.split("."))
            or sensitive(value) or PUBLIC.get() and isinstance(value, str)):
        return "<redacted>"
    return repr(value)


def sensitive(value):
    if isinstance(value, dict):
        return any(PRIVATE_KEY.fullmatch(key) or sensitive(key) or sensitive(item) for key, item in value.items())
    if isinstance(value, list):
        return any(sensitive(item) for item in value)
    return isinstance(value, str) and bool(SENSITIVE.search(value))
