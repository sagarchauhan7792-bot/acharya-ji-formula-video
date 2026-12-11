"""Build one release ZIP on a GitHub Actions runner from the public channel."""

import json
import re
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
category = sys.argv[1]
catalog_html = (ROOT / "index.html").read_text(encoding="utf-8")
catalog = json.loads(re.search(r'<script type="application/json" id="catalog-data">(.*?)</script>', catalog_html, re.S).group(1))
reviews = json.loads((ROOT / "reviewed_formulas.json").read_text(encoding="utf-8"))["videos"]
selected = []
if category == "test":
    selected = [("kidney", next(video for section in catalog["categories"] for video in section["videos"] if video["id"] == "j3iSJRQZtSI"))]
else:
    section = next(section for section in catalog["categories"] if section["key"] == category)
    selected = [(category, video) for video in section["videos"] if video["id"] in reviews]
    if not selected:
        raise RuntimeError(f"No reviewed videos for {category}")

manifest = []
for key, video in selected:
    vid = video["id"]
    target = ROOT / "archive" / "videos" / key / f"{vid}.mp4"
    target.parent.mkdir(parents=True, exist_ok=True)
    manifest.append({**video, "category": key})
    if target.exists():
        continue
    command = [
        "yt-dlp", "--no-warnings", "--retries", "5", "--fragment-retries", "5",
        "--sleep-requests", "2", "--concurrent-fragments", "1",
        "-f", "bv[vcodec^=avc1][height<=480]+ba[ext=m4a]/bv[height<=480]+ba/b",
        "--merge-output-format", "mp4", "-o", str(target.with_suffix(".%(ext)s")),
        f"https://www.youtube.com/watch?v={vid}",
    ]
    print("Downloading", vid, flush=True)
    subprocess.run(command, check=True)
    if not target.exists():
        raise FileNotFoundError(target)

archive = ROOT / "archive"
archive.mkdir(exist_ok=True)
(archive / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")
print("Downloaded", len(manifest), "videos for", category, flush=True)
if category != "test":
    subprocess.run([sys.executable, str(ROOT / "make_archive.py")], check=True)
