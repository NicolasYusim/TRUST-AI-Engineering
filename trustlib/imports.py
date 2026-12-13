"""Read external results without trusting producer assertions or exposing case data."""

import hashlib
from .schema import strict_json


def _rows(provider, raw):
    text = raw.decode("utf-8-sig")
    if provider == "promptfoo":
        try:
            obj = strict_json(text)
        except ValueError:
            obj = [strict_json(row) for row in text.splitlines() if row.strip()]
        if isinstance(obj, dict):
            if "testIdx" in obj:
                return [obj]
            rows = obj.get("results")
            return rows.get("results") if isinstance(rows, dict) else rows
        return obj
    if provider == "deepeval":
        obj = strict_json(text)
        if not isinstance(obj, dict):
            return obj
        if obj.get("conversationalTestCases") or obj.get("conversational_test_cases"):
            return None  # Do not silently drop a second population.
        return obj.get("testCases", obj.get("test_cases", obj.get("test_results")))
    return None


def import_results(provider, path):
    try:
        raw = path.read_bytes()
        rows = _rows(provider, raw)
    except (UnicodeError, ValueError, RecursionError, OSError):
        raise ValueError("cannot read the export as strict JSON") from None
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty supported case export")
    counts = dict(passed=0, failed=0, errors=0)
    for index, item in enumerate(rows):
        if not isinstance(item, dict):
            raise ValueError(f"invalid case at row {index + 1}")
        success = item.get("success")
        if provider == "promptfoo":
            grade = item.get("gradingResult")
            if isinstance(grade, dict) and "pass" in grade:
                if success is not None and success is not grade["pass"]:
                    raise ValueError(f"conflicting assertion at row {index + 1}")
                success = grade["pass"]
        else:
            metrics = item.get("metricsData", item.get("metrics_data", []))
            if not isinstance(metrics, list) or not all(isinstance(m, dict) for m in metrics):
                raise ValueError(f"invalid metrics at row {index + 1}")
            if any(m.get("error") for m in metrics):
                counts["errors"] += 1
                continue
            if success is None and metrics and all(type(m.get("success")) is bool for m in metrics):
                success = all(m["success"] for m in metrics)
            if success is True and any(m.get("success") is False for m in metrics):
                raise ValueError(f"conflicting metric at row {index + 1}")
        if item.get("error"):
            counts["errors"] += 1
        elif type(success) is bool:
            counts["passed" if success else "failed"] += 1
        else:
            raise ValueError(f"missing boolean result at row {index + 1}")
    return dict(schema_version="1.0", provider=provider, provenance="producer_reported",
                verification="unverified", source_sha256=hashlib.sha256(raw).hexdigest(),
                cases_total=len(rows), **counts,
                values={"metrics.external_pass_rate": counts["passed"] / len(rows)},
                limitations=["No independent labels, test execution or model fingerprint verified."])
