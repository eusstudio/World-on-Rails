#!/usr/bin/env python3
"""s2 research only: contact sheet of Commons images, numbered. args: out.jpg name1 name2 ..."""
import sys, os
sys.path.insert(0, "tools"); import fetch_media as F
from PIL import Image, ImageDraw, ImageFont
out, names = sys.argv[1], sys.argv[2:]
W, H = 640, 480; cols = 4; rows = (len(names) + cols - 1) // cols
sheet = Image.new("RGB", (W * cols, H * rows), (0, 0, 0)); d = ImageDraw.Draw(sheet)
f = ImageFont.truetype("fonts/Inter-Bold.otf", 30)
for i, n in enumerate(names):
    try:
        F.get(n, "/tmp/t.img", width=800); im = Image.open("/tmp/t.img").convert("RGB")
        print(f"thumb {i+1}: {n}: {im.size}")
        im.thumbnail((W, H - 40)); x, y = (i % cols) * W, (i // cols) * H
        sheet.paste(im, (x + (W - im.width) // 2, y + 40))
        d.text((x + 8, y + 4), f"{i+1}", font=f, fill=(255, 255, 0))
    except Exception as e: print("fail", n, e)
sheet.save(out, quality=85)
