"""Check site previews in CI and optionally verify the entire release directory."""
import hashlib
import json
from pathlib import Path
import re
import sys
from zipfile import ZipFile

films = Path("web/public/films")
catalog = json.loads((films / "catalog.json").read_text())
assert set(catalog) == {"trailer", "guide", "vertical", "feed", "square"}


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
    end = 0
    for start, stop in re.findall(r"^([\d:.]+) --> ([\d:.]+)$", captions, re.M):
        assert seconds(start) == end < seconds(stop)
        end = seconds(stop)
    assert end == movie["seconds"]
    assert movie["url"].endswith("/v0.3.2/" + movie["filename"])
assert len({digest(p) for p in films.glob("*.jpg")}) == len(catalog)
assert all("<text" not in p.read_text() for p in Path("web/public").glob("wordmark*.svg"))
if len(sys.argv) == 2:
    folder = Path(sys.argv[1])
    for movie in catalog.values():
        file = folder / movie["filename"]
        assert movie["size"] == file.stat().st_size and digest(file) == movie["sha256"]
    with ZipFile(next(folder.glob("trust-media-kit-*.zip"))) as kit:
        assert not kit.testzip()
        data = json.loads(kit.read("manifest.json"))
        assert data["films"] == catalog
        for name, item in data["artwork"].items():
            assert item["sha256"] == hashlib.sha256(kit.read(name)).hexdigest()
        for entry in kit.infolist():
            assert Path(entry.filename).name == entry.filename and not entry.extra
print("Verified five preview tracks, captions and artwork")
