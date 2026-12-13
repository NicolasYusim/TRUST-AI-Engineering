"""Check a generation profile in the same input copy used by the producer."""

import ast
import re
import shutil
import subprocess
import sys
from collections import deque
from pathlib import Path

from .evidence import tests_for_file
from .schema import load_json_yaml, repository_file, sha256_file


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


def pytest_inputs(root, tests):
    """Conservatively include configuration and ancestor fixtures in the test tree."""
    for folder in sorted({parent for name in tests for parent in Path(name).parents}):
        if folder.is_absolute() or ".." in folder.parts:
            raise ValueError("test paths must be repository relative")
        for config, section in (("conftest.py", None), ("pytest.ini", None), (".pytest.ini", None),
                                ("pytest.toml", None), (".pytest.toml", None),
                                ("pyproject.toml", "tool.pytest"), ("tox.ini", "pytest"), ("setup.cfg", "tool:pytest")):
            name = (folder / config).as_posix()
            if not (root / name).is_file():
                continue
            path, error = repository_file(root, name)
            if error:
                raise ValueError("invalid pytest input")
            if not section or re.search(r"(?m)^\s*\[\s*" + re.escape(section) + r"(?:\.|\s*\])",
                                        path.read_text(encoding="utf-8")):
                yield name


def check_inputs(root, spec, *, sources=()):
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
    if command[2] == "pytest":
        targets.update(pytest_inputs(root, tuple(targets)))
    for name in sorted(targets):
        if name not in files:
            raise ValueError(f"{name} missing from isolated checkout. Declare it in protocol inputs.")
    resolved = {i for path in files if path.endswith(".py") for i in tests_for_file(spec, path)}
    missing = sorted(set(spec["test_ids"]) - resolved)
    if missing:
        raise ValueError(f"required test ID {missing[0]} has no declared test module in the fingerprint")
    targets = {target for target in targets if target.endswith(".py")}
    targets.update(path for path in files if path.endswith(".py") and tests_for_file(spec, path))
    test_roots = [Path("."), *sorted({Path(t).parent for t in targets})]
    if command[2] == "unittest":
        test_roots.insert(0, start)
    # Tests may launch a script without importing it. Follow each declared entry
    # separately so equally named siblings resolve relative to the correct script.
    if "manifest" in spec:
        path, error = repository_file(root, spec["manifest"])
        if error:
            raise ValueError("invalid evaluation manifest")
        sources = load_json_yaml(path, root)["implementation"]["code"]
    imports = _imports(root, files, sorted(targets), test_roots, "tests")
    for source in sources:
        if source.endswith(".py"):
            imports.update(_imports(root, files, [source], [Path(source).parent, Path(".")], "implementation"))
    return {
        "tests": imports,
        "producer": _imports(root, files, [spec["producer"]], [Path(spec["producer"]).parent], "producer")
                    if "producer" in spec else set(),
    }


def _imports(root, files, entries, search, role):
    """Walk static imports with the search roots of this process, never importing project code."""
    pending = deque((Path(f), ()) for f in entries)
    if role in ("tests", "implementation"):
        for file in entries:
            for parent in Path(file).parents:
                init = parent / "__init__.py"
                if parent == Path(".") or not (root / init).is_file():
                    break
                pending.append((init, (file,)))
    visited, external = set(), set()

    def candidates(base, module):
        here = base
        for part in module:
            here /= part
            package = here / "__init__.py"
            if (root / package).is_file():
                yield package
            elif (root / here.with_suffix(".py")).is_file():
                yield here.with_suffix(".py")
                return

    while pending:
        name, chain = pending.popleft()
        if name in visited:
            continue
        visited.add(name)
        chain = (*chain, name.as_posix())
        detail = " -> ".join(chain)
        if name.as_posix() not in files or repository_file(root, name.as_posix())[1]:
            raise ValueError(f"{role}: {detail} missing from isolated checkout. Declare it in protocol inputs.")
        try:
            tree = ast.parse((root / name).read_bytes())
        except SyntaxError:
            raise ValueError(f"{role}: {detail}: invalid Python source") from None
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                modules = [(alias.name.split("."), 0, False) for alias in node.names]
            elif isinstance(node, ast.ImportFrom):
                prefix = node.module.split(".") if node.module else []
                modules = [(prefix, node.level, False)] if prefix else []
                modules += [(prefix + [a.name], node.level, True) for a in node.names if a.name != "*"]
            else:
                continue
            for parts, level, optional in modules:
                bases = search
                if level:
                    if level >= len(name.parents) or (role == "producer" and name == Path(entries[0])):
                        raise ValueError(f"{role}: {detail}: invalid relative import")
                    bases = [name.parents[level - 1]]
                for base in bases:
                    found = list(candidates(base, parts))
                    if found:
                        pending.extend((path, chain) for path in found)
                        break
                else:
                    if optional:
                        continue  # A from-import may be an attribute.
                    if level:
                        raise ValueError(f"{role}: {detail} -> {'.'.join(parts)} missing relative module")
                    if role == "producer" and list(candidates(Path("."), parts)):
                        raise ValueError(f"{role}: {detail} -> {'.'.join(parts)} is outside the script import path")
                    if not level:
                        external.add(parts[0])
    return external


def check_imports(dependencies, command, work):
    """Probe top-level module availability in each interpreter without loading producers."""
    for role, executable in (("producer", sys.executable), ("tests", command[0])):
        names = sorted(dependencies[role])
        if not names:
            continue
        try:
            proc = subprocess.run([executable, "-I", "-B", "-c",
                                   "import importlib.util,sys; "
                                   "print(' '.join(n for n in sys.argv[1:] if importlib.util.find_spec(n) is None))",
                                   *names], cwd=work, timeout=10, capture_output=True, text=True)
        except (OSError, subprocess.SubprocessError):
            raise ValueError(f"cannot probe {role} imports") from None
        if proc.returncode or proc.stdout.strip():
            missing = sorted(set(proc.stdout.split()).intersection(names))
            raise ValueError(f"{role} interpreter cannot resolve imports: {', '.join(missing)}")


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
