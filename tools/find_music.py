#!/usr/bin/env python3
"""Search Wikimedia Commons for calm, free-licence music to use under narration. Prints title, length, licence.
  python3 tools/find_music.py "search words" ["more words" ...]
"Category:Name" lists that category (all pages, only files of the wanted KIND) and its subcategories."""
import json, os, re, sys, time, urllib.parse, urllib.request
KIND = os.environ.get("KIND", "audio")   # audio (music) or video (footage clips) or bitmap
UA = "WorldOnRailsMusicSearch/1.0 (free-licence background music for credited videos) python-urllib/3"
API = "https://commons.wikimedia.org/w/api.php?"
def get(q):
    for k in range(6):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(q), headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read())
            if "error" in j:
                print("api error:", str(j["error"])[:120]); time.sleep(30 * (k + 1)); continue
            return j
        except Exception as e:
            print("retry", e); time.sleep(10 * (k + 1))
    return {}
EXT = {"video": (".webm", ".ogv", ".ogg", ".mpg", ".mpeg", ".mp4"), "audio": (".ogg", ".oga", ".flac", ".mp3", ".wav", ".opus"),
       "bitmap": (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".webp")}
def show(pages):
    for p in sorted(pages, key=lambda p: p.get("index", 0)):
        ii = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
        mt = ii.get("mediatype", "")
        if KIND == "video" and mt and mt != "VIDEO": continue
        if KIND == "audio" and mt and mt != "AUDIO": continue
        if KIND == "bitmap" and mt and mt != "BITMAP": continue
        lic = m.get("LicenseShortName", {}).get("value", "?"); dur = ii.get("duration") or 0
        size = f"{ii.get('width', 0)}x{ii.get('height', 0)} | " if KIND != "audio" else ""
        who = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "?")).strip()[:40]
        print(f"{float(dur):7.0f}s | {size}{lic[:22]:22} | {who:40} | {p['title']}")
for words in sys.argv[1:]:
    print(f"\n## {words}")
    info = dict(prop="imageinfo|videoinfo", viprop="size|mediatype|extmetadata|dimensions", iiprop="size|mediatype|extmetadata",
                iiextmetadatafilter="LicenseShortName|Artist", format="json", formatversion=2, action="query")
    if words.startswith("Category:"):
        sub = get(dict(action="query", list="categorymembers", cmtitle=words, cmtype="subcat", cmlimit=200, format="json"))
        for c in sub.get("query", {}).get("categorymembers", []): print("   subcat |", c["title"])
        cont = {}; n = 0
        while n < 12:
            j = get(dict(info, generator="categorymembers", gcmtitle=words, gcmtype="file", gcmlimit=50, **cont))
            show(j.get("query", {}).get("pages", [])); n += 1
            if "continue" not in j: break
            cont = {k: v for k, v in j["continue"].items()}
            time.sleep(1)
    else:
        j = get(dict(info, generator="search", gsrsearch=words + " filetype:" + KIND, gsrnamespace=6, gsrlimit=40))
        show(j.get("query", {}).get("pages", []))
    time.sleep(2)
