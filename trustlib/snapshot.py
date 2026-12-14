"""Capture protected bytes and membership, including inputs created by a later test."""

from .policy import SPEC_FILES, spec_root
from .schema import load_json_yaml, repository_file, sha256_file
from .evidence import subject_paths


def _mapping(path, root):
    try:
        return load_json_yaml(path, root)
    except (OSError, ValueError):
        return {}


def protected_inputs(root):
    from .framework import manifest_paths, _saved_paths, _saved_suite
    from .tracking import TRACK
    from .workspace import referenced_metadata
    paths = manifest_paths(root)
    protected = referenced_metadata(root, paths)
    protected.add(root / TRACK)
    protected.update(spec_root(root) / name for name in SPEC_FILES)
    protected.update([root / ".trust/config.json", root / ".trust/inventory.json"])
    for path in paths:
        protected.add(path.with_name("control-tests.json"))
        protected.add(path.with_name("saved-suite.json"))
        manifest = _mapping(path, root)
        try:
            _saved_suite(path, root, manifest)
            protected.update(root / f for f in _saved_paths(manifest) | subject_paths(manifest))
            for profile in manifest["evaluation"].get("generation", {}).get("profiles", {}).values():
                protected.update(root / profile[k] for k in ("producer", "protocol"))
                file, error = repository_file(root, profile["protocol"])
                if error:
                    continue
                protocol = _mapping(file, root) or {}
                protected.update(root / f for f in protocol.get("inputs", []))
                for value in (protocol.get("suite_path"), protocol.get("dataset", {}).get("path")):
                    if value:
                        protected.add(root / value)
        except (KeyError, TypeError, AttributeError, ValueError):
            continue  # Validation reports malformed manifests.
    return {p.resolve() for p in protected}


def snapshot(root, selected=()):
    from .framework import manifest_paths
    files = protected_inputs(root) | set(manifest_paths(root))
    for key in selected:
        local = root / ".trust/runs" / key / "run.json"
        files.update((local, local.with_suffix(".attestation.json")))
    return {path: sha256_file(path) if path.is_file() else None
            for path in files if path.resolve().is_relative_to(root)}


def assert_unchanged(root, before, selected=()):
    from .schema import reset_hashes
    reset_hashes()
    if before != snapshot(root, selected):
        raise ValueError("project inputs or component inventory changed during evaluation")
