#!/usr/bin/env python3
"""Search Wikimedia Commons for calm, free-licence music to use under narration. Prints title, length, licence.
  python3 tools/find_music.py "search words" ["more words" ...]"""
import json, sys, time, urllib.parse, urllib.request
UA = "WorldOnRailsMusicSearch/1.0 (free-licence background music for credited videos) python-urllib/3"
API = "https://commons.wikimedia.org/w/api.php?"
def get(q):
    for k in range(5):
        try:
            with urllib.request.urlopen(urllib.request.Request(API + urllib.parse.urlencode(q), headers={"User-Agent": UA}), timeout=60) as r:
                return json.loads(r.read())
        except Exception as e:
            print("retry", e); time.sleep(10 * (k + 1))
    return {}
for words in sys.argv[1:]:
    print(f"\n## {words}")
    j = get(dict(action="query", generator="search", gsrsearch=words + " filetype:audio", gsrnamespace=6, gsrlimit=25,
                 prop="imageinfo|videoinfo", viprop="size|mediatype|extmetadata", iiprop="size|extmetadata",
                 iiextmetadatafilter="LicenseShortName|Artist", format="json", formatversion=2))
    for p in sorted(j.get("query", {}).get("pages", []), key=lambda p: p.get("index", 0)):
        ii = (p.get("videoinfo") or p.get("imageinfo") or [{}])[0]; m = ii.get("extmetadata", {})
        lic = m.get("LicenseShortName", {}).get("value", "?"); dur = ii.get("duration") or 0
        print(f"{dur:7.0f}s | {lic[:22]:22} | {p['title']}")
    time.sleep(1)
