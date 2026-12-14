"""Check site previews in CI and optionally verify a local master export."""
import hashlib
import json
from pathlib import Path
import re
import sys

films = Path("web/public/films")
catalog = json.loads(Path("web/films.json").read_text())
assert set(catalog) == {"trailer", "guide", "vertical", "feed", "square", "workflow"}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def seconds(timestamp):
    hours, minutes, value = timestamp.split(":")
    return 3600 * int(hours) + 60 * int(minutes) + float(value)


for name, movie in catalog.items():
    video = (films / (name + ".mp4")).read_bytes()
    assert video[4:8] == b"ftyp" and 0 < video.index(b"moov") < video.index(b"mdat")
    assert b"avc1" in video and b"mp4a" in video and len(video) < 6 * 1024**2
    assert (films / (name + ".jpg")).stat().st_size > 10000
    captions = (films / (name + ".vtt")).read_text()
    for cue in captions.strip().split("\n\n")[1:]:
        assert " --> " in cue.splitlines()[0] and len(cue.splitlines()) >= 2
    end = 0
    for start, stop in re.findall(r"^([\d:.]+) --> ([\d:.]+)$", captions, re.M):
        assert seconds(start) == end < seconds(stop)
        end = seconds(stop)
    assert end == movie["seconds"]
    assert "url" not in movie
assert len({digest(p) for p in films.glob("*.jpg")}) == len(catalog)
assert not (films / "catalog.json").exists()
assert not list(Path("web/public").rglob("*.zip"))
assert not list(Path("web/public").rglob("wordmark*.svg"))
if len(sys.argv) == 2:
    folder = Path(sys.argv[1])
    for movie in catalog.values():
        file = folder / movie["filename"]
        assert movie["size"] == file.stat().st_size and digest(file) == movie["sha256"]
    expected = sorted((row["filename"], row["sha256"]) for row in catalog.values())
    assert set(p.name for p in folder.iterdir()) == {"SHA256SUMS", *(name for name, _ in expected)}
    assert (folder / "SHA256SUMS").read_text().splitlines() == [f"{sha}  {name}" for name, sha in expected]
print("Verified", len(catalog), "preview tracks, captions and artwork")
