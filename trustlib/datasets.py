"""Resolve reviewed evaluation populations independently of producer output."""

from pathlib import Path

from .schema import repository_file, strict_json


def _rows(root, relative):
    path, error = repository_file(root, relative)
    if error or Path(relative).is_absolute() or ".." in Path(relative).parts:
        raise ValueError("invalid dataset or cohort path")
    try:
        text = path.read_text(encoding="utf-8")
        if path.suffix == ".jsonl":
            return [strict_json(line) for line in text.splitlines() if line.strip()]
        return strict_json(text)
    except (ValueError, RecursionError):
        raise ValueError(f"{relative}: invalid JSON dataset or cohort") from None


def _name(value):
    return isinstance(value, str) and bool(value.strip())


def population(root, protocol, suite_path):
    """Recognize legacy JSON case suites without guessing labels for opaque inputs."""
    declaration = protocol.get("dataset")
    if declaration is None and Path(suite_path).suffix not in (".json", ".jsonl"):
        return None
    config = declaration or {}
    rows = _rows(root, config.get("path", suite_path))
    if isinstance(rows, dict):
        rows = rows.get("cases")
    if declaration is None and not (isinstance(rows, list) and any(
            isinstance(row, dict) and "id" in row and "expected" in row for row in rows)):
        return None
    if not isinstance(rows, list) or not rows:
        raise ValueError("dataset requires nonempty JSON or JSON Lines cases")
    id_key, target = config.get("id_field", "id"), config.get("expected_field", "expected")
    if id_key == target:
        raise ValueError("dataset id_field and expected_field must differ")
    truth = {}
    for row in rows:
        if not isinstance(row, dict) or not _name(row.get(id_key)) or not _name(row.get(target)):
            raise ValueError("dataset requires nonempty string IDs and expected labels")
        if row[id_key] in truth:
            raise ValueError("duplicate dataset case ID")
        if "labels" in protocol and row[target] not in protocol["labels"]:
            raise ValueError("dataset label outside protocol vocabulary")
        truth[row[id_key]] = row[target]
    return truth


def memberships(root, evaluation, truth, gates):
    groups = {}
    if truth is None:
        return groups
    for item in evaluation["slices"]:
        key = item["result_key"]
        if key not in gates:
            continue
        if not item.get("cohort"):
            raise ValueError(f"{key}: a dataset slice needs a reviewed cohort")
        rows = _rows(root, item["cohort"]["path"])
        if not isinstance(rows, list) or not rows:
            raise ValueError(f"{key}: missing cohort IDs")
        ids = [r.get("id") if isinstance(r, dict) else r for r in rows]
        if not all(_name(i) for i in ids) or len(set(ids)) != len(ids) or not set(ids) < truth.keys():
            raise ValueError(f"{key}: expected distinct IDs from a proper subset of the dataset")
        if set(ids) in groups.values():
            raise ValueError(f"{key}: duplicate cohort membership")
        groups[key] = set(ids)
    return groups


def coverage(truth, protocol, evidence):
    rows = evidence.get("cases", [])
    if not isinstance(rows, list):
        raise ValueError("expected a cases array")
    info = dict(binding="producer" if not rows else "rows", expected=None,
                received=len(rows), missing=None, extra=None)
    if truth is None and not rows:
        return info, []
    if any(not isinstance(row, dict) or not all(_name(row.get(k)) for k in ("id", "expected", "predicted"))
           for row in rows):
        raise ValueError("cases require nonempty string IDs and labels")
    ids = {row["id"] for row in rows}
    failures = []
    if len(ids) != len(rows):
        failures.append("duplicate case IDs")
    if truth is not None:
        info.update(binding="dataset", expected=len(truth), missing=len(truth.keys() - ids),
                    extra=len(ids - truth.keys()))
        if info["missing"] or info["extra"]:
            failures.append(f"dataset coverage: {info['missing']} missing, {info['extra']} extra")
        if any(row["id"] in truth and truth[row["id"]] != row["expected"] for row in rows):
            failures.append("case labels disagree with the reviewed dataset")
    if "labels" in protocol and any(row[k] not in protocol["labels"] for row in rows
                                    for k in ("expected", "predicted")):
        failures.append("case label outside protocol vocabulary")
    return info, failures
