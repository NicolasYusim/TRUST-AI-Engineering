"""Optional OpenSSH attestations, separate from immutable measurement records."""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

from . import __version__
from .policy import spec_root
from .runs import _verify_measurement, approval_digest, local_file, run_path
from .schema import load_json_yaml

NAMESPACE = "trust-ai-engineering.run.v1"
PRINCIPAL = "trust-evaluator"


def _command(args, root, data=b""):
    try:
        return subprocess.run(args, cwd=root, input=data, capture_output=True, check=True, timeout=30).stdout
    except (OSError, subprocess.SubprocessError):
        raise ValueError("run signature operation failed. Check Git revision, OpenSSH and signer trust.") from None


def _revision(root):
    return _command(["git", "rev-parse", "--verify", "HEAD^{commit}"], root).decode("ascii").strip()


def _message(statement):
    return json.dumps(statement, sort_keys=True, separators=(",", ":")).encode("ascii")


def _statement(record, revision, evaluator, version, ci):
    if not all(isinstance(v, str) and re.fullmatch(r"[0-9]+(?:[.][0-9]+){0,3}", v)
               for v in (evaluator, version)):
        raise ValueError("expected a numeric evaluator and tool version")
    if ci is not None and (not isinstance(ci, str) or not re.fullmatch(r"gh-[0-9]+-[0-9]+", ci)):
        raise ValueError("invalid CI invocation")
    return dict(schema_version="1.0", run_id=record["run_id"], sha256=record["sha256"],
                git_commit=revision, evaluator_version=evaluator, trust_version=version, invocation_id=ci)


def sign_run(root, manifest, run_id, key, evaluator):
    record = _verify_measurement(root, manifest, run_id)
    if approval_digest(root, manifest) != record.get("approval_digest"):
        raise ValueError("review current exceptions before signing")
    spec = record["spec"]
    revision = _revision(root)
    # Bind the declared bytes to the commit, including untracked/ignored files.
    inputs = {spec["manifest"], *spec["subject_inputs"]}
    for exception in load_json_yaml(local_file(root, manifest), root)["exceptions"]:
        path = spec_root(root) / "exceptions" / (exception + ".yaml")
        inputs.add(path.relative_to(root).as_posix())
        inputs.update(load_json_yaml(path, root)["evidence"])
    for name in sorted(inputs):
        if _command(["git", "show", revision + ":" + name], root) != local_file(root, name).read_bytes():
            raise ValueError("commit the measured inputs before signing")
    invocation = None
    if os.getenv("GITHUB_ACTIONS") == "true":
        if os.getenv("GITHUB_SHA") != revision:
            raise ValueError("CI revision differs from checkout")
        invocation = "gh-{}-{}".format(os.getenv("GITHUB_RUN_ID"), os.getenv("GITHUB_RUN_ATTEMPT"))
    statement = _statement(record, revision, evaluator, __version__, invocation)
    signature = _command(["ssh-keygen", "-Y", "sign", "-f", str(key.resolve()), "-n", NAMESPACE],
                         root, _message(statement))
    path = run_path(root, run_id).with_suffix(".attestation.json")
    if _revision(root) != revision or path.exists():
        raise ValueError("revision changed or attestation already exists")
    with path.open("x", encoding="utf-8") as out:
        json.dump(dict(statement=statement, signature=signature.decode("ascii")), out, indent=2)
        out.write("\n")


def verify_signature(root, record, allowed_signers=None):
    trusted = allowed_signers or os.getenv("TRUST_ALLOWED_SIGNERS")
    if not trusted or not Path(trusted).is_file():
        raise ValueError("run signature requires a trusted allowed signers file")
    file = run_path(root, record["run_id"]).with_suffix(".attestation.json")
    if not file.is_file():
        raise ValueError("missing run signature")
    envelope = load_json_yaml(local_file(root, file.relative_to(root).as_posix()), root)
    if not isinstance(envelope, dict) or set(envelope) != {"statement", "signature"}:
        raise ValueError("invalid signature envelope")
    claim = envelope["statement"]
    if (not isinstance(claim, dict) or not isinstance(envelope["signature"], str)
            or claim != _statement(record, _revision(root), claim.get("evaluator_version"),
                                    claim.get("trust_version"), claim.get("invocation_id"))):
        raise ValueError("attestation differs from run or checkout")
    with tempfile.TemporaryDirectory() as directory:
        sig = Path(directory) / "run.sig"
        sig.write_text(envelope["signature"], encoding="utf-8")
        _command(["ssh-keygen", "-Y", "verify", "-f", str(Path(trusted).resolve()), "-I", PRINCIPAL,
                  "-n", NAMESPACE, "-s", str(sig)], root, _message(claim))
    return claim
