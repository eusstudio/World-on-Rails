#!/usr/bin/env python3
"""Grid of Commons photos (thumbnails), numbered: python3 tools/photo_sheet.py OUT.jpg "name" ..."""
import os, sys, time
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, "tools"); import fetch_media
out = sys.argv[1]; names = sys.argv[2:]
f = ImageFont.truetype("fonts/Inter-Bold.otf", 30); tiles = []
for i, n in enumerate(names, 1):
    try:
        fetch_media.get(n, "/tmp/ph.bin", width=640); im = Image.open("/tmp/ph.bin").convert("RGB")
        print(f"{i}: {n} ok {im.size}", flush=True)
    except BaseException as e:
        print(f"{i}: {n} FAILED {e}", flush=True); im = Image.new("RGB", (640, 400))
    im.thumbnail((640, 400)); t = Image.new("RGB", (640, 400)); t.paste(im, ((640 - im.width) // 2, (400 - im.height) // 2))
    d = ImageDraw.Draw(t); d.rectangle((0, 0, 60, 40), fill=(0, 0, 0)); d.text((6, 3), str(i), font=f, fill=(255, 220, 0))
    tiles.append(t); time.sleep(1)
cols = 5; rows = (len(tiles) + cols - 1) // cols; sheet = Image.new("RGB", (cols * 640, rows * 400))
for i, t in enumerate(tiles): sheet.paste(t, ((i % cols) * 640, (i // cols) * 400))
sheet.save(out, quality=85)
