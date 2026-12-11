"""Package caption-reviewed channel videos by topic for a GitHub Release.

The channel owner confirmed permission to download and rehost these videos.
The archive/ directory is local and excluded from Git; only ZIPs are uploaded
as release assets. Run after download_candidates.py and apply_review.py.
"""

import csv
import hashlib
import io
import json
import os
import urllib.request
import zipfile
from collections import defaultdict
from pathlib import Path


ROOT = Path(__file__).resolve().parent
ARCHIVE = ROOT / "archive"
OUTPUT = ARCHIVE / "output"
OUTPUT.mkdir(parents=True, exist_ok=True)
review = json.loads((ROOT / "reviewed_formulas.json").read_text(encoding="utf-8"))
manifest = {video["id"]: video for video in json.loads((ARCHIVE / "manifest.json").read_text(encoding="utf-8"))}
groups = defaultdict(list)
for vid, evidence in review["videos"].items():
    if vid not in manifest:
        continue
    video = manifest[vid]
    if os.getenv("ARCHIVE_CATEGORY") and video["category"] != os.getenv("ARCHIVE_CATEGORY"):
        continue
    path = ARCHIVE / "videos" / video["category"] / f"{vid}.mp4"
    if not path.exists():
        raise FileNotFoundError(path)
    groups[video["category"]].append((video, evidence, path))

warning = """# वीडियो संग्रह — स्वास्थ्य सूचना

यह आचार्य मनीष जी के चैनल के वीडियो का विषयवार संग्रह है। चैनल प्रबंधन ने वीडियो डाउनलोड और पुनः होस्ट करने की अनुमति दी है।

`video-index.csv` में वह समय दिया गया है जहाँ हिंदी ऑटो कैप्शन में नुस्खा या घरेलू उपाय की चर्चा मिली। ऑटो कैप्शन और मानवीय वर्गीकरण में त्रुटि हो सकती है। यह किसी उपाय की प्रभावकारिता या सुरक्षा का प्रमाण नहीं है।

कैंसर, किडनी, लिवर, डायबिटीज़ या हृदय रोग में वीडियो के आधार पर दवा, जाँच या इलाज न बदलें। किसी गंभीर लक्षण या आपात स्थिति में तुरंत स्थानीय चिकित्सकीय सहायता लें।

कैंसर: https://www.cancer.gov/about-cancer/treatment/cam/diets-supplements
किडनी: https://www.niddk.nih.gov/health-information/kidney-disease/kidney-failure/eating-right
"""

for category, items in groups.items():
    rows = []
    destination = OUTPUT / f"{category}-reviewed-videos.zip"
    with zipfile.ZipFile(destination, "w", compression=zipfile.ZIP_STORED, allowZip64=True) as package:
        package.writestr("README.md", warning)
        for video, evidence, path in items:
            vid = video["id"]
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            package.write(path, arcname=f"videos/{vid}.mp4")
            image_path = ARCHIVE / "thumbnails" / f"{vid}.jpg"
            image_path.parent.mkdir(exist_ok=True)
            if not image_path.exists():
                try:
                    request = urllib.request.Request(f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg", headers={"User-Agent": "Mozilla/5.0"})
                    with urllib.request.urlopen(request, timeout=20) as response:
                        image_path.write_bytes(response.read())
                except Exception as error:
                    print("Thumbnail unavailable:", vid, error, flush=True)
            if image_path.exists():
                package.write(image_path, arcname=f"thumbnails/{vid}.jpg")
            rows.append({
                "id": vid, "title": video["title"], "category": category,
                "content_type": evidence["kind"], "caption_time_seconds": evidence["sec"],
                "youtube_url": f"https://www.youtube.com/watch?v={vid}&t={evidence['sec']}s",
                "sha256_mp4": digest,
            })
        csv_text = io.StringIO()
        writer = csv.DictWriter(csv_text, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)
        package.writestr("video-index.csv", csv_text.getvalue().encode("utf-8-sig"))
    with zipfile.ZipFile(destination) as package:
        corrupt = package.testzip()
        if corrupt:
            raise RuntimeError(f"ZIP verification failed: {corrupt}")
    print(destination.name, len(items), "videos", round(destination.stat().st_size / 1e6, 1), "MB", flush=True)

print("total", sum(map(len, groups.values())), "reviewed videos")
