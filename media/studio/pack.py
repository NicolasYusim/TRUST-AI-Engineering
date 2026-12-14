"""Prepare local full-resolution exports from reviewed masters. Run from the checkout."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys

source, dest = map(Path, sys.argv[1:])
public = Path("web/public")
version = "0.3.3"
if dest.resolve().is_relative_to(public.resolve()):
    raise ValueError("Keep full-resolution exports outside the public site")
dest.mkdir(exist_ok=True)
files = {}


def normalize(original, target):
    temp = target.with_suffix(".clean" + target.suffix)
    options = ["-bsf:v", "filter_units=remove_types=6"] if target.suffix == ".mp4" else []
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", original, "-map_metadata", "-1", "-c", "copy",
                    "-fflags", "+bitexact", "-metadata:s:v", "encoder=", "-metadata:s:a", "encoder=",
                    *options, *(["-movflags", "+faststart"] if options else []), temp], check=True)
    os.replace(temp, target)


def metadata(file):
    result = dict(size=file.stat().st_size, sha256=hashlib.sha256(file.read_bytes()).hexdigest())
    if file.suffix in (".mp4", ".png", ".webp", ".gif", ".jpg"):
        info = json.loads(subprocess.check_output(["ffprobe", "-loglevel", "error", "-show_streams",
                                                   "-show_format", "-of", "json", file]))
        stream = info["streams"][0]
        result.update(width=stream["width"], height=stream["height"])
        if file.suffix == ".mp4":
            result["seconds"] = float(info["format"]["duration"])
    return result


for path in (public / "films").glob("*.mp4"):
    normalize(path, path)
for key, duration in zip(("trailer", "workflow", "vertical", "feed", "square", "guide"), (25, 32, 18, 21, 8, 65)):
    name = f"trust-{version if key == 'trailer' else key}.mp4"
    file = dest / name
    normalize(source / (key + ".mp4"), file)
    row = metadata(file)
    assert abs(row["seconds"] - duration) < .1
    assert abs(metadata(public / "films" / (key + ".mp4"))["seconds"] - duration) < .12
    files[key] = dict(row, filename=name)

Path("web/films.json").write_text(json.dumps(files, indent=2) + "\n")
with (dest / "SHA256SUMS").open("w") as output:
    for row in sorted(files.values(), key=lambda item: item["filename"]):
        print(row["sha256"], row["filename"], sep="  ", file=output)
