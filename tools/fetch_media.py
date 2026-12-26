#!/usr/bin/env python3
"""Fetch an episode's real footage and photos from Wikimedia Commons (runs on GitHub's runner).

  python3 tools/fetch_media.py episodes/<id>

Reads episodes/<id>/media.txt:
  clip  | Commons file name | start seconds | length seconds   -> clips/<safe name>.mp4
  photo | Commons file name | local name                       -> img/<local name>
  music | Commons file name | start seconds (optional)         -> music.<ext> (background music)
Lines starting with # are skipped. Files already present are kept.
"""
import os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request

UA = "WorldOnRails-media-fetch/1.1 (https://github.com/eusstudio/World-on-Rails; free-licence footage for credited videos) python-urllib/3"


def safe(name):
    stem = re.sub(r"[^A-Za-z0-9]", "_", os.path.splitext(name)[0])
    if not name.isascii():  # keep non-ASCII names apart
        stem = stem[:40] + "_" + __import__("hashlib").md5(name.encode()).hexdigest()[:8]
    return stem + ".mp4"


def plain(name):
    """The name before non-ASCII names got a hash (episodes written before 13 Dec 2026 use it)."""
    return re.sub(r"[^A-Za-z0-9]", "_", os.path.splitext(name)[0]) + ".mp4"


def alias(out, old, counts):
    """Also keep the file under its older name, when no other file in the list shares that name."""
    o = os.path.join(os.path.dirname(out), old)
    if o != out and counts.get(old, 0) == 1 and not os.path.exists(o) and os.path.exists(out):
        os.link(out, o)


def get(name, dest, width=None):
    url = "https://commons.wikimedia.org/wiki/Special:FilePath/" + urllib.parse.quote(name)
    if width: url += f"?width={width}"
    # Commons answers "429 Too many requests" when busy: wait as long as it asks (Retry-After), growing,
    # for up to about half an hour in all, so a busy spell never costs the day's post.
    for attempt in range(12):
        wait = min(30 * (attempt + 1), 240)
        try:
            req = urllib.request.Request(url, headers={"User-Agent": UA})
            with urllib.request.urlopen(req, timeout=300) as r, open(dest, "wb") as f:
                while True:
                    b = r.read(1 << 20)
                    if not b: break
                    f.write(b)
            if os.path.getsize(dest) > 1000: return
        except urllib.error.HTTPError as e:
            try: wait = max(wait, min(int(e.headers.get("Retry-After") or 0), 600))
            except ValueError: pass
            print("retry", name, e, "wait", wait, flush=True)
        except Exception as e:
            print("retry", name, e, "wait", wait, flush=True)
        time.sleep(wait)
    sys.exit(f"could not download {name}")


def main(ep):
    os.makedirs(os.path.join(ep, "clips"), exist_ok=True)
    os.makedirs(os.path.join(ep, "img"), exist_ok=True)
    path = os.path.join(ep, "media.txt")
    if not os.path.exists(path):
        print("no media.txt; nothing to fetch"); return
    lines = [l.strip() for l in open(path, encoding="utf-8")]
    counts = {}
    for l in lines:
        p = [x.strip() for x in l.split("|")]
        if l and not l.startswith("#") and p[0] == "clip": counts[plain(p[1])] = counts.get(plain(p[1]), 0) + 1
    for line in lines:
        if not line or line.startswith("#"): continue
        parts = [p.strip() for p in line.split("|")]
        kind = parts[0]
        if kind == "clip":
            name, start, length = parts[1], parts[2], parts[3]
            out = os.path.join(ep, "clips", safe(name))
            if os.path.exists(out): alias(out, plain(name), counts); continue
            src = os.path.join(ep, "clips", "_src.bin")
            print("clip", name); get(name, src)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", start, "-t", length, "-i", src, "-an",
                            "-vf", "scale=-2:'min(2160,ih)'", "-c:v", "libx264", "-crf", "16", "-preset", "veryfast", out], check=True)
            os.remove(src)
            alias(out, plain(name), counts)
        elif kind == "music":     # background music; a failed download means narration only, never a failed run
            name = parts[1]; ext = os.path.splitext(name)[1].lower() or ".ogg"
            out = os.path.join(ep, "music" + ext)
            if os.path.exists(out): continue
            try:
                print("music", name); get(name, out)
                if len(parts) > 2 and parts[2]: open(os.path.join(ep, "music_start.txt"), "w").write(parts[2])
            except BaseException as e:
                print("::warning::music download failed, the Short will have narration only:", e)
                if os.path.exists(out): os.remove(out)
        elif kind == "photo":
            name, local = parts[1], parts[2]
            out = os.path.join(ep, "img", local)
            if os.path.exists(out): continue
            print("photo", name); get(name, out + ".dl", width=3840)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", out + ".dl", out], check=True)
            os.remove(out + ".dl")
        time.sleep(1)


if __name__ == "__main__":
    main(sys.argv[1])
