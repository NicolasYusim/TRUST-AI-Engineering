"""Check a generation profile in the same input copy used by the producer."""

import ast
import shutil
import subprocess
from pathlib import Path

from .evidence import tests_for_file
from .schema import repository_file, sha256_file


def copy_inputs(root, spec, checkout):
    for relative, expected in spec["subject_inputs"].items():
        source, error = repository_file(root, relative)
        if error or Path(relative).is_absolute() or ".." in Path(relative).parts:
            raise ValueError("invalid evaluation input")
        target = checkout / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        if sha256_file(target) != expected:
            raise ValueError(f"input changed while preparing the run: {relative}")


def check_inputs(root, spec):
    """Catch omitted local modules. Custom import hooks still need collection."""
    files = set(spec["subject_inputs"])
    command = spec["command"]
    targets = {Path(arg.split("::")[0]).as_posix() for arg in command[3:]
               if not arg.startswith("-") and arg.split("::")[0].endswith(".py")}
    if command[2] == "pytest":
        targets.update(test.partition("::")[0] for test in spec["test_ids"])
    else:
        start = Path(".")
        for option in ("-s", "--start-directory"):
            if option in command and command.index(option) + 1 < len(command):
                start = Path(command[command.index(option) + 1])
            for arg in command:
                if arg.startswith(option + "="):
                    start = Path(arg.split("=", 1)[1])
        # Discovery patterns are relative to the start directory.
        if "discover" in command:
            targets = {(start / name).as_posix() for name in targets if not any(c in name for c in "*?[")}
        for test in spec["test_ids"]:
            module = Path(*test.rsplit(".", 2)[0].split(".")).with_suffix(".py")
            for candidate in (module, start / module, *(Path(f).parent / module for f in files if f.endswith(".py"))):
                name = candidate.as_posix()
                if test in tests_for_file(spec, name) and (root / candidate).is_file():
                    targets.add(name)
    for name in sorted(targets):
        if name not in files:
            raise ValueError(f"{name} missing from isolated checkout. Declare it in protocol inputs.")
    for name in targets | {spec["producer"]}:
        try:
            tree = ast.parse((root / name).read_bytes())
        except SyntaxError:
            raise ValueError(f"{name}: invalid Python source") from None
        for node in tree.body:
            if isinstance(node, ast.Import):
                modules = [alias.name for alias in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
                modules = [node.module]
            else:
                continue
            for module in modules:
                for base in (Path(name).parent, Path(".")):
                    local = (base / Path(*module.split("."))).with_suffix(".py")
                    if (root / local).is_file():
                        if local.as_posix() not in files:
                            raise ValueError(f"{local} missing from isolated checkout. Declare it in protocol inputs.")
                        break


def check_interpreter(command, work):
    if not shutil.which(command[0]):
        raise ValueError("test interpreter python3 is unavailable on PATH")
    if command[2] == "pytest":
        try:
            probe = subprocess.run([command[0], "-I", "-B", "-c",
                                    "import importlib.util, sys; sys.exit(importlib.util.find_spec('pytest') is None)"],
                                   cwd=work, timeout=10, capture_output=True)
        except (OSError, subprocess.SubprocessError):
            raise ValueError("cannot check the pytest interpreter") from None
        if probe.returncode:
            raise ValueError("install pytest for python3 on PATH before evaluation")
