#!/usr/bin/env python3
"""Search Wikimedia Commons for calm, free-licence music to use under narration. Prints title, length, licence.
  python3 tools/find_music.py "search words" ["more words" ...]"""
import json, os, sys, time, urllib.parse, urllib.request
sys.stdout.reconfigure(line_buffering=True)
KIND = os.environ.get("KIND", "audio")   # audio (music) or video (footage clips)
UA = "WorldOnRailsMusicSearch/1.0 (free-licence background music for credited videos) python-urllib/3"
API = "https://commons.wikimedia.org/w/api.php?"
def get(q):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(q), headers={"User-Agent": UA}), timeout=60) as r:
                j = json.loads(r.read())
                if "error" in j:
                    print("api error:", str(j["error"])[:120])
                    if "too-busy" in str(j["error"]) and k < 4: time.sleep(25 + 15 * k); continue
                return j
        except Exception as e:
            print("retry", e); time.sleep(10 * (k + 1))
    return {}
for words in sys.argv[1:]:
    print(f"\n## {words}")
    info = dict(prop="imageinfo|videoinfo", viprop="size|mediatype|extmetadata|dimensions", iiprop="size|extmetadata",
                iiextmetadatafilter="LicenseShortName|Artist", format="json", formatversion=2, action="query")
    if words.startswith("File:"):   # full licence/author details of one file
        jj = get(dict(action="query", titles=words, prop="imageinfo", iiprop="extmetadata|size|url", format="json", formatversion=2))
        import re
        for p in jj.get("query", {}).get("pages", []):
            ii = (p.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
            print(" | title |", p.get("title"), "| missing" if p.get("missing") else "", ii.get("width"), ii.get("height"))
            for k in ("Artist", "Credit", "LicenseShortName", "LicenseUrl", "UsageTerms", "ImageDescription", "DateTimeOriginal", "Attribution", "Copyrighted"):
                v = re.sub(r"<[^>]+>", "", str(m.get(k, {}).get("value", ""))).strip().replace("\n", " ")
                if v: print(f" | {k} | {v[:400]}")
        time.sleep(1); continue
    if words.startswith("Category:"):   # files in a Commons category, plus its subcategories by name
        deep = words.endswith("**"); words = words.rstrip("*")
        cats, seen, pages = [words], set(), []
        while cats and len(seen) < 40:
            c0 = cats.pop(0)
            if c0 in seen: continue
            seen.add(c0)
            sub = get(dict(action="query", list="categorymembers", cmtitle=c0, cmtype="subcat", cmlimit=100, format="json"))
            for c in sub.get("query", {}).get("categorymembers", []):
                print("   subcat |", c0, ">", c["title"])
                if deep and len(seen) < 40: cats.append(c["title"])
            cont = {}
            for _ in range(20):
                jj = get(dict(info, generator="categorymembers", gcmtitle=c0, gcmtype="file", gcmlimit=50, **cont))
                for p in jj.get("query", {}).get("pages", []):
                    ii = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]
                    if KIND != "video" or float(ii.get("duration") or 0) > 0: pages.append(p)
                if "continue" not in jj: break
                cont = dict(jj["continue"])
                time.sleep(0.5)
        j = {"query": {"pages": pages}}
    else:
        j = get(dict(info, generator="search", gsrsearch=words + " filetype:" + KIND, gsrnamespace=6, gsrlimit=25))
    for p in sorted(j.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        ii = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
        lic = m.get("LicenseShortName", {}).get("value", "?"); dur = ii.get("duration") or 0
        size = f"{ii.get('width', 0)}x{ii.get('height', 0)} | " if KIND == "video" else ""
        import re; who = re.sub(r"<[^>]+>", "", m.get("Artist", {}).get("value", "?")).strip()[:40]
        print(f"{float(dur):7.0f}s | {size}{lic[:22]:22} | {who:40} | {p['title']}")
    time.sleep(1)
