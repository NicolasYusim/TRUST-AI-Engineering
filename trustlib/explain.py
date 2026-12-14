"""Trace one repository path to its saved fingerprints without executing project code."""

from pathlib import Path
from .framework import _saved_suite, manifest_paths
from .privacy import emit, sensitive
from .schema import load_json_yaml, repository_file, sha256_file
from .tracking import TRACK, load_tracks
from .runs import RUN_SOURCE, RUN_ID, read_run


def _archive_index(root):
    """Read each published record once. This diagnostic never certifies runs."""
    archived = {}
    incomplete = 0
    token = RUN_SOURCE.set("published")
    try:
        for file in sorted((root / "case-studies/runs").glob("*.json")):
            if not RUN_ID.fullmatch(file.stem):
                continue
            try:
                spec = read_run(root, file.stem)["spec"]
                inputs = spec["subject_inputs"]
                if not isinstance(inputs, dict):
                    raise ValueError("invalid inputs")
                archived.setdefault(spec["manifest"], {}).setdefault(spec["profile_name"], []).append((file, inputs))
            except (ValueError, OSError, TypeError, KeyError, RecursionError):
                incomplete += 1
    finally:
        RUN_SOURCE.reset(token)
    if incomplete:
        emit(f"Warning: incomplete archive. Could not read {incomplete} published run(s). Verify required runs separately.")
    return archived


def _profiles(root, manifest, name, archived):
    profiles = manifest["evaluation"].get("generation", {}).get("profiles", {})
    for profile, config in profiles.items():
        protocol_file, error = repository_file(root, config["protocol"])
        data = {} if error else load_json_yaml(protocol_file, root)
        inputs = [config["protocol"], config["producer"], data.get("suite_path"),
                  data.get("dataset", {}).get("path"), *data.get("inputs", [])]
        entries = [(f.relative_to(root).as_posix(), values[name])
                   for f, values in archived.get(profile, []) if name in values]
        if not entries and name not in inputs:
            continue
        for evidence, previous in entries or [("No published run", None)]:
            yield (manifest["component"] + ":" + profile, evidence, "evaluation.generation.profiles." + profile,
                   previous, "Review the change, then evaluate the selected profile and update --require-run.")



def explain(root, name):
    if Path(name).is_absolute() or ".." in Path(name).parts or sensitive(name):
        raise ValueError("select a public repository-relative file")
    name = Path(name).as_posix()
    file, error = repository_file(root, name)
    current = None if error else sha256_file(file)
    uses = []
    if (root / TRACK).is_file():
        for target, item in load_tracks(root)["targets"].items():
            if name in item["inputs"]:
                uses.append((target, TRACK, "tracked inputs", item["inputs"][name],
                             f"Review and run trust track {target} --refresh."))
    index = _archive_index(root)
    for path in manifest_paths(root):
        manifest = load_json_yaml(path, root)
        _saved_suite(path, root, manifest)
        suite = manifest["evaluation"]["suite"]
        fields = {"implementation." + k: v for k, v in manifest["implementation"].items()
                  if k in ("code", "dependencies", "tests")}
        fields["evaluation.suite.path"] = [suite["path"]]
        fields["evaluation.slices"] = [s["cohort"]["path"] for s in manifest["evaluation"]["slices"] if "cohort" in s]
        uses.extend(_profiles(root, manifest, name, index.get(path.relative_to(root).as_posix(), {})))
        match = [key for key, values in fields.items() if name in values]
        if not match:
            continue
        artifact, error = repository_file(root, suite["evidence"])
        saved = None
        if not error:
            record = load_json_yaml(artifact, root)
            fingerprint = record.get("subject_fingerprints", {}).get(manifest["component"], {})
            saved = fingerprint.get("inputs", {}).get(name)
        uses.append((manifest["component"], suite["evidence"], ", ".join(match), saved,
                     "Repeat the saved evaluation and review the new result."))
    if not uses:
        raise ValueError("file is outside the saved and tracked fingerprints")
    emit(name)
    for owner, evidence, field, previous, action in uses:
        previous = previous if isinstance(previous, str) and len(previous) == 64 and all(
            c in "0123456789abcdef" for c in previous) else None
        status = "MISSING" if not current else "UNBOUND" if not previous else "CURRENT" if previous == current else "STALE"
        emit(f"Used by        {owner}\nDeclared in    {field}\nEvidence       {evidence}")
        emit(f"Previous hash  {(previous or 'unknown')[:12]}\nCurrent hash   {(current or 'missing')[:12]}")
        emit(f"Status         {status}")
        if status != "CURRENT":
            emit(action)
    emit("This explains file identity only. Run trust check for the project decision.")
    return 0
