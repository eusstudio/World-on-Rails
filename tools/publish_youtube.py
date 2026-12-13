#!/usr/bin/env python3
"""Upload one rendered Short to YouTube with the Data API (standard library only).

  python3 tools/publish_youtube.py --check                    # token works? prints the channel name
  python3 tools/publish_youtube.py episodes/<id> VIDEO.mp4    # upload, set thumbnail, record in state/
  python3 tools/publish_youtube.py --thumbnail episodes/<id> VIDEO_ID   # set the thumbnail again

Secrets (GitHub > Settings > Secrets and variables > Actions):
  YT_CLIENT_ID, YT_CLIENT_SECRET, YT_REFRESH_TOKEN
Fixed settings come from config.json: public, not made for kids, AI disclosure on.
When SCHEDULED=true (the cron runs), the video is uploaded private and YouTube makes it public at the
next posting slot in config.json (short_slot_utc / long_slots_utc), so it goes live at the chosen time
however long the render took. A run that finishes up to 12 hours after its slot posts straight away.
"""
import subprocess, datetime, json, os, sys, time, urllib.error, urllib.parse, urllib.request

API = "https://www.googleapis.com"
CFG = json.load(open("config.json"))


def req(method, url, token=None, data=None, headers=None, raw=False):
    h = dict(headers or {})
    if token: h["Authorization"] = "Bearer " + token
    r = urllib.request.Request(url, data=data, method=method, headers=h)
    try:
        with urllib.request.urlopen(r, timeout=600) as resp:
            body = resp.read()
            return (resp, body) if raw else (json.loads(body) if body else {})
    except urllib.error.HTTPError as e:
        msg = e.read().decode("utf-8", "replace")
        raise SystemExit(f"{method} {url.split('?')[0]} failed: HTTP {e.code}\n{msg[:2000]}")


def access_token():
    for k in ("YT_CLIENT_ID", "YT_CLIENT_SECRET", "YT_REFRESH_TOKEN"):
        if not os.environ.get(k): raise SystemExit(f"missing secret {k}")
    data = urllib.parse.urlencode({"client_id": os.environ["YT_CLIENT_ID"], "client_secret": os.environ["YT_CLIENT_SECRET"],
                                   "refresh_token": os.environ["YT_REFRESH_TOKEN"], "grant_type": "refresh_token"}).encode()
    return req("POST", "https://oauth2.googleapis.com/token", data=data,
               headers={"Content-Type": "application/x-www-form-urlencoded"})["access_token"]


def check(tok):
    j = req("GET", f"{API}/youtube/v3/channels?part=snippet&mine=true", tok)
    items = j.get("items", [])
    if not items: raise SystemExit("token works but no channel found for it")
    sn = items[0]["snippet"]
    print(f"Token OK. Channel: {sn['title']} ({sn.get('customUrl', '')})")
    want = CFG.get("channel_handle", "").lower()
    if want and sn.get("customUrl", "").lower() != want:
        raise SystemExit(f"This token is for {sn.get('customUrl')}, not {want}. Redo the sign-in and pick World on Rails.")


def read(p, default=""):
    return open(p, encoding="utf-8").read().strip() if os.path.exists(p) else default


DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]


WHEN = None


def publish_at(is_long, now=None):
    """ISO time YouTube should publish at, or None to publish now."""
    if os.environ.get("SCHEDULED", "").lower() != "true": return None
    now = now or datetime.datetime.now(datetime.timezone.utc)
    slots = CFG.get("long_slots_utc", []) if is_long else ["* " + CFG.get("short_slot_utc", "")]
    cands = []
    for s in slots:
        try: day, hm = s.split(); h, m = map(int, hm.split(":"))
        except ValueError: continue
        for k in range(-8, 9):
            d = (now + datetime.timedelta(days=k)).replace(hour=h, minute=m, second=0, microsecond=0)
            if day == "*" or DAYS[d.weekday()] == day: cands.append(d)
    if not cands: return None
    past = [d for d in cands if d <= now]
    if past and now - max(past) < datetime.timedelta(hours=12): return None      # just missed it: post now
    fut = [d for d in cands if d > now + datetime.timedelta(minutes=15)]
    return min(fut).strftime("%Y-%m-%dT%H:%M:%SZ") if fut else None


def on_channel(tok, title):
    """Video id if a video with this exact title is already on the channel (also private or scheduled ones)."""
    ch = req("GET", f"{API}/youtube/v3/channels?part=contentDetails&mine=true", tok)
    pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
    j = req("GET", f"{API}/youtube/v3/playlistItems?part=snippet&maxResults=50&playlistId={pl}", tok)
    for it in j.get("items", []):
        if it["snippet"]["title"].strip() == title.strip(): return it["snippet"]["resourceId"]["videoId"]
    return None


def slot_taken(tok, when):
    """Video id of a video already waiting to go public at this exact time (so a late timed run and a
    by-hand run can't both post at the same slot), or None. If the check itself fails, carry on."""
    try:
        ch = req("GET", f"{API}/youtube/v3/channels?part=contentDetails&mine=true", tok)
        pl = ch["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
        j = req("GET", f"{API}/youtube/v3/playlistItems?part=contentDetails&maxResults=15&playlistId={pl}", tok)
        ids = ",".join(it["contentDetails"]["videoId"] for it in j.get("items", []))
        if not ids: return None
        v = req("GET", f"{API}/youtube/v3/videos?part=status&id={ids}", tok)
        want = datetime.datetime.strptime(when, "%Y-%m-%dT%H:%M:%SZ")
        for it in v.get("items", []):
            pa = it.get("status", {}).get("publishAt")
            if pa and datetime.datetime.strptime(pa[:19], "%Y-%m-%dT%H:%M:%S") == want: return it["id"]
    except BaseException as e:
        print("::warning::could not check for a video already set for this slot:", str(e)[:200])
    return None


def upload(tok, ep, video):
    ej = next((os.path.join(ep, n) for n in ("episode.json", "long.json") if os.path.exists(os.path.join(ep, n))), None)
    E = json.load(open(ej, encoding="utf-8")) if ej else {}
    title = read(os.path.join(ep, "title.txt"), E.get("title", ""))[:100]
    dup = on_channel(tok, title)   # last look before uploading, so two runs can't post the same video
    if dup:
        print(f"::warning::already on the channel as https://youtu.be/{dup}; not uploading again")
        return dup
    desc = read(os.path.join(ep, "description.txt"))
    if "{CHAPTERS}" in desc:   # filled from the render's chapter times (CHAPTERS_FILE), or dropped
        cf = os.environ.get("CHAPTERS_FILE", os.path.join(ep, "chapters.txt"))
        ch = read(cf).strip() if os.path.exists(cf) else ""
        desc = desc.replace("{CHAPTERS}", ch) if ch else desc.replace("Chapters\n{CHAPTERS}\n", "").replace("{CHAPTERS}", "")
    desc = desc[:5000]
    tags = [t.strip() for t in read(os.path.join(ep, "tags.txt")).split(",") if t.strip()] + CFG.get("default_tags", [])
    tags = list(dict.fromkeys(tags))
    while len(",".join(tags)) > 480: tags.pop()
    meta = {
        "snippet": {"title": title, "description": desc, "tags": tags, "categoryId": CFG.get("category_id", "19"),
                    "defaultLanguage": CFG.get("language", "en"), "defaultAudioLanguage": CFG.get("language", "en")},
        "status": {"privacyStatus": CFG.get("privacy", "public"), "selfDeclaredMadeForKids": bool(CFG.get("made_for_kids", False)),
                   "containsSyntheticMedia": bool(CFG.get("ai_disclosure", True)), "embeddable": True, "license": "youtube"},
    }
    global WHEN
    when = WHEN = publish_at(os.path.basename(ej or "") == "long.json")
    if when:
        taken = slot_taken(tok, when)
        if taken:
            print(f"::warning::https://youtu.be/{taken} is already set to go public at {when}; not uploading a second video for this slot")
            return None
        meta["status"]["privacyStatus"] = "private"; meta["status"]["publishAt"] = when
        print("scheduled to go public at", when, "UTC")
    size = os.path.getsize(video)
    notify = "true" if CFG.get("notify_subscribers", True) else "false"
    resp, _ = req("POST", f"{API}/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status&notifySubscribers={notify}", tok,
                  data=json.dumps(meta).encode(), raw=True,
                  headers={"Content-Type": "application/json; charset=UTF-8", "X-Upload-Content-Type": "video/mp4",
                           "X-Upload-Content-Length": str(size)})
    loc = resp.headers["Location"]
    print(f"uploading {size / 1e6:.1f} MB")
    CH = 64 * 1024 * 1024   # resumable upload in 64 MB pieces, so long 4K videos never sit in memory
    pos, j = 0, None
    with open(video, "rb") as f:
        while pos < size:
            f.seek(pos); chunk = f.read(CH); end = pos + len(chunk) - 1
            for attempt in range(6):
                r = urllib.request.Request(loc, data=chunk, method="PUT", headers={
                    "Authorization": "Bearer " + tok, "Content-Length": str(len(chunk)),
                    "Content-Range": f"bytes {pos}-{end}/{size}"})
                try:
                    with urllib.request.urlopen(r, timeout=900) as resp:
                        j = json.loads(resp.read() or b"{}"); pos = size; break
                except urllib.error.HTTPError as e:
                    if e.code == 308:   # piece stored, more to send
                        rng = e.headers.get("Range"); pos = int(rng.split("-")[1]) + 1 if rng else 0; break
                    if attempt == 5 or e.code < 500: raise SystemExit(f"upload failed: HTTP {e.code} {e.read()[:500]}")
                except Exception as e:
                    if attempt == 5: raise SystemExit(f"upload failed: {e}")
                print("upload retry", attempt + 1); time.sleep(15 * (attempt + 1))
            print(f"  {min(pos, size) / 1e6:.0f} of {size / 1e6:.0f} MB", flush=True)
    vid = j["id"]; print("uploaded:", f"https://youtu.be/{vid}")
    st = j.get("status", {})
    print("privacy", st.get("privacyStatus"), "| goes public", st.get("publishAt", "now"), "| made for kids", st.get("selfDeclaredMadeForKids"),
          "| AI disclosure", st.get("containsSyntheticMedia"))
    return vid


def thumbnail(tok, ep, vid):
    th = next((os.path.join(ep, n) for n in ("thumbnail.png", "thumbnail.jpg") if os.path.exists(os.path.join(ep, n))), None)
    if not th: print("no thumbnail, YouTube picks a frame"); return
    for _ in range(40):   # Shorts thumbnails can be set once processing has finished
        j = req("GET", f"{API}/youtube/v3/videos?part=processingDetails,status&id={vid}", tok)
        ps = (j.get("items") or [{}])[0].get("processingDetails", {}).get("processingStatus")
        if ps in ("succeeded", "failed", "terminated"): break
        time.sleep(30)
    print("processing:", ps)
    data = open(th, "rb").read()
    try:
        req("POST", f"{API}/upload/youtube/v3/thumbnails/set?videoId={vid}", tok, data=data,
            headers={"Content-Type": "image/jpeg" if th.endswith(".jpg") else "image/png", "Content-Length": str(len(data))})
        print("thumbnail set")
    except SystemExit as e:
        print("::warning::thumbnail not set (the channel may need phone verification):", str(e)[:400])


def record(ep, vid):
    p = "state/posted.json"
    s = json.load(open(p)) if os.path.exists(p) else {}
    s[os.path.basename(ep.rstrip("/"))] = {"video_id": vid, "posted_at": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"), "via": "API", **({"publish_at": WHEN} if WHEN else {})}
    json.dump(s, open(p, "w"), indent=1)


if __name__ == "__main__":
    tok = access_token()
    if sys.argv[1] == "--check":
        check(tok)
    elif sys.argv[1] == "--thumbnail":            # retry a custom thumbnail: --thumbnail EPISODE_DIR VIDEO_ID
        thumbnail(tok, sys.argv[2], sys.argv[3])
    else:
        ep, video = sys.argv[1], sys.argv[2]
        # Channels that are not phone-verified cannot upload videos longer than 15 minutes.
        secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                                    capture_output=True, text=True).stdout.strip() or 0)
        limit = CFG.get("max_video_seconds", 899)
        print(f"length {int(secs // 60)}:{int(secs % 60):02d}")
        if secs > limit:
            sys.exit(f"::error::video is {secs:.0f} s, over the {limit} s limit for this channel (15 minutes until it is verified); shorten the script")
        check(tok)
        vid = upload(tok, ep, video)
        if not vid:
            print("nothing uploaded"); sys.exit(0)
        record(ep, vid)
        thumbnail(tok, ep, vid)
        if os.environ.get("GITHUB_STEP_SUMMARY"):
            open(os.environ["GITHUB_STEP_SUMMARY"], "a").write(f"Uploaded https://youtu.be/{vid}\n")
