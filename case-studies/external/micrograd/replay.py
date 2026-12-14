"""Replay the published wheel example in a disposable checkout of the pinned upstream."""

import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
REVISION = "7bc720e951fe422b8f8814aa5aa1b64121d26b4c"
UPSTREAM = "https://github.com/karpathy/micrograd.git"


def check(root, expected, message):
    run = subprocess.run(["trust", "check"], cwd=root, text=True, capture_output=True)
    output = run.stdout + run.stderr
    if run.returncode != expected or message not in output:
        raise RuntimeError(f"Expected exit {expected} and {message!r}:\n{output}")
    print(f"trust check [{run.returncode}] {message}", flush=True)


def replay(root, upstream):
    subprocess.run(["git", "clone", "--quiet", "--no-checkout", upstream, str(root)], check=True)
    subprocess.run(["git", "checkout", "--quiet", "--detach", REVISION], cwd=root, check=True)
    for path in sorted((HERE / "overlay").rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts:
            destination = root / path.relative_to(HERE / "overlay")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(path, destination)

    def run(*args):
        subprocess.run(args, cwd=root, check=True)

    run("trust", "init")
    run("trust", "add", "classifier.py", "--owner", "trust-maintainers")
    check(root, 1, "manifest is still a draft")

    manifest = root / ".trust/components/classifier/trust.yaml"
    shutil.copyfile(HERE / "trust.yaml", manifest)
    shutil.copyfile(HERE / "result.json", root / "case-studies/results/classifier.json")
    check(root, 0, "TRUST check passed")

    # This scaling preserves the four predicted labels but changes the model.
    config = root / "model.json"
    parameters = json.loads(config.read_text())
    parameters["weights"] = [2, -2]
    config.write_text(json.dumps(parameters) + "\n")
    run(sys.executable, "-m", "unittest", "discover", "-s", "tests", "-p", "test_classifier.py")
    check(root, 1, "Changed inputs: model.json")

    run(sys.executable, "-m", "evaluation")
    check(root, 0, "TRUST check passed")
    relative = str(manifest.relative_to(root))
    fresh = subprocess.check_output(["trust", "eval", "run", relative], cwd=root, text=True)
    run_id, status = fresh.strip().split()
    if status != "passed":
        raise RuntimeError(f"fresh classifier evaluation {status}")
    run("trust", "verify", relative, "--run-id", run_id)
    inventory = subprocess.check_output(["trust", "inventory"], cwd=root)
    (root / ".trust/inventory.json").write_bytes(inventory)
    # Exercise the committed-pin requirement in the disposable detached checkout only.
    identity = {f"GIT_{role}_{key}": value for role in ("AUTHOR", "COMMITTER")
                for key, value in (("NAME", "T.R.U.S.T. contributors"),
                                   ("EMAIL", "trust-ai-engineering@users.noreply.github.com"))}
    run("git", "add", "--force", "--", ".trust/inventory.json")
    subprocess.run(["git", "-c", "commit.gpgSign=false", "commit", "-q", "-m", "Pin the example inventory",
                    "--", ".trust/inventory.json"], cwd=root, check=True,
                   env={**os.environ, **identity, "TZ": "UTC"})
    run("trust", "lint", "--strict")
    run("trust", "doctor", "--strict", "--privacy")
    run("trust", "check", "--require-run", "classifier:offline=" + run_id,
        "--require-dataset", "--require-independent-scoring", "--require-inventory", "--require-measurements")



if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--upstream", default=UPSTREAM, help="upstream URL or local clone")
    args = parser.parse_args()
    with tempfile.TemporaryDirectory(prefix="trust-micrograd-") as directory:
        replay(Path(directory) / "micrograd", args.upstream)
