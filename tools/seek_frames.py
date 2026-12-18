#!/usr/bin/env python3
"""Contact sheet of a long Commons video without downloading it: seeks over HTTP for each frame.
  python3 tools/seek_frames.py OUTPREFIX "File name.webm|start|length[|frames]" ...
Prints size, duration and resolution; writes OUTPREFIX_<n>.jpg (6 columns, time stamped)."""
import json, os, subprocess, sys, urllib.parse, urllib.request
from PIL import Image, ImageDraw, ImageFont
UA = "WorldOnRailsFootageFetch/1.1 (free-licence footage for credited videos) python-urllib/3"
def info(name):
    import time
    for k in range(6):
        try: return info1(name)
        except Exception as e: print("info retry", str(e)[:80], flush=True); time.sleep(20 * (k + 1))
    return info1(name)
def info1(name):
    q = dict(action="query", prop="imageinfo", iiprop="url|size", titles="File:" + name, format="json", formatversion="2")
    r = urllib.request.urlopen(urllib.request.Request("https://commons.wikimedia.org/w/api.php?" + urllib.parse.urlencode(q), headers={"User-Agent": UA}), timeout=60)
    return json.loads(r.read())["query"]["pages"][0]["imageinfo"][0]
pre = sys.argv[1]; LAST = [None]
f = ImageFont.truetype("fonts/Inter-Bold.otf", 26)
for n, item in enumerate(sys.argv[2:], 1):
    p = item.split("|"); name = p[0]
    ii = info(name)
    import time as _t; t0 = _t.time()
    if LAST[0] != name:
        ok = False
        for att in range(8):
            try:
                rq = urllib.request.Request(ii["url"], headers={"User-Agent": UA})
                with urllib.request.urlopen(rq, timeout=600) as rr, open("/tmp/full.bin", "wb") as fo:
                    while True:
                        b = rr.read(1 << 22)
                        if not b: break
                        fo.write(b)
                ok = True; break
            except Exception as e:
                wait = 30 * (att + 1)
                try: wait = max(wait, int(e.headers.get("Retry-After") or 0))
                except Exception: pass
                print("retry", name, str(e)[:80], "wait", wait, flush=True); _t.sleep(wait)
        if not ok: print(f"SKIPPED {name}", flush=True); continue
        LAST[0] = name; _t.sleep(5)
    url = "/tmp/full.bin"
    print("downloaded in", int(_t.time() - t0), "s", flush=True)
    d = float(ii.get("duration") or 0)
    st = float(p[1]) if len(p) > 1 else 0.0
    ln = float(p[2]) if len(p) > 2 else (d - st)
    k = int(p[3]) if len(p) > 3 else 24
    print(f"{os.path.basename(pre)}_{n}: {name}: {ii.get('size', 0) / 1e6:.0f} MB, {d:.0f}s, {ii.get('width')}x{ii.get('height')}", flush=True)
    tiles = []
    for i in range(k):
        t = st + ln * (i + 0.5) / k
        out = f"/tmp/sf_{i}.png"
        import time
        for tries in range(5):
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{t:.2f}", "-i", url, "-frames:v", "1",
                                "-vf", "scale=480:-2", out], capture_output=True, text=True, timeout=240)
            if "429" not in r.stderr: break
            time.sleep(15 * (tries + 1))
        ok = r.returncode == 0 and os.path.exists(out)
        im = Image.open(out).convert("RGB") if ok else Image.new("RGB", (480, 270))
        if i < 3 or not ok:
            import numpy as np
            print("frame", i, int(t), "rc", r.returncode, "mean", float(np.asarray(im).mean()), r.stderr[-300:].replace("\n", " / "), flush=True)
        dr = ImageDraw.Draw(im); dr.rectangle((0, 0, 110, 34), fill=(0, 0, 0)); dr.text((6, 3), f"{int(t)}s", font=f, fill=(255, 220, 0))
        tiles.append(im)
        if os.path.exists(out): os.remove(out)
    w, h = tiles[0].size; cols = 6; rows = (k + cols - 1) // cols
    sheet = Image.new("RGB", (cols * w, rows * h))
    for i, im in enumerate(tiles): sheet.paste(im.resize((w, h)), ((i % cols) * w, (i // cols) * h))
    sheet.save(f"{pre}_{n}.jpg", quality=85)
