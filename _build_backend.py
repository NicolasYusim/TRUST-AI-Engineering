"""Build with setuptools and strip host ownership from source distributions."""

import os
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory

from setuptools import build_meta

build_wheel = build_meta.build_wheel
build_editable = build_meta.build_editable
get_requires_for_build_sdist = build_meta.get_requires_for_build_sdist
get_requires_for_build_wheel = build_meta.get_requires_for_build_wheel
get_requires_for_build_editable = build_meta.get_requires_for_build_editable
prepare_metadata_for_build_wheel = build_meta.prepare_metadata_for_build_wheel
prepare_metadata_for_build_editable = build_meta.prepare_metadata_for_build_editable


def build_sdist(sdist_directory, config_settings=None):
    destination = Path(sdist_directory).resolve()
    destination.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=destination) as temp:
        filename = build_meta.build_sdist(temp, config_settings)
        clean = Path(temp) / "public.tar.gz"
        with tarfile.open(Path(temp) / filename, "r:gz") as src, tarfile.open(clean, "w:gz") as out:
            for entry in src:
                if not (entry.isfile() or entry.isdir()):
                    raise ValueError("unexpected non-regular source distribution entry")
                data = src.extractfile(entry) if entry.isfile() else None
                entry.uid = entry.gid = 0
                entry.uname = entry.gname = ""
                entry.pax_headers.clear()
                out.addfile(entry, data)
        os.replace(clean, destination / filename)
        return filename
