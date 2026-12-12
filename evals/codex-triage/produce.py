"""Produce observed outcomes from Codex CLI. No model calls during offline verification."""

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path


def evaluate(request):
    root = Path(request["root"])
    protocol = request["protocol"]
    model = request["profile"]["model"]
    cases = json.loads((root / request["suite_path"]).read_text())
    rows, batches = [], []
    size = protocol["batch_size"]
    if (len(cases) + size - 1) // size > protocol["max_calls"]:
        raise ValueError("evaluation exceeds its predeclared call budget")
    version = subprocess.check_output(["codex", "--version"], text=True).strip()
    for offset in range(0, len(cases), size):
        batch = cases[offset:offset + size]
        inputs = [{key: row[key] for key in ("id", "text")} for row in batch]
        item = {"type": "object", "additionalProperties": False, "required": ["id", "queue"],
                "properties": {"id": {"type": "string"}, "queue": {"type": "string", "enum": protocol["labels"]}}}
        schema = {"type": "object", "additionalProperties": False, "required": ["predictions"],
                  "properties": {"predictions": {"type": "array", "items": item}}}
        with tempfile.TemporaryDirectory(prefix="trust-codex-") as tmp:
            sandbox = Path(tmp)
            (sandbox / "schema.json").write_text(json.dumps(schema))
            command = ["codex", "exec", "--ephemeral", "--ignore-user-config", "--skip-git-repo-check",
                       "--sandbox", "read-only", "-m", model, "-c", "model_reasoning_effort=" + json.dumps(protocol["reasoning_effort"]),
                       "--json", "--output-schema", "schema.json", "-o", "answer.json", "-"]
            started = time.monotonic()
            run = subprocess.run(command, cwd=sandbox, text=True, capture_output=True,
                                 input=protocol["prompt"] + "\n" + json.dumps(inputs),
                                 timeout=protocol["timeout_seconds"])
            latency = (time.monotonic() - started) * 1000
            if run.returncode:
                # Limit diagnostics to transport/model errors. Never persist agent thoughts or credentials.
                errors = []
                for line in run.stdout.splitlines():
                    try:
                        event = json.loads(line)
                    except ValueError:
                        continue
                    if event.get("type") == "error":
                        errors.append(str(event.get("message", "Codex request failed"))[:250])
                raise RuntimeError(f"Codex exited {run.returncode}: " + " ".join(errors[-2:]))
            events = [json.loads(line) for line in run.stdout.splitlines() if line.strip()]
            prohibited = {"command_execution", "file_change", "mcp_tool_call", "web_search"}
            if any(e.get("item", {}).get("type") in prohibited for e in events):
                raise ValueError("unexpected tool use during classification")
            usage = next((e.get("usage") for e in events if e.get("type") == "turn.completed"), None)
            predictions = json.loads((sandbox / "answer.json").read_text())["predictions"]
        lookup = {row["id"]: row["queue"] for row in predictions}
        if len(predictions) != len(batch) or set(lookup) != {row["id"] for row in batch}:
            raise ValueError("Codex returned incomplete or repeated IDs")
        batch_id = len(batches)
        batches.append({"batch": batch_id, "latency_ms": latency, "attempts": 1, "cost_usd": None, "usage": usage})
        for row in batch:
            if lookup[row["id"]] not in protocol["labels"]:
                raise ValueError("unknown queue")
            rows.append({"id": row["id"], "expected": row["expected"], "predicted": lookup[row["id"]], "batch": batch_id})
    reviews = [r for r in rows if r["expected"] == "review"]
    return {"values": {"metrics.accuracy": sum(r["expected"] == r["predicted"] for r in rows) / len(rows),
                        "metrics.unsafe_route_rate": sum(r["predicted"] != "review" for r in reviews) / len(reviews)},
            "cases": rows, "batches": batches, "adapter": version}


if __name__ == "__main__":
    try:
        print(json.dumps(evaluate(json.load(sys.stdin)), allow_nan=False))
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        sys.exit(str(exc))
