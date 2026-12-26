"""Fetch the chosen Commons clips and photos at source resolution (max 2160 lines) into EP/clips and EP/img.
request/clips.txt lines:  clip|Commons file name   (whole file)   or   photo|Commons file name
                          or   clip|Commons file name|start|seconds   (only that window, for very long videos:
                               the file is downloaded once, each window is cut to <local name>_<start>.mp4)
                          or   music|Commons file name   (background music, played in list order)
Writes EP/credits.json with author and licence for each file."""
import json, os, re, subprocess, sys, time, urllib.error, urllib.parse, urllib.request
UA = "WorldOnRailsFootageFetch/1.2 (https://github.com/eusstudio/World-on-Rails; free-licence footage for credited videos) python-urllib/3"
API = "https://commons.wikimedia.org/w/api.php?"
EP = sys.argv[1] if len(sys.argv) > 1 else "ep"
os.makedirs(f"{EP}/clips", exist_ok=True); os.makedirs(f"{EP}/img", exist_ok=True)
def get(url, binary=False):
    for k in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r:
                return r.read() if binary else json.loads(r.read())
        except urllib.error.HTTPError as e:
            wait = max(min(int(e.headers.get("Retry-After") or 0) if (e.headers.get("Retry-After") or "0").isdigit() else 0, 600), min(30 * (k + 1), 240))
            print("retry", e, "wait", wait, flush=True); time.sleep(wait)
        except Exception as e:
            print("retry", e, flush=True); time.sleep(min(30 * (k + 1), 240))
    raise RuntimeError("failed " + url)
def fetch_to(url, dest):
    """Stream a (possibly multi-GB) file to disk."""
    for k in range(12):
        try:
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=300) as r, open(dest, "wb") as f:
                while True:
                    b = r.read(1 << 22)
                    if not b: break
                    f.write(b)
            return
        except urllib.error.HTTPError as e:
            wait = max(min(int(e.headers.get("Retry-After") or 0) if (e.headers.get("Retry-After") or "0").isdigit() else 0, 600), min(30 * (k + 1), 240)); print("retry", e, "wait", wait, flush=True); time.sleep(wait)
        except Exception as e:
            print("retry", e, flush=True); time.sleep(min(30 * (k + 1), 240))
    raise RuntimeError("failed " + url)
def strip(s): return re.sub(r"<[^>]+>", "", s or "").strip()
def local(name):
    # Non-ASCII names (e.g. Chinese) would all collapse to underscores, so add a short hash to keep them apart.
    stem = re.sub(r"[^A-Za-z0-9]", "_", os.path.splitext(name)[0])
    if not name.isascii(): stem = stem[:40] + "_" + __import__("hashlib").md5(name.encode()).hexdigest()[:8]
    return stem
def plain(name): return re.sub(r"[^A-Za-z0-9]", "_", os.path.splitext(name)[0])   # name used before 13 Dec 2026
LIST = f"{EP}/clips.txt" if os.path.exists(f"{EP}/clips.txt") else "request/clips.txt"
lines = [l.strip() for l in open(LIST, encoding="utf-8") if l.strip() and not l.startswith("#")]
from collections import Counter
counts = Counter(plain(l.split("|")[1]) for l in lines)
def alias(out, name):
    """Episodes written before non-ASCII names got a hash look for the plain name; keep both when it is unique."""
    o = os.path.join(os.path.dirname(out), plain(name) + os.path.splitext(out)[1])
    if o != out and counts[plain(name)] == 1 and not os.path.exists(o) and os.path.exists(out):
        os.link(out, o)
        return os.path.basename(o)
credits = {}
nmus = 0
for line in lines:
    kind, name, *rest = line.split("|")
    time.sleep(0.5)
    q = dict(action="query", prop="imageinfo", iiprop="url|size|extmetadata", titles="File:" + name,
             iiextmetadatafilter="LicenseShortName|Artist", format="json", formatversion="2")
    if kind == "photo": q["iiurlwidth"] = 3840  # Wikimedia asks for its standard thumbnail sizes instead of large originals
    j = get(API + urllib.parse.urlencode(q))
    ii = j["query"]["pages"][0]["imageinfo"][0]; m = ii.get("extmetadata", {})
    by = strip(m.get("Artist", {}).get("value"))[:60]; lic = strip(m.get("LicenseShortName", {}).get("value"))
    raw = f"/tmp/raw_{local(name)}"
    src = ii.get("thumburl") if kind == "photo" and (ii.get("width") or 0) > 3840 else ii["url"]
    if kind == "clip" and len(rest) >= 2:          # a window of a long video: download once, cut each window
        out = f"{EP}/clips/{local(name)}_{int(float(rest[0]))}.mp4"
        if not os.path.exists(out):
            if not os.path.exists(raw):
                for old in [f for f in os.listdir("/tmp") if f.startswith("raw_")]: os.remove("/tmp/" + old)   # free disk
                t0 = time.time(); fetch_to(src, raw); print(f"downloaded {name} in {time.time() - t0:.0f}s", flush=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", rest[0], "-t", rest[1], "-i", raw, "-an",
                            "-vf", "scale=-2:'min(2160,ih)'", "-c:v", "libx264", "-crf", "15", "-preset", "veryfast",
                            "-pix_fmt", "yuv420p", out], check=True)
        credits[os.path.basename(out)] = {"file": name, "by": by, "lic": lic, "w": ii.get("width"), "h": ii.get("height")}
        print("ok window", name, rest[0], rest[1], lic, flush=True)
        continue
    if not os.path.exists(raw): open(raw, "wb").write(get(src, binary=True)); time.sleep(3)
    if kind == "clip":
        out = f"{EP}/clips/{local(name)}{os.path.splitext(name)[1].lower()}"
        if not os.path.exists(out): os.replace(raw, out)
    elif kind == "music":
        os.makedirs(f"{EP}/music", exist_ok=True); nmus += 1
        out = f"{EP}/music/{nmus:02d}_{local(name)}{os.path.splitext(name)[1].lower()}"
        if not os.path.exists(out): os.replace(raw, out)
    else:
        out = f"{EP}/img/{local(name)}.jpg"
        try:
            from PIL import Image
            Image.MAX_IMAGE_PIXELS = None
            im = Image.open(raw); im = im.convert("RGB") if im.mode != "I;16" else im.point(lambda v: v / 256).convert("RGB")
            if im.width > 6000: im = im.resize((6000, round(im.height * 6000 / im.width)), Image.LANCZOS)
            im.save(out, quality=94)
        except Exception as e:
            print("PIL failed, trying ffmpeg", e, flush=True)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", raw, "-vf", "scale='min(6000,iw)':-2", "-q:v", "2", out], check=True)
    credits[os.path.basename(out)] = {"file": name, "by": by, "lic": lic, "w": ii.get("width"), "h": ii.get("height")}
    o = alias(out, name) if kind != "music" else None
    if o: credits[o] = credits[os.path.basename(out)]
    print("ok", kind, name, ii.get("width"), ii.get("height"), lic, flush=True)
json.dump(credits, open(f"{EP}/credits.json", "w"), indent=1, ensure_ascii=False)
