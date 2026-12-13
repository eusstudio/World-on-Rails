#!/usr/bin/env python3
"""Guard against posting the same video twice: mark episodes that are already on the channel as posted.

Reads the channel's uploads list (public, private and scheduled, the newest 150) and, for every episode
folder whose title is already there but which state/posted.json does not list, adds it to
state/posted.json with "via": "found on channel". Run it before picking the next episode.
Costs about 4 quota units. If YouTube can't be read, it stops the run, so nothing is posted blind.

  python3 tools/sync_posted.py            # uses YT_CLIENT_ID / YT_CLIENT_SECRET / YT_REFRESH_TOKEN
"""
import json, os, sys, urllib.parse
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from publish_youtube import API, access_token, req, read

tok = access_token()
ch = req("GET", f"{API}/youtube/v3/channels?part=contentDetails&mine=true", tok)
uploads = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
on_channel, page, shown = {}, "", []
for _ in range(3):
    q = urllib.parse.urlencode({"part": "snippet,status", "playlistId": uploads, "maxResults": 50, **({"pageToken": page} if page else {})})
    j = req("GET", f"{API}/youtube/v3/playlistItems?{q}", tok)
    for it in j.get("items", []):
        sn = it["snippet"]
        on_channel.setdefault(sn["title"].strip(), (sn["resourceId"]["videoId"], sn.get("publishedAt", "")))
        shown.append(f'  {it.get("status", {}).get("privacyStatus", "?"):8} {sn["resourceId"]["videoId"]}  {sn["title"].strip()[:60]}')
    page = j.get("nextPageToken")
    if not page: break
print(f"{len(on_channel)} videos on the channel (newest first):")
print("\n".join(shown[:10]))

p = "state/posted.json"
posted = json.load(open(p)) if os.path.exists(p) else {}
known_ids = {v.get("video_id") for v in posted.values()}
added = []
for base in ("episodes", "episodes-long"):
    if not os.path.isdir(base): continue
    for d in sorted(os.listdir(base)):
        ep = os.path.join(base, d)
        ej = next((os.path.join(ep, n) for n in ("episode.json", "long.json") if os.path.exists(os.path.join(ep, n))), None)
        if not ej or d in posted: continue
        title = read(os.path.join(ep, "title.txt"), json.load(open(ej, encoding="utf-8")).get("title", ""))[:100].strip()
        hit = on_channel.get(title)
        if hit and hit[0] not in known_ids:
            posted[d] = {"video_id": hit[0], "posted_at": hit[1], "via": "found on channel"}
            added.append(f"{d} -> https://youtu.be/{hit[0]}")
if added:
    json.dump(posted, open(p, "w"), indent=1)
    print("Already on the channel, marked as posted:\n  " + "\n  ".join(added))
else:
    print("posted.json already matches the channel")
