#!/usr/bin/env python3
"""Show what the YouTube sign-in is allowed to do (reads only, changes nothing)."""
import json, sys, urllib.request
sys.path.insert(0, "tools")
import publish_youtube as P

tok = P.access_token()
info = json.load(urllib.request.urlopen("https://oauth2.googleapis.com/tokeninfo?access_token=" + tok, timeout=60))
scopes = info.get("scope", "").split()
print("Signed-in scopes:", ", ".join(s.rsplit("/", 1)[-1] for s in scopes))
need = {"youtube.upload": "upload videos and set thumbnails", "youtube.readonly": "read the channel to skip videos already posted"}
ok = True
for s, why in need.items():
    have = any(x.endswith("/" + s) or x.endswith("/youtube") or x.endswith("/youtube.force-ssl") for x in scopes)
    print(f"  {'OK     ' if have else 'MISSING'} {s} ({why})")
    ok &= have
print("Access token valid for another", info.get("expires_in", "?"), "seconds")
sys.exit(0 if ok else 1)
