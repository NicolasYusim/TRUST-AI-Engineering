"""Compute the portable identity recorded by a component's evaluation procedure."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

from .reporting import Finding
from .schema import repository_file, sha256_file


def subject_paths(manifest: dict) -> set[str]:
    implementation = manifest["implementation"]
    return {
        *implementation["code"],
        *implementation["tests"],
        *implementation.get("dependencies", []),
        manifest["evaluation"]["suite"]["path"],
    }


def subject_fingerprint(manifest: dict, root: Path) -> dict:
    """Hash the declared paths and their bytes. Call when producing new evidence."""
    inputs = {}
    for relative in sorted(subject_paths(manifest)):
        path, error = repository_file(root, relative)
        if error:
            raise ValueError(f"{relative}: {error}")
        inputs[relative] = sha256_file(path)
    encoded = json.dumps(inputs, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return {"inputs": inputs, "sha256": hashlib.sha256(encoded).hexdigest()}


def fingerprint_errors(artifact: dict, component: str, current: dict, label: str) -> list[str]:
    records = artifact.get("subject_fingerprints")
    recorded = records.get(component) if isinstance(records, dict) else None
    if not isinstance(recorded, dict) or not isinstance(recorded.get("inputs"), dict):
        return [f"{label}: missing subject_fingerprint for {component}; rerun the evaluation"]
    inputs = recorded["inputs"]
    changes = sorted(
        path for path in inputs.keys() | current["inputs"].keys()
        if path not in inputs or path not in current["inputs"] or inputs[path] != current["inputs"][path]
    )
    if changes:
        return [Finding(f"{label}: stale subject_fingerprint for {component}; rerun the evaluation. "
                        f"Changed inputs: {', '.join(changes)}", "TRUST.StaleSubject",
                        "$.implementation", recorded.get("sha256"), current["sha256"])]
    if recorded.get("sha256") != current["sha256"]:
        return [f"{label}: invalid subject_fingerprint digest for {component}; rerun the evaluation"]
    return []
