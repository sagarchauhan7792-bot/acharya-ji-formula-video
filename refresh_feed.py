"""Refresh the static catalog from the channel's latest public RSS entries.

RSS exposes the 15 newest uploads. Run at least daily so new uploads are not missed.
The historical view counts remain the original snapshot unless a video appears in RSS.
"""

import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CHANNEL = "UCUhY9EwVnKPcILN67coFR7w"
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL}"
NS = {
    "a": "http://www.w3.org/2005/Atom",
    "yt": "http://www.youtube.com/xml/schemas/2015",
    "m": "http://search.yahoo.com/mrss/",
}
DISEASE = {
    "kidney": r"kidney|renal|creatinine|dialysis|\bckd\b|\besrd\b|किडनी|किड़नी|गुर्द|क्रिएटिनिन|डायलिसिस",
    "liver": r"liver|hepatitis|cirrhosis|jaundice|fatty liver|लिवर|लीवर|जिगर|यकृत|फैटी लिवर|पीलिया|हेपेटाइटिस",
    "cancer": r"cancer|tumou?r|carcinoma|leukemia|lymphoma|कैंसर|कैन्सर|कॅन्सर|ट्यूमर|ल्यूकेमिया",
    "diabetes": r"diabetes|diabetic|blood sugar|\bsugar\b|insulin|डायबिट|शुगर|मधुमेह|इंसुलिन",
    "heart": r"heart|cardiac|cholesterol|blood pressure|\bbp\b|hypertension|हार्ट|हृदय|कोलेस्ट्रॉल|रक्तचाप|हाई बीपी",
}
RECIPE = re.compile(
    r"home remed|घरेलू|नुस्ख|काढ़|चूर्ण|formula|फॉर्मूला|फार्मूला|"
    r"recipe|रेसिपी|detox drink|green juice|ग्रीन जूस|juice at home|"
    r"natural juices|herbal tea|ayurvedic herbs|juice for|जूस",
    re.I,
)
RELEVANT = re.compile(
    r"treat|remed|recipe|juice|नुस्ख|इलाज|उपाय|therapy|control|detox|"
    r"how to|कैसे|ayurved|आयुर्वेद|heal|cure|diet|आहार|benefit|फायदे",
    re.I,
)
PROMO = re.compile(
    r"\bkit\b|किट|review|feedback|testimonial|patient story|patient experience|"
    r"side effect|interview|inaugurat|hospital opening|distributorship|franchise|live$",
    re.I,
)


def read_tag(html, tag_id):
    match = re.search(rf'<script type="application/json" id="{tag_id}">(.*?)</script>', html, re.S)
    if not match:
        raise ValueError(f"Missing {tag_id}")
    return json.loads(match.group(1))


def write_tag(html, tag_id, value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    pattern = rf'(<script type="application/json" id="{tag_id}">).*?(</script>)'
    result, count = re.subn(pattern, lambda m: m[1] + data + m[2], html, count=1, flags=re.S)
    if count != 1:
        raise ValueError(f"Missing {tag_id}")
    return result


def feed_entries():
    request = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0 (compatible; CatalogRefresh/1.0)"})
    with urllib.request.urlopen(request, timeout=30) as response:
        root = ET.fromstring(response.read())
    entries = []
    for item in root.findall("a:entry", NS):
        vid = item.findtext("yt:videoId", namespaces=NS)
        if not vid or not re.fullmatch(r"[A-Za-z0-9_-]{11}", vid):
            continue
        published = item.findtext("a:published", namespaces=NS) or ""
        try:
            timestamp = int(datetime.fromisoformat(published.replace("Z", "+00:00")).timestamp())
        except ValueError:
            timestamp = 0
        statistics = item.find("m:group/m:community/m:statistics", NS)
        entries.append({
            "id": vid,
            "title": item.findtext("a:title", default="", namespaces=NS),
            "views": int(statistics.get("views", "0")) if statistics is not None else 0,
            "ts": timestamp,
            "desc": item.findtext("m:group/m:description", default="", namespaces=NS),
        })
    if not entries:
        raise RuntimeError("YouTube RSS returned no video entries")
    return entries


def main():
    check = "--check" in sys.argv
    catalog_path = ROOT / "index.html"
    dashboard_path = ROOT / "dashboard" / "index.html"
    state_path = ROOT / "channel_ids.json"
    catalog_html = catalog_path.read_text(encoding="utf-8")
    dashboard_html = dashboard_path.read_text(encoding="utf-8")
    catalog = read_tag(catalog_html, "catalog-data")
    dashboard = read_tag(dashboard_html, "d")
    channel_ids = set(json.loads(state_path.read_text(encoding="utf-8")))
    old_thumbs = {v["url"]: v.get("thumb", "") for v in dashboard["top_formula"]}
    entries = feed_entries()

    added = 0
    revised = 0
    for entry in entries:
        vid = entry["id"]
        channel_ids.add(vid)
        found = False
        for category in catalog["categories"]:
            for video in category["videos"]:
                if video["id"] == vid:
                    if video.get("views") != entry["views"]:
                        video["views"] = entry["views"]
                        revised += 1
                    video["desc_available"] = bool(entry["desc"])
                    found = True
        if found or PROMO.search(entry["title"]) or not RELEVANT.search(entry["title"]):
            continue
        for category in catalog["categories"]:
            if not re.search(DISEASE[category["key"]], entry["title"], re.I):
                continue
            category["videos"].append({
                "id": vid, "title": entry["title"], "dur": 0,
                "views": entry["views"], "ts": entry["ts"],
                "tier": "treatment",
                "title_candidate": bool(RECIPE.search(entry["title"])),
                "url": f"https://www.youtube.com/watch?v={vid}",
                "desc_available": bool(entry["desc"]),
            })
            added += 1

    unique = {}
    for category in catalog["categories"]:
        category["videos"].sort(key=lambda v: (v["tier"] != "formula", -(v.get("views") or 0)))
        category["count"] = len(category["videos"])
        category["formula_count"] = sum(v["tier"] == "formula" for v in category["videos"])
        for video in category["videos"]:
            unique.setdefault(video["id"], video)
    catalog["unique"] = len(unique)
    catalog["total_channel_videos"] = len(channel_ids)

    percat = []
    for category in catalog["categories"]:
        videos = category["videos"]
        views = sum(v.get("views") or 0 for v in videos)
        percat.append({
            "key": category["key"], "videos": len(videos),
            "formula": category["formula_count"],
            "treatment": len(videos) - category["formula_count"],
            "views": views, "avg": round(views / len(videos)) if videos else 0,
        })
    formula = [v for v in unique.values() if v["tier"] == "formula"]
    formula.sort(key=lambda v: -(v.get("views") or 0))
    primary = {v["id"]: c["key"] for c in reversed(catalog["categories"]) for v in c["videos"]}
    dashboard["overview"] = {
        "catalog_videos": len(unique),
        "total_views": sum(v.get("views") or 0 for v in unique.values()),
        "formula_videos": len(formula),
        "categories": len(catalog["categories"]),
        "total_channel": len(channel_ids),
        "with_desc": sum(v.get("desc_available", True) for v in unique.values()),
    }
    dashboard["percat"] = percat
    dashboard["top_formula"] = [
        {"rank": index + 1, "title": v["title"], "cat": primary[v["id"]],
         "views": v["views"], "url": v["url"],
         "thumb": old_thumbs.get(v["url"]) or f"https://i.ytimg.com/vi/{v['id']}/hqdefault.jpg"}
        for index, v in enumerate(formula[:10])
    ]
    print(f"Feed entries={len(entries)}; new category placements={added}; view updates={revised}; catalog={len(unique)}")
    if not check:
        catalog_path.write_text(write_tag(catalog_html, "catalog-data", catalog), encoding="utf-8")
        dashboard_path.write_text(write_tag(dashboard_html, "d", dashboard), encoding="utf-8")
        state_path.write_text(json.dumps(sorted(channel_ids), ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    main()
