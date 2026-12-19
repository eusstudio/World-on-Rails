#!/usr/bin/env python3
"""Search Wikimedia Commons for calm, free-licence music to use under narration. Prints title, length, licence.
  python3 tools/find_music.py "search words" ["more words" ...]"""
import json, os, sys, time, urllib.parse, urllib.request
KIND = os.environ.get("KIND", "audio")   # audio (music) or video (footage clips)
UA = "WorldOnRailsMusicSearch/1.0 (free-licence background music for credited videos) python-urllib/3"
API = "https://commons.wikimedia.org/w/api.php?"
def get(q):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(q), headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read())
                if "error" in j: print("api error:", str(j["error"])[:300])
                return j
        except Exception as e:
            print("retry", e); time.sleep(10 * (k + 1))
    return {}
for words in sys.argv[1:]:
    print(f"\n## {words}")
    info = dict(prop="imageinfo|videoinfo", viprop="size|mediatype|extmetadata|dimensions", iiprop="size|extmetadata",
                iiextmetadatafilter="LicenseShortName|Artist|LicenseUrl|Credit|Attribution|UsageTerms", format="json", formatversion=2, action="query")
    if words.startswith("Category:"):   # files in a Commons category, plus its subcategories by name
        sub = get(dict(action="query", list="categorymembers", cmtitle=words, cmtype="subcat", cmlimit=50, format="json"))
        for c in sub.get("query", {}).get("categorymembers", []): print("   subcat |", c["title"])
        j = get(dict(info, generator="categorymembers", gcmtitle=words, gcmtype="file", gcmlimit=50))
    elif words.startswith("File:"):   # exact files, separated by |
        j = get(dict(info, titles=words))
    else:
        j = get(dict(info, generator="search", gsrsearch=words + " filetype:" + KIND, gsrnamespace=6, gsrlimit=25))
    for p in sorted(j.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        ii = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
        lic = m.get("LicenseShortName", {}).get("value", "?"); dur = ii.get("duration") or 0
        size = f"{ii.get('width', 0)}x{ii.get('height', 0)} | " if KIND == "video" else ""
        import re; who = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "?")).strip()[:40]
        print(f"{float(dur):7.0f}s | {size}{lic[:22]:22} | {who:40} | {p['title']}")
        if os.environ.get("FULL"):
            for k in ("Artist", "Attribution", "Credit", "LicenseUrl", "UsageTerms"):
                print("      ", k, "=", re.sub(r"<[^>]+>", "", m.get(k, {}).get("value", "")).strip()[:300])
    time.sleep(1)
