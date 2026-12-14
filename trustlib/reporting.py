"""Machine-readable findings and SARIF rendering for a single check invocation."""

import hashlib
import json
import re
import sys
from contextvars import ContextVar
from pathlib import Path
from urllib.parse import quote

from . import __version__
from .privacy import PRIVATE_KEY, PUBLIC, redact


VERBOSE = ContextVar("trust_verbose", default=False)


def runner_detail(text):
    """Show captured subprocess output locally only when explicitly requested."""
    if VERBOSE.get() and text:
        print(text.rstrip(), file=sys.stderr)


class Finding(str):
    """Preserve the public text diagnostic alongside its machine-readable fields."""

    def __new__(cls, message, rule, field=None, expected=None, actual=None, subject=None):
        value = super().__new__(cls, message)
        value.rule = rule
        value.field = field
        value.expected = None if isinstance(expected, (list, dict)) else expected
        value.actual = None if isinstance(actual, (list, dict)) else actual
        value.subject = subject
        return value


def field_line(source, field):
    """Locate a JSON value by path, including array indices and repeated object keys."""
    parts = re.findall(r"[^.\[\]]+", field.removeprefix("$.")) if field else []
    if not parts:
        return None
    decoder = json.JSONDecoder()

    def whitespace(index):
        while index < len(source) and source[index].isspace():
            index += 1
        return index

    pos = whitespace(0)
    try:
        for wanted in parts:
            obj = source[pos] == "{"
            if not obj and source[pos] != "[":
                return None
            pos = whitespace(pos + 1)
            index = 0
            while source[pos] not in "}]":
                key_pos = pos
                if obj:
                    key, end = decoder.raw_decode(source, pos)
                    pos = whitespace(whitespace(end) + 1)
                else:
                    key = str(index)
                if key == wanted:
                    break
                _, end = decoder.raw_decode(source, pos)
                pos = whitespace(end)
                if source[pos] == ",":
                    pos = whitespace(pos + 1)
                index += 1
            else:
                return None
        return source.count("\n", 0, key_pos) + 1
    except (IndexError, ValueError):
        return None


def issue(root, path, component, message, default_rule):
    text = str(message)
    if getattr(message, "rule", None) == "TRUST.Runner":
        # Runner output can include stack traces, environment details and test data.
        text = f"{path}: evaluation command failed. Run the declared suite locally for details."
    match = re.search(r"\$\.([\w.\[\]-]+)", text)
    field = getattr(message, "field", None) or (match.group(0) if match else None)
    line = None
    if path and field:
        try:
            line = field_line((root / path).read_text(encoding="utf-8"), field)
        except (OSError, UnicodeError):
            pass
    subject = getattr(message, "subject", None)
    if getattr(message, "rule", None) == "TRUST.Schema" and subject:
        field = f"{field or '$'}.{subject}"
    return {"rule_id": getattr(message, "rule", default_rule), "message": text,
            "component": component, "path": path, "field": field, "subject": subject, "line": line,
            "expected": getattr(message, "expected", None), "actual": getattr(message, "actual", None)}


def portable_report(report, root):
    """Remove machine paths, including those embedded in diagnostics and test IDs."""
    replacements = {}
    for base, label in ((root, "."), (Path.home(), "~")):
        if base != base.parent:
            for prefix in (base.as_uri(), str(base), base.as_posix()):
                replacements[prefix] = label

    def clean(value, parent=None, in_configuration=False):
        if isinstance(value, str):
            value = redact(value)
            for prefix, label in replacements.items():
                value = value.replace(prefix, label)
            return value
        if isinstance(value, list):
            return [clean(item, in_configuration=in_configuration) for item in value]
        if isinstance(value, dict):
            # Metric names can be arbitrary. Only their values carry user data.
            structural = not in_configuration and parent in {"metrics", "gates", "required_tests", "control_outcomes", "control_tests"}
            return {clean(key): "redacted" if (
                        (not structural and PRIVATE_KEY.fullmatch(key)) or
                        (PUBLIC.get() and not structural and key in {"configuration", "disagreements", "adapter", "positive_label", "label"}))
                    else clean(item, key, in_configuration or key == "configuration") for key, item in value.items()}
        return value

    return clean(report)


def as_sarif(report):
    results = []
    rules = set()
    for problem in report["findings"]:
        rule = problem["rule_id"]
        rules.add(rule)
        result = {"ruleId": rule, "level": "error", "message": {"text": problem["message"]}}
        if problem["path"]:
            location = {"artifactLocation": {"uri": quote(problem["path"])}}
            if problem["line"]:
                location["region"] = {"startLine": problem["line"]}
            result["locations"] = [{"physicalLocation": location}]
        identity = [rule, problem["component"], problem["path"], problem["field"], problem.get("subject")]
        result["partialFingerprints"] = {"trustFinding/v1": hashlib.sha256(
            json.dumps(identity, sort_keys=True).encode()).hexdigest()}
        results.append(result)
    automation = {"guid": report["check_id"]}
    if "invocation_id" in report:
        automation["id"] = report["invocation_id"]
    return {"version": "2.1.0", "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
            "runs": [{"automationDetails": automation, "tool": {"driver": {"name": "T.R.U.S.T.", "semanticVersion": __version__,
                                          "rules": [{"id": rule} for rule in sorted(rules)]}},
                      "results": results}]}


def check_output_target(path, kind):
    """Protect existing inputs from being replaced by a report after verification."""
    if not path or not path.exists():
        return
    try:
        existing = json.loads(path.read_text(encoding="utf-8"))
        if kind == "json" and isinstance(existing, dict) and existing.get("tool") == "T.R.U.S.T." and "decision" in existing:
            return
        if kind == "sarif" and existing["runs"][0]["tool"]["driver"]["name"] == "T.R.U.S.T.":
            return
    except (ValueError, OSError, IndexError, TypeError, KeyError):
        pass
    raise ValueError(f"choose a new report path or an existing T.R.U.S.T. {kind} report")
