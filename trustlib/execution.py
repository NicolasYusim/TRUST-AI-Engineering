"""Run the two test adapters with bounded time and per-invocation diagnostics."""

import hashlib
import os
import subprocess
import tempfile
import time
from contextvars import ContextVar
from pathlib import Path

from .decisions import HARD_OUTCOMES
from .reporting import runner_detail
from .schema import reset_hashes, strict_json

TIMEOUT = ContextVar("timeout", default=60)
TIMINGS = ContextVar("timings", default=None)


def _run_adapter(command, root, *, collect=False, env=None):
    start = time.monotonic()
    try:
        result = _execute(command, root, collect=collect, env=env)
    finally:
        reset_hashes()
    entries = TIMINGS.get()
    if entries is not None:
        data, errors = result
        if not collect and HARD_OUTCOMES.intersection(data.values()):
            state = "test_failure"
        elif not errors:
            state = "completed"
        elif "timed out" in errors[0]:
            state = "timeout"
        else:
            state = "runner_error"
        identity = hashlib.sha256("\0".join(command).encode()).hexdigest()[:16]
        entries.append(dict(index=len(entries) + 1, command_id=identity,
                            runner=command[2], stage="collect" if collect else "run",
                            duration_ms=round((time.monotonic() - start) * 1000), timeout_seconds=TIMEOUT.get(),
                            status=state))
    return result


def _execute(command: tuple[str, ...], root: Path, *, collect: bool = False, env=None):
    if env is None and "TRUST_EVAL_RESULT" in os.environ:
        # Only a fresh evaluation supplies its own isolated observation file.
        env = os.environ.copy()
        del env["TRUST_EVAL_RESULT"]
    backend = command[2]
    runner = Path(__file__).with_name(f"{backend}_runner.py")
    options = ["collect" if collect else "run"]
    with tempfile.TemporaryDirectory(prefix="trust-unittest-") as directory:
        report = Path(directory) / "outcomes.json"
        try:
            result = subprocess.run(
                [command[0], str(runner), str(report), *options, *command[3:]],
                cwd=root, check=False, capture_output=True, text=True, errors="replace", timeout=TIMEOUT.get(), env=env,
            )
        except subprocess.TimeoutExpired:
            return {}, [f"evaluation command timed out after {TIMEOUT.get()}s"]
        except OSError as exc:
            runner_detail(str(exc))
            return {}, ["cannot start evaluation command"]
        errors = []
        if result.returncode:
            runner_detail(result.stderr or result.stdout)
            errors.append(f"evaluation command failed ({result.returncode})")
        try:
            outcomes = strict_json(report.read_text(encoding="utf-8"))
            if not isinstance(outcomes, list if collect else dict):
                raise ValueError("unexpected test report format")
        except (OSError, ValueError) as exc:
            runner_detail(str(exc))
            return {}, errors + [f"evaluation command produced no valid {backend} report"]
        return outcomes, errors
