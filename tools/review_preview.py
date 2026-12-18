#!/usr/bin/env python3
"""Frame sheets (one frame every 4 s, time-stamped) plus per-frame brightness and sharpness of a dry-run preview."""
import subprocess, sys, json
import numpy as np
from PIL import Image, ImageDraw
src, out = sys.argv[1], sys.argv[2]
d = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", src], capture_output=True, text=True).stdout)
step, cols, rows = 4.0, 6, 8
ts = [t for t in np.arange(1.0, d, step)]
frames = []
for t in ts:
    r = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", src, "-frames:v", "1", "-vf", "scale=640:360", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"], capture_output=True)
    if len(r.stdout) == 640 * 360 * 3: frames.append((t, np.frombuffer(r.stdout, np.uint8).reshape(360, 640, 3)))
low = []
for t, a in frames:
    g = a.mean(axis=2)
    lap = np.abs(4 * g[1:-1, 1:-1] - g[:-2, 1:-1] - g[2:, 1:-1] - g[1:-1, :-2] - g[1:-1, 2:]).mean()
    print(f"{int(t // 60)}:{int(t % 60):02d} bright {g.mean():5.1f} contrast {g.std():5.1f} sharp {lap:5.2f}")
    if g.mean() < 60 or lap < 3: low.append(f"{int(t // 60)}:{int(t % 60):02d}")
print("dark or soft frames:", low)
per = cols * rows
for k in range(0, len(frames), per):
    sheet = Image.new("RGB", (cols * 640, rows * 360), (0, 0, 0)); dr = ImageDraw.Draw(sheet)
    for i, (t, a) in enumerate(frames[k:k + per]):
        x, y = (i % cols) * 640, (i // cols) * 360
        sheet.paste(Image.fromarray(a), (x, y)); dr.rectangle((x, y, x + 90, y + 26), fill=(0, 0, 0))
        dr.text((x + 6, y + 6), f"{int(t // 60)}:{int(t % 60):02d}", fill=(255, 255, 0))
    sheet.save(f"{out}_{k // per + 1}.jpg", quality=80)
