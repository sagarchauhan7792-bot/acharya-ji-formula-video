"""Build the static public catalog from the saved channel snapshot.

Usage: python build.py PATH_TO_SCRATCHPAD
The source folder needs catalog.json, descriptions.jsonl, thumbs.json,
sprites_meta.json, index.html, dashboard_public.html, and sprites/*.jpg.
"""

import json
import re
import shutil
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SOURCE = Path(sys.argv[1]).resolve()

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
PROMO = re.compile(
    r"\bkit\b|किट|review|feedback|testimonial|patient story|patient experience|"
    r"side effect|interview|inaugurat|hospital opening|distributorship|franchise",
    re.I,
)


def json_for_html(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":")).replace("<", "\\u003c")


def replace_json_tag(html, tag_id, value):
    pattern = rf'(<script type="application/json" id="{tag_id}">).*?(</script>)'
    html, count = re.subn(pattern, lambda m: m[1] + json_for_html(value) + m[2], html, count=1, flags=re.S)
    if count != 1:
        raise ValueError(f"Missing JSON tag: {tag_id}")
    return html


def document(fragment):
    fragment = fragment.replace('<meta name="claude:viewport-fit-sides" content="cover">', '')
    fragment = fragment.replace('</style>', 'body{margin:0}\n</style>', 1)
    fragment = fragment.replace('</style>', '</style>\n</head>\n<body>', 1)
    return '<!doctype html>\n<html lang="hi">\n<head>\n<meta charset="utf-8">\n<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">\n' + fragment + '\n</body>\n</html>\n'


catalog = json.loads((SOURCE / "catalog.json").read_text(encoding="utf-8"))
unique = {}
for category in catalog["categories"]:
    key = category["key"]
    seen = set()
    selected = []
    for video in category["videos"]:
        title = video["title"]
        if video["id"] in seen or not re.search(DISEASE[key], title, re.I):
            continue
        seen.add(video["id"])
        video = dict(video)
        video["tier"] = "formula" if RECIPE.search(title) and not PROMO.search(title) else "treatment"
        selected.append(video)
        unique.setdefault(video["id"], video)
    selected.sort(key=lambda v: (v["tier"] != "formula", -(v["views"] or 0)))
    category["videos"] = selected
    category["count"] = len(selected)
    category["formula_count"] = sum(v["tier"] == "formula" for v in selected)
catalog["unique"] = len(unique)

descriptions = {}
with (SOURCE / "descriptions.jsonl").open(encoding="utf-8") as source:
    for line in source:
        try:
            item = json.loads(line)
            descriptions[item["id"]] = item.get("desc") or ""
        except (json.JSONDecodeError, KeyError):
            pass
thumbs = json.loads((SOURCE / "thumbs.json").read_text(encoding="utf-8"))

percat = []
for category in catalog["categories"]:
    videos = category["videos"]
    views = sum(v["views"] or 0 for v in videos)
    percat.append({
        "key": category["key"], "videos": len(videos),
        "formula": category["formula_count"],
        "treatment": len(videos) - category["formula_count"],
        "views": views, "avg": round(views / len(videos)) if videos else 0,
    })
formula = [v for v in unique.values() if v["tier"] == "formula"]
formula.sort(key=lambda v: -(v["views"] or 0))
primary_category = {v["id"]: c["key"] for c in reversed(catalog["categories"]) for v in c["videos"]}
dashboard = {
    "overview": {
        "catalog_videos": len(unique),
        "total_views": sum(v["views"] or 0 for v in unique.values()),
        "formula_videos": len(formula),
        "categories": len(catalog["categories"]),
        "total_channel": catalog["total_channel_videos"],
        "with_desc": sum(bool(descriptions.get(v["id"])) for v in unique.values()),
    },
    "percat": percat,
    "top_formula": [
        {"rank": i + 1, "title": v["title"], "cat": primary_category[v["id"]],
         "views": v["views"], "url": v["url"], "thumb": thumbs.get(v["id"], "")}
        for i, v in enumerate(formula[:10])
    ],
}

catalog_html = (SOURCE / "index.html").read_text(encoding="utf-8")
catalog_html = replace_json_tag(catalog_html, "catalog-data", catalog)
catalog_html = catalog_html.replace(
    "if(i==null)return'background-color:var(--surface-2)'",
    "if(i==null)return \"background-image:url('https://i.ytimg.com/vi/\"+encodeURIComponent(id)+\"/hqdefault.jpg');background-size:cover;background-position:center\"",
)
catalog_html = catalog_html.replace(
    '<button class="iconbtn" id="searchBtn"',
    '<a class="iconbtn" href="dashboard/" aria-label="आँकड़ों का डैशबोर्ड" title="डैशबोर्ड">📊</a>\n    <button class="iconbtn" id="searchBtn"',
    1,
)
catalog_html = catalog_html.replace(
    "उस रोग के आचार्य मनीष जी द्वारा बताए सभी घरेलू उपाय व फॉर्मूला वीडियो थंबनेल के साथ खुलेंगे।",
    "उस विषय से जुड़े वीडियो थंबनेल के साथ खुलेंगे। जिनके शीर्षक में घरेलू नुस्खा या रेसिपी साफ़ लिखी है, उन्हें अलग टैग दिया गया है।",
)
catalog_html = catalog_html.replace('>फॉर्मूला</span>', '>नुस्खा शीर्षक</span>')
catalog_html = catalog_html.replace('>सिर्फ़ फॉर्मूला</button>', '>नुस्खा शीर्षक</button>')
catalog_html = catalog_html.replace(
    '</header>\n\n<main',
    '</header>\n<div role="note" style="max-width:900px;margin:12px auto 0;padding:10px 14px;color:var(--muted);font-size:.8rem">यह वीडियो सूची है, चिकित्सा सलाह नहीं। वीडियो में किए गए इलाज के दावों की पुष्टि नहीं की गई है। गंभीर बीमारी के इलाज में बदलाव से पहले डॉक्टर से बात करें।</div>\n<main',
    1,
)
catalog_html = catalog_html.replace(
    "यह आचार्य मनीष जी के सार्वजनिक YouTube वीडियो का अनौपचारिक, विषय-अनुसार संग्रह है। वीडियो मूल चैनल पर चलते हैं। जानकारी केवल शैक्षणिक — किसी भी उपाय से पहले योग्य चिकित्सक से सलाह लें।",
    "यह सार्वजनिक YouTube वीडियो के शीर्षकों पर आधारित अनौपचारिक संग्रह है। टैग की मानवीय पुष्टि अभी पूरी नहीं हुई है। वीडियो मूल चैनल पर चलते हैं। कैंसर, किडनी या अन्य बीमारी का इलाज बदलने से पहले योग्य चिकित्सक से सलाह लें।",
)
catalog_html = document(catalog_html)

dashboard_html = (SOURCE / "dashboard_public.html").read_text(encoding="utf-8")
dashboard_html = replace_json_tag(dashboard_html, "d", dashboard)
dashboard_html = dashboard_html.replace(
    '<span class="leaf">&#127807;</span>',
    '<a class="leaf" href="../" aria-label="वीडियो संग्रह पर जाएँ" style="text-decoration:none">&#8592;</a>',
    1,
)
dashboard_html = dashboard_html.replace(
    "आचार्य मनीष जी के चैनल से छाँटे गए उपाय व घरेलू फॉर्मूला वीडियो का सार।",
    "शीर्षक के आधार पर छाँटे गए विषय वीडियो और स्पष्ट रेसिपी शीर्षकों का सार।",
)
dashboard_html = dashboard_html.replace('घरेलू फॉर्मूला', 'नुस्खा शीर्षक')
dashboard_html = document(dashboard_html)

(ROOT / "dashboard").mkdir(exist_ok=True)
(ROOT / "index.html").write_text(catalog_html, encoding="utf-8")
(ROOT / "dashboard" / "index.html").write_text(dashboard_html, encoding="utf-8")
(ROOT / ".nojekyll").touch()
for sprite in (SOURCE / "sprites").glob("s*.jpg"):
    shutil.copy2(sprite, ROOT / sprite.name)

print("Catalog:", dashboard["overview"])
print("Categories:", [(x["key"], x["videos"], x["formula"]) for x in percat])
