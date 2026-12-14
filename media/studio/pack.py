"""Prepare the public release directory from reviewed masters. Run from the checkout."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import zipfile

source, dest = map(Path, sys.argv[1:])
public = Path("web/public")
version = "0.3.2"
url = f"https://github.com/NicolasYusim/TRUST-AI-Engineering/releases/download/v{version}/"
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


for path in [public / "orbit.mp4", public / "orbit.webm", *(public / "films").glob("*.mp4")]:
    normalize(path, path)
for key, duration in zip(("trailer", "vertical", "feed", "square", "guide"), (25, 18, 21, 8, 65)):
    name = f"trust-{version if key == 'trailer' else key}.mp4"
    file = dest / name
    normalize(source / (key + ".mp4"), file)
    row = metadata(file)
    assert abs(row["seconds"] - duration) < .1
    assert abs(metadata(public / "films" / (key + ".mp4"))["seconds"] - duration) < .12
    files[key] = dict(row, url=url + name, filename=name)

(public / "films/catalog.json").write_text(json.dumps(files, indent=2) + "\n")
for path in Path("media").glob("wordmark-*.svg"):
    (public / path.name).write_bytes(path.read_bytes())
art = [Path("LICENSE"), Path("media/README.md"), Path("media/launch.md"), Path("docs/fifth-case.md"),
       Path("assets/demo.gif"), Path("assets/fifth-case.webp"), public / "mark.svg", public / "social.png",
       public / "orbit.mp4", *public.glob("wordmark-*.svg"), *public.glob("state-*.webp"),
       *(public / "films").glob("*.jpg"), *(public / "films").glob("*.vtt")]
assets = {f.name: f for f in art}
assets["banner-1500x500.png"] = source / "banner-1.png"
assets["banner-1600x600.png"] = source / "readme-1.png"
assets["manrope.txt"] = Path("web/node_modules/@fontsource-variable/manrope/LICENSE")
assets["plex.txt"] = Path("web/node_modules/@fontsource/ibm-plex-mono/LICENSE")
index = dict(version=version, films=files, artwork={name: metadata(file) for name, file in assets.items()})
with zipfile.ZipFile(dest / f"trust-media-kit-{version}.zip", "w") as kit:
    def write(name, data):
        entry = zipfile.ZipInfo(name)
        entry.external_attr = 0o100644 << 16
        kit.writestr(entry, data, compress_type=zipfile.ZIP_DEFLATED)
    for name, file in sorted(assets.items()):
        write(name, file.read_bytes())
    write("manifest.json", json.dumps(index, indent=2))
    for name in files:
        captions = assets[name + ".vtt"].read_text().splitlines()
        write(name + ".txt", "\n".join(line for line in captions if "-->" not in line and line != "WEBVTT"))
with (dest / "SHA256SUMS").open("w") as output:
    for file in sorted(dest.iterdir()):
        if file.suffix in (".mp4", ".zip"):
            print(hashlib.sha256(file.read_bytes()).hexdigest(), file.name, sep="  ", file=output)
