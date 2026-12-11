"""Apply the caption-reviewed remedy index to the published static pages.

The review file records content observed in the videos; it does not validate
medical claims. Run after a feed refresh to restore reviewed badges and stats.
"""

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parent
CATALOG = ROOT / "index.html"
DASHBOARD = ROOT / "dashboard" / "index.html"
REVIEWS = json.loads((ROOT / "reviewed_formulas.json").read_text(encoding="utf-8"))["videos"]
EXTRAS = ROOT / "archive" / "extra_manifest.json"


def get_json(html, tag):
    return json.loads(re.search(rf'<script type="application/json" id="{tag}">(.*?)</script>', html, re.S).group(1))


def put_json(html, tag, value):
    data = json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")
    html, count = re.subn(
        rf'(<script type="application/json" id="{tag}">).*?(</script>)',
        lambda m: m[1] + data + m[2], html, count=1, flags=re.S,
    )
    if count != 1:
        raise ValueError(f"Missing {tag} tag")
    return html


html = CATALOG.read_text(encoding="utf-8")
dash_html = DASHBOARD.read_text(encoding="utf-8")
catalog = get_json(html, "catalog-data")
dash = get_json(dash_html, "d")

# Older builds tagged titles. Start fresh and badge only caption-reviewed items.
by_category = {category["key"]: category for category in catalog["categories"]}
for category in catalog["categories"]:
    for video in category["videos"]:
        video["tier"] = "treatment"
        video.pop("recipe_kind", None)
        video.pop("evidence_sec", None)
        video["url"] = f"https://www.youtube.com/watch?v={video['id']}"

# The source classifier missed some videos with remedy content in their audio.
if EXTRAS.exists():
    for extra in json.loads(EXTRAS.read_text(encoding="utf-8")):
        if extra["id"] not in REVIEWS:
            continue
        category = by_category[extra["category"]]
        if all(video["id"] != extra["id"] for video in category["videos"]):
            category["videos"].append({
                key: extra[key] for key in ("id", "title", "dur", "views", "ts", "url") if key in extra
            })

seen = {}
for category in catalog["categories"]:
    for video in category["videos"]:
        reviewed = REVIEWS.get(video["id"])
        if reviewed:
            video["tier"] = "formula"
            video["recipe_kind"] = reviewed["kind"]
            video["evidence_sec"] = reviewed["sec"]
            video["url"] = f"https://www.youtube.com/watch?v={video['id']}&t={reviewed['sec']}s"
        seen.setdefault(video["id"], video)
    category["videos"].sort(key=lambda video: (video["tier"] != "formula", -(video.get("views") or 0)))
    category["count"] = len(category["videos"])
    category["formula_count"] = sum(video["tier"] == "formula" for video in category["videos"])
catalog["unique"] = len(seen)

formula = [video for video in seen.values() if video["tier"] == "formula"]
formula.sort(key=lambda video: -(video.get("views") or 0))
dash["overview"].update({
    "catalog_videos": len(seen),
    "total_views": sum(video.get("views") or 0 for video in seen.values()),
    "formula_videos": len(formula),
    "with_desc": min(len(seen), dash["overview"].get("with_desc", 0) + max(0, len(seen) - dash["overview"].get("catalog_videos", 0))),
})
dash["percat"] = [
    {"key": category["key"], "videos": category["count"], "formula": category["formula_count"],
     "treatment": category["count"] - category["formula_count"],
     "views": sum(video.get("views") or 0 for video in category["videos"]),
     "avg": round(sum(video.get("views") or 0 for video in category["videos"]) / category["count"]) if category["count"] else 0}
    for category in catalog["categories"]
]
category_for = {video["id"]: category["key"] for category in catalog["categories"] for video in category["videos"]}
dash["top_formula"] = [
    {"rank": rank, "title": video["title"], "cat": category_for[video["id"]],
     "views": video.get("views") or 0, "url": video["url"],
     "thumb": f"https://i.ytimg.com/vi/{video['id']}/hqdefault.jpg"}
    for rank, video in enumerate(formula[:10], 1)
]

html = put_json(html, "catalog-data", catalog)
dash_html = put_json(dash_html, "d", dash)
html = html.replace("नुस्खा शीर्षक", "वीडियो में नुस्खा")
dash_html = dash_html.replace("नुस्खा शीर्षक", "वीडियो में नुस्खा")
html = html.replace(
    "जिनके शीर्षक में घरेलू नुस्खा या रेसिपी साफ़ लिखी है, उन्हें अलग टैग दिया गया है।",
    "जिन वीडियो के हिंदी कैप्शन में नुस्खा मिला, उन्हें अलग टैग दिया गया है। यह उपचार की पुष्टि नहीं है।",
)
html = html.replace(
    "जिनके शीर्षक में घरेलू नुस्खा या रेसिपी साफ़ लिखी है, उन्हें अलग टैग दिया गया है।",
    "जिन वीडियो के हिंदी कैप्शन में नुस्खा मिला, उन्हें अलग टैग दिया गया है। यह उपचार की पुष्टि नहीं है।",
)
html = re.sub(
    r'<div role="note".*?</div>\s*<main',
    '<div role="note" class="health-note"><strong>स्वास्थ्य सूचना:</strong> ये वीडियो उपचार के दावे करते हैं; उनकी चिकित्सकीय पुष्टि नहीं हुई है। कैंसर, किडनी, लिवर या हृदय रोग का इलाज, दवा या जाँच इन्हें देखकर न बदलें। आपात स्थिति में तुरंत स्थानीय आपात सेवा लें। <a href="https://www.cancer.gov/about-cancer/treatment/cam/diets-supplements" target="_blank" rel="noopener">कैंसर के बारे में NCI</a> · <a href="https://www.niddk.nih.gov/health-information/kidney-disease/kidney-failure/eating-right" target="_blank" rel="noopener">किडनी के बारे में NIDDK</a></div>\n<main',
    html, count=1, flags=re.S,
)
if ".health-note{" not in html:
    html = html.replace("</style>", ".health-note{max-width:900px;margin:12px auto 0;padding:12px 14px;background:#fff7e8;border:1px solid #f1d59f;border-radius:10px;color:#453724;font-size:.82rem;line-height:1.55}.health-note a{color:#624c1d;text-decoration:underline}\n</style>", 1)
if "टैग कैप्शन की मानवीय जाँच पर आधारित है" not in html:
    html = html.replace("वीडियो मूल चैनल पर चलते हैं।", "वीडियो मूल चैनल पर चलते हैं। 'वीडियो में नुस्खा' टैग कैप्शन की मानवीय जाँच पर आधारित है, प्रभाव या सुरक्षा की पुष्टि नहीं।")
html = html.replace("(v.tier==='formula'?'<span class=\"bformula\">वीडियो में नुस्खा</span>':'')", "(v.tier==='formula'?'<span class=\"bformula\">वीडियो में नुस्खा</span>':'')")
if "v.recipe_kind?" not in html:
    html = html.replace(
        "+'<div class=\"vmeta\">'+esc(meta)+'</div></div></a>';",
        "+(v.recipe_kind?'<div class=\"vmeta\">वीडियो में: '+esc(v.recipe_kind)+' · समय '+fmtDur(v.evidence_sec)+'</div>':'')\n    +'<div class=\"vmeta\">'+esc(meta)+'</div></div></a>';",
    )
dash_html = dash_html.replace("शीर्षक के आधार पर छाँटे गए विषय वीडियो और स्पष्ट रेसिपी शीर्षकों का सार।", "विषय वीडियो और हिंदी कैप्शन में मिले नुस्खों का सार; चिकित्सकीय दावों की पुष्टि नहीं।")

CATALOG.write_text(html, encoding="utf-8")
DASHBOARD.write_text(dash_html, encoding="utf-8")
print("Reviewed remedies:", len(formula), "Catalog:", len(seen))
print("By category:", [(category["key"], category["formula_count"]) for category in catalog["categories"]])
