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
            if "results" not in obj and obj.keys() & {"testIdx", "success", "gradingResult", "error"}:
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
        keys = obj.keys() & {"testCases", "test_cases", "test_results"}
        return obj[keys.pop()] if len(keys) == 1 else None
    return None


def _strict_row(provider, item, number):
    def reject():
        raise ValueError(f"unsupported or ambiguous {provider} result at row {number}")

    if "success" in item and type(item["success"]) is not bool:
        reject()
    if provider == "promptfoo":
        grade = item.get("gradingResult")
        if ("gradingResult" in item and (not isinstance(grade, dict) or type(grade.get("pass")) is not bool)
                or item.keys() & {"grading_result", "metrics", "metricsData", "metrics_data", "pass", "passed"}):
            reject()
    elif item.keys() & {"metrics", "gradingResult", "pass", "passed", "metricData", "metric_results"}:
        reject()
    if item.get("error") and item.get("success") is True:
        reject()


def import_results(provider, path, *, strict=False):
    try:
        raw = path.read_bytes()
        rows = _rows(provider, raw)
        if strict:
            try:
                obj = strict_json(raw.decode("utf-8-sig"))
            except ValueError:
                obj = None  # Promptfoo JSONL is checked row by row.
            if isinstance(obj, dict):
                populations = obj.keys() & {"results", "testCases", "test_cases", "test_results"}
                if len(populations) > 1 or (populations and "success" in obj):
                    raise ValueError("mixed results")
    except (UnicodeError, ValueError, RecursionError, OSError):
        raise ValueError("cannot read the export as strict JSON") from None
    if not isinstance(rows, list) or not rows:
        raise ValueError("expected a nonempty supported case export")
    counts = dict(passed=0, failed=0, errors=0)
    for index, item in enumerate(rows):
        if not isinstance(item, dict):
            raise ValueError(f"invalid case at row {index + 1}")
        if strict:
            _strict_row(provider, item, index + 1)
        success = item.get("success")
        if provider == "promptfoo":
            grade = item.get("gradingResult")
            if isinstance(grade, dict) and "pass" in grade:
                if success is not None and success is not grade["pass"]:
                    raise ValueError(f"conflicting assertion at row {index + 1}")
                success = grade["pass"]
        else:
            if ("metricsData" in item and "metrics_data" in item
                    or "success" in item and type(success) is not bool and not item.get("error")):
                raise ValueError(f"invalid or ambiguous result at row {index + 1}")
            metrics = item.get("metricsData", item.get("metrics_data", []))
            if not isinstance(metrics, list) or not all(isinstance(m, dict) for m in metrics):
                raise ValueError(f"invalid metrics at row {index + 1}")
            if any(type(m.get("success")) is not bool and not m.get("error") for m in metrics):
                raise ValueError(f"invalid metric result at row {index + 1}")
            if any(m.get("error") for m in metrics):
                counts["errors"] += 1
                continue
            if success is None and metrics and all(type(m.get("success")) is bool for m in metrics):
                success = all(m["success"] for m in metrics)
            if metrics and success is not all(m["success"] for m in metrics):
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
