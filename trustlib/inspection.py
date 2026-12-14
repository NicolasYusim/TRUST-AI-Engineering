"""Data-only privacy checks. Staged checks inspect the index, never a later working copy."""

import configparser
import os
import re
import subprocess
from pathlib import Path

from .privacy import emit, sensitive, PRIVATE_KEY
from .schema import repository_file, strict_json

LIMIT = 16 * 1024 * 1024


def _filter_line(line, suffix):
    # Permission declarations and expressions reference settings, not their values.
    if suffix in (".yaml", ".yml"):
        if re.fullmatch(r"\s*id-token:\s*(?:read|write|none)\s*(?:#.*)?", line):
            return ""
        if re.fullmatch(r"\s*[\w.-]+:\s*\$\{\{\s*(?:secrets|env|inputs|github)\.[\w.-]+\s*\}\}\s*", line):
            return ""
    if suffix == ".py":
        line = re.sub(r"\b(?:token|signature|secret|password|cookie|auth)\s*=\s*(?=[a-zA-Z_][\w.]*\()", "", line)
    return line


def findings(text, suffix):
    lines = [_filter_line(line, suffix) for line in text.splitlines()]
    for number, line in enumerate(lines, 1):
        match = re.match(r"""^\s*(?:export\s+)?["']?([\w.-]+)["']?\s*[:=]\s*(.+)$""", line)
        if (match and PRIVATE_KEY.fullmatch(match[1])) or re.search(
                r"(?i)-----BEGIN .*PRIVATE KEY|bearer\s+\S{8}|(?:gh[pousr]_|github_pat_|sk-)[\w-]{16}", line):
            yield number, "credential", "high"
        elif sensitive(line):
            yield number, "private identifier or endpoint", "medium"
    if _structured("\n".join(lines), suffix):
        yield None, "structured metadata", "medium"


def private_text(text, suffix):
    return next(findings(text, suffix), None) is not None


def _structured(text, suffix):
    try:
        if suffix == ".jsonl":
            return any(sensitive(strict_json(line)) for line in text.splitlines() if line.strip())
        if suffix == ".toml":
            try:
                import tomllib
            except ImportError:
                pass  # 3.10 retains the line scanner below.
            else:
                if sensitive(tomllib.loads(text)):
                    return True
        if suffix in (".ini", ".cfg"):
            parser = configparser.ConfigParser(interpolation=None)
            parser.read_string(text)
            if sensitive({section: dict(parser[section]) for section in parser}):
                return True
        if suffix in (".yaml", ".json", ".yml") or text.lstrip().startswith(("{", "[")):
            return sensitive(strict_json(text))
    except (configparser.Error, ValueError, RecursionError):
        pass
    for line in text.splitlines():
        match = re.match(r"""^\s*(?:export\s+)?["']?([\w.-]+)["']?\s*[:=]\s*(.+)$""", line)
        if match and sensitive({match[1]: match[2]}):
            return True
    return any(sensitive(line) for line in text.splitlines())


def inspect_file(root, name, staged=False):
    label = "<private path>" if sensitive(name) else name
    if label != name:
        return "Possibly sensitive file name. Review locally."
    try:
        if staged:
            def git(*args):
                return subprocess.check_output(["git", "cat-file", *args, ":" + name], cwd=root,
                                               stderr=subprocess.DEVNULL)
            size = int(git("-s"))
        else:
            source, error = repository_file(root, name)
            if error:
                return "Cannot verify privacy of a referenced metadata file."
            size = source.stat().st_size
        if size > LIMIT:
            return f"{label}: privacy scan skipped (over 16 MiB). Review separately."
        raw = git("blob") if staged else source.read_bytes()
        text = raw.decode("utf-8")
        if "\0" in text:
            raise UnicodeError
    except UnicodeError:
        return f"{label}: privacy scan skipped (binary or non-UTF-8). Review separately."
    except (OSError, ValueError, subprocess.SubprocessError):
        return "Cannot verify privacy of a referenced metadata file."
    hits = list(findings(text, Path(name).suffix.lower()))
    if hits:
        if len(hits) > 1 and hits[-1][0] is None:
            hits.pop()
        return "\n".join(f"{label}:{line or '?'} contains possibly sensitive metadata "
                         f"({category}, severity {level}, confidence {level}). Review locally."
                         for line, category, level in hits)


def privacy_command(root, paths, staged):
    if paths and staged:
        raise ValueError("choose --staged or explicit files")
    if staged:
        try:
            root = Path(os.fsdecode(subprocess.check_output(["git", "rev-parse", "--show-toplevel"], cwd=root,
                                                          stderr=subprocess.DEVNULL).rstrip(b"\n")))
            raw = subprocess.check_output(["git", "diff", "--cached", "--name-only", "--diff-filter=ACMRT",
                                           "-z", "--", "."], cwd=root, stderr=subprocess.DEVNULL)
        except (OSError, subprocess.SubprocessError):
            raise ValueError("cannot read staged files") from None
        paths = [os.fsdecode(x) for x in raw.split(b"\0") if x]
    if not paths and not staged:
        from .framework import manifest_paths
        from .workspace import referenced_metadata
        paths = sorted(p.relative_to(root).as_posix() for p in referenced_metadata(root, manifest_paths(root))
                       if p.is_file())
        if (root / ".trust/inventory.json").is_file():
            paths.append(".trust/inventory.json")
        if not paths:
            raise ValueError("no project files found. Select files or use --staged")
    skipped = flagged = 0
    for name in paths:
        if Path(name).is_absolute() or ".." in Path(name).parts:
            raise ValueError("use repository-relative file names")
        problem = inspect_file(root, name, staged)
        if problem:
            if "skipped" in problem or "Cannot verify" in problem:
                skipped += 1
            else:
                flagged += 1
            emit(problem)
    emit(f"{len(paths)-skipped} scanned, {flagged} flagged, {skipped} skipped")
    return int(bool(skipped or flagged))
