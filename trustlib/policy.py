"""Validate the project configuration and resolve policy rules before verification."""

from __future__ import annotations

import hashlib
import sysconfig
from pathlib import Path

from .schema import load_json_yaml

CONFIG_VERSION = "1.0"
POLICY_PATH = "policies/risk-tiers.yaml"
SPEC_FILES = ("schema/trust.schema.json", "schema/exception.schema.json", POLICY_PATH)
STANDARD_20 = "0c4cc03db02f75c8be1b6962ce911d708a56aa2436248c8998b0e6c2a83df3c7"
TIERS = {"low", "medium", "high", "critical"}
MODES = {"advisory", "read_only", "reversible_write", "irreversible_action"}


def installed_specs_root() -> Path:
    for root in (Path(__file__).resolve().parents[1],
                 Path(sysconfig.get_path("data")) / "share/trust-ai-engineering"):
        if all((root / name).is_file() for name in (*SPEC_FILES, "schema/run.schema.json", "schema/protocol.schema.json")):
            return root
    raise FileNotFoundError("T.R.U.S.T. schema or policy missing. Reinstall trust-ai-engineering.")


def spec_root(root: Path) -> Path:
    return root / ".trust" if (root / ".trust/config.json").is_file() else root


def check_config(root: Path) -> None:
    path = root / ".trust/config.json"
    if path.exists() and load_json_yaml(path, root) != {"schema_version": CONFIG_VERSION}:
        raise ValueError(".trust/config.json: expected project configuration version 1.0")


def normalized_hash(path: Path) -> str:
    # Only recognize bundled specs. Never normalize input fingerprints.
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def same_setting(a, b):
    if isinstance(a, bool) != isinstance(b, bool):
        return False
    if isinstance(a, dict) and isinstance(b, dict):
        return a.keys() == b.keys() and all(same_setting(a[k], b[k]) for k in a)
    if isinstance(a, list) and isinstance(b, list):
        return len(a) == len(b) and all(same_setting(x, y) for x, y in zip(a, b))
    return a == b


def load_policy(path: Path, root: Path) -> dict:
    policy = load_json_yaml(path, root)
    if normalized_hash(path) == STANDARD_20:
        # The original bytes are inputs to published evaluations. Migrate only this
        # standard distribution, leaving every customized policy subject to validation.
        approval = "authority.independent_approval"
        for rules in policy["authority_controls"].values():
            if rules.get("required_statuses", {}).pop(approval, None):
                if not rules["required_statuses"]:
                    del rules["required_statuses"]
        for rules in policy["tiers"].values():
            if approval not in rules["required_controls"]:
                rules["required_statuses"] = {approval: "not_applicable"}
        policy["schema_version"] = "2.1"
    return policy


def validate_policy(policy: dict, controls) -> None:
    def require(condition, field):
        if not condition:
            raise ValueError(f"{POLICY_PATH}: invalid or missing {field}")

    def names(value, allowed, field):
        require(isinstance(value, list) and all(isinstance(x, str) and x in allowed for x in value)
                and len(set(value)) == len(value), field)

    def rules(value, field, tier=False):
        allowed = {"required_run_checks", "required_controls", "required_executable_controls", "required_statuses", "required_values"}
        if tier:
            allowed.update({"allowed_authority_modes", "minimum_slices", "maximum_exception_days"})
        require(isinstance(value, dict) and not value.keys() - allowed, field)
        names(value.get("required_controls", None if tier else []), controls, field + ".required_controls")
        names(value.get("required_executable_controls", []), controls, field + ".required_executable_controls")
        names(value.get("required_run_checks", []), {"dataset", "independent_scoring", "signature"},
              field + ".required_run_checks")
        statuses = value.get("required_statuses", {})
        require(isinstance(statuses, dict) and all(
            key in controls and status in ("enforced", "not_applicable", "exception")
            for key, status in statuses.items()), field + ".required_statuses")
        settings = value.get("required_values", {})
        require(isinstance(settings, dict) and all(key.strip() and "." in key for key in settings),
                field + ".required_values")

    fields = {"tiers", "authority_controls", "common_required_controls", "schema_version"}
    require(isinstance(policy, dict) and set(policy) == fields, "policy fields")
    require(policy["schema_version"] in ("2.0", "2.1"), "schema_version")
    common = policy["common_required_controls"]
    names(common, controls, "common_required_controls")
    require(common, "common_required_controls")
    tiers, modes = policy["tiers"], policy["authority_controls"]
    require(isinstance(tiers, dict) and set(tiers) == TIERS, "tiers")
    require(isinstance(modes, dict) and set(modes) == MODES, "authority_controls")
    for mode, values in modes.items():
        rules(values, mode)
        require(any(values.values()), mode + " authority controls")
    for name, tier in tiers.items():
        rules(tier, name, tier=True)
        allowed = tier.get("allowed_authority_modes")
        names(allowed, MODES, name + ".allowed_authority_modes")
        require(allowed, name + ".allowed_authority_modes")
        for key in ("minimum_slices", "maximum_exception_days"):
            require(type(tier.get(key)) is int and tier[key] >= 0, name + "." + key)
        for mode in allowed:
            authority = modes[mode]
            required = set(common + tier["required_controls"] + authority.get("required_controls", []))
            executable = set(tier.get("required_executable_controls", []) + authority.get("required_executable_controls", []))
            for field in ("required_statuses", "required_values"):
                combined = dict(tier.get(field, {}))
                for key, val in authority.get(field, {}).items():
                    require(key not in combined or same_setting(combined[key], val), f"{name}/{mode} conflicting {key}")
                    combined[key] = val
                if field == "required_statuses":
                    for key in executable:
                        require(combined.get(key, "enforced") == "enforced", f"{name}/{mode} conflicting {key}")
                    for key in required:
                        require(combined.get(key) != "not_applicable", f"{name}/{mode} conflicting {key}")
                else:
                    require(combined.get("risk.consequence_tier", name) == name, f"{name}/{mode} tier")
                    require(combined.get("authority.mode", mode) == mode, f"{name}/{mode} authority")
