"""Reject a mismatched version, host-specific files or owner metadata before upload."""

import email
import re
import sys
import tarfile
import zipfile
from pathlib import Path, PurePosixPath


PROJECT = "trust-ai-engineering"


def inspect_entry(name, data, version):
    path = PurePosixPath(name)
    if path.is_absolute() or set(path.parts) & {".git", ".trust", "..", "__pycache__", ".DS_Store"}:
        raise ValueError("unexpected private archive member")
    if path.suffix in {".pyc", ".pyo", ".pem", ".key"} or re.search(
        rb"(?i)/(?:Users|home)/[^/\s]+/|[a-z]:[\\/]Users[\\/]|@(?:gmail|me)\.com\b|"
        rb"-----BEGIN (?:[A-Z]+ )?PRIVATE KEY-----|\b(?:gh[pousr]_|pypi-)[A-Za-z0-9_-]{30,}", data
    ):
        raise ValueError("possible private data in distribution")
    if path.name in {"METADATA", "PKG-INFO"}:
        metadata = email.message_from_bytes(data)
        if (metadata["Name"] != PROJECT or metadata["Version"] != version
                or metadata["Author"] != "T.R.U.S.T. contributors" or metadata["Author-email"]):
            raise ValueError("unexpected distribution identity")


if __name__ == "__main__":
    version = sys.argv[1].removeprefix("v")
    stem = f"{PROJECT.replace('-', '_')}-{version}"
    source = Path("dist", stem + ".tar.gz")
    wheel = Path("dist", stem + "-py3-none-any.whl")
    if set(Path("dist").iterdir()) != {source, wheel}:
        raise ValueError("expected exactly the wheel and source distribution for the release tag")
    with tarfile.open(source) as archive:
        if not all(f"{stem}/schema/{name}.schema.json" in archive.getnames() for name in ("run", "protocol")):
            raise ValueError("missing run or protocol schema in source archive")
        if f"{stem}/PKG-INFO" not in archive.getnames():
            raise ValueError("missing source metadata")
        for entry in archive:
            if entry.uid or entry.gid or entry.uname or entry.gname or not (entry.isdir() or entry.isfile()):
                raise ValueError("source archive contains ownership metadata or a special file")
            inspect_entry(entry.name, archive.extractfile(entry).read() if entry.isfile() else b"", version)
    with zipfile.ZipFile(wheel) as archive:
        if not all(any(path.endswith(f"/share/trust-ai-engineering/schema/{name}.schema.json")
                       for path in archive.namelist()) for name in ("run", "protocol")):
            raise ValueError("missing run or protocol schema in wheel")
        if f"{stem}.dist-info/METADATA" not in archive.namelist():
            raise ValueError("missing wheel metadata")
        for name in archive.namelist():
            inspect_entry(name, archive.read(name), version)
    print("Checked both distributions for release", version)
