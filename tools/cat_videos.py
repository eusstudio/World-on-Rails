#!/usr/bin/env python3
"""List only VIDEO files under Commons categories, walking subcategories (research only, changes nothing).
  python3 tools/cat_videos.py DEPTH "Category:A" "Category:B" ...
Also accepts "search:words" (CirrusSearch, video files only) and "prefix:Category:Videos of" (category names)."""
import json, re, sys, time, urllib.parse, urllib.request
UA = "WorldOnRailsFootageSearch/1.0 (free-licence footage research for credited videos) python-urllib/3"
API = "https://commons.wikimedia.org/w/api.php?"
def get(q):
    for k in range(8):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(q), headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read())
                if "error" in j:
                    print("api error:", str(j["error"])[:160], flush=True); time.sleep(20 * (k + 1)); continue
                return j
        except Exception as e:
            print("retry", e, flush=True); time.sleep(15 * (k + 1))
    return {}
seen_files, seen_cats = set(), set()
def show(pages, where):
    for p in pages:
        if p["title"] in seen_files: continue
        ii = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]
        if not str(ii.get("mime", "")).startswith("video") and ii.get("mediatype") != "VIDEO": continue
        seen_files.add(p["title"]); m = ii.get("extmetadata", {})
        lic = m.get("LicenseShortName", {}).get("value", "?"); who = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "?")).strip()[:30]
        print(f"V | {float(ii.get('duration') or 0):6.0f}s | {ii.get('width', 0)}x{ii.get('height', 0)} | {lic[:16]:16} | {who:30} | {p['title']} | {where}", flush=True)
INFO = dict(prop="videoinfo", viprop="size|mime|mediatype|extmetadata", viextmetadatafilter="LicenseShortName|Artist", format="json", formatversion=2, action="query")
def walk(cat, depth):
    if cat in seen_cats: return
    seen_cats.add(cat); cont = {}
    while True:
        j = get(dict(INFO, generator="categorymembers", gcmtitle=cat, gcmtype="file", gcmlimit=200, **cont)); time.sleep(0.5)
        show(j.get("query", {}).get("pages", []), cat)
        if "continue" not in j: break
        cont = {k: v for k, v in j["continue"].items() if k != "continue"} if "gcmcontinue" in j["continue"] else None
        if not cont: break
    if depth <= 0: return
    j = get(dict(action="query", list="categorymembers", cmtitle=cat, cmtype="subcat", cmlimit=500, format="json"))
    for c in j.get("query", {}).get("categorymembers", []): walk(c["title"], depth - 1)
depth = int(sys.argv[1])
for a in sys.argv[2:]:
    print(f"\n## {a}", flush=True)
    if a.startswith("search:"):
        j = get(dict(INFO, generator="search", gsrsearch=a[7:] + " filetype:video", gsrnamespace=6, gsrlimit=50)); show(j.get("query", {}).get("pages", []), "search")
    elif a.startswith("meta:"):
        j = get(dict(action="query", prop="imageinfo", iiprop="extmetadata|size", titles="File:" + a[5:], format="json", formatversion=2))
        for p in j.get("query", {}).get("pages", []):
            ii = (p.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
            print("M |", p.get("title"), "|", ii.get("width"), "x", ii.get("height"), "| missing" if p.get("missing") else "")
            for k in ("Artist", "Credit", "LicenseShortName", "UsageTerms", "ImageDescription", "DateTimeOriginal", "AttributionRequired", "Attribution"):
                if k in m: print("M |   ", k, ":", re.sub(r"<[^>]+>", "", str(m[k].get("value", ""))).strip()[:400].replace("\n", " "))
    elif a.startswith("prefix:"):
        j = get(dict(action="query", list="allcategories", acprefix=a[7:].replace("Category:", ""), aclimit=500, format="json"))
        for c in j.get("query", {}).get("allcategories", []): print("C |", c["*"])
    else:
        n0 = len(seen_cats); walk(a, depth); print(f"   ({len(seen_cats) - n0} categories walked)")
