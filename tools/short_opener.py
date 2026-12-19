"""Opener card for Shorts (the channel's vertical template, after Nad's bullet-train design):
a bright, sharp hero shot; a red brush banner with a flag and the title; a huge yellow headline number;
a red and a yellow brush claim; a red arrow at the train; a torn-paper box with a curiosity question
(part in red) and a big red question mark.

EP/opener.json:
  {"flag": "JP",                                   # JP CH US GB-SCT GB DE AT CN IN FR TH NO HK BR VN RU PT (or omit)
   "title": "Japan's Bullet Train",
   "headline": "60 YEARS",
   "claims": ["0 Crash Deaths!", "Billions of Riders!"],        # red brush (white text), yellow brush (black text)
   "question": "What's the Secret Behind {This Record}?",       # {} = red
   "source": {"clip": "Commons file.webm", "t": 7} or {"photo": "Commons file.jpg"} or {"local": "img/x.png"},
   "crop": [cx, cy, zoom],                          # relative centre and zoom of the crop
   "band": true,                                    # default for landscape sources: the picture fills the lower 70%
   "box_y": 0.775,                                  # top of the question box
   "arrow": [[x0, y0], [x1, y1]],                   # relative: from (near the claims) to the train
   "seconds": 1.0}

Usage:
  python3 tools/short_opener.py EP --card            # writes EP/opener.png (1080x1920) only
  python3 tools/short_opener.py EP VIDEO.mp4          # also writes VIDEO_open.mp4 with the card as a 1 s opener
                                                      # (audio pushed back to match) and EP/thumbnail.jpg; prints its path
"""
import json, math, os, random, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from PIL import Image, ImageDraw, ImageFilter, ImageFont

W, H = 1080, 1920
FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts")
BI = os.path.join(FD, "Inter-BlackItalic.otf")
YEL, ORA, RED, WHITE, BLACK = (255, 222, 0), (255, 150, 0), (222, 16, 22), (255, 255, 255), (0, 0, 0)


def font(s): return ImageFont.truetype(BI, int(s))


def cover(im, cx=0.5, cy=0.5, zoom=1.0):
    ar = W / H; iw, ih = im.size
    ch = ih / zoom; cw = ch * ar
    if cw > iw / zoom: cw = iw / zoom; ch = cw / ar
    x = min(max(cx * iw - cw / 2, 0), iw - cw); y = min(max(cy * ih - ch / 2, 0), ih - ch)
    return im.crop((int(x), int(y), int(x + cw), int(y + ch))).resize((W, H), Image.LANCZOS)


def shadowed_text(im, xy, t, f, fill, stroke, shadow=(6, 9)):
    sh = Image.new("L", im.size, 0)
    ImageDraw.Draw(sh).text((xy[0] + shadow[0], xy[1] + shadow[1]), t, font=f, fill=200, stroke_width=stroke)
    im.paste(BLACK, (0, 0), sh.filter(ImageFilter.GaussianBlur(7)))
    ImageDraw.Draw(im).text(xy, t, font=f, fill=fill, stroke_width=stroke, stroke_fill=BLACK)


def gradient_text(im, xy, t, f, stroke):
    """Yellow-to-orange text with a thick black outline and a soft shadow."""
    bbox = ImageDraw.Draw(im).textbbox(xy, t, font=f, stroke_width=stroke)
    sh = Image.new("L", im.size, 0)
    ImageDraw.Draw(sh).text((xy[0] + 8, xy[1] + 12), t, font=f, fill=220, stroke_width=stroke)
    im.paste(BLACK, (0, 0), sh.filter(ImageFilter.GaussianBlur(9)))
    ImageDraw.Draw(im).text(xy, t, font=f, fill=BLACK, stroke_width=stroke, stroke_fill=BLACK)
    m = Image.new("L", im.size, 0); ImageDraw.Draw(m).text(xy, t, font=f, fill=255)
    g = Image.new("RGB", im.size, YEL); gd = ImageDraw.Draw(g)
    top, bot = bbox[1], bbox[3]
    for y in range(max(0, top), min(im.height, bot)):
        k = (y - top) / max(1, bot - top); k = max(0.0, (k - 0.35) / 0.65)
        gd.line([(0, y), (im.width, y)], fill=tuple(int(a + (b - a) * k) for a, b in zip(YEL, ORA)))
    hl = Image.new("L", im.size, 0); ImageDraw.Draw(hl).text((xy[0], xy[1] - 4), t, font=f, fill=90)
    im.paste(g, (0, 0), m)
    im.paste((255, 255, 210), (0, 0), Image.composite(hl, Image.new("L", im.size, 0), m).filter(ImageFilter.GaussianBlur(3)).point(lambda v: v // 3))


def brush(size, color, seed=3):
    w, h = size; rnd = random.Random(seed)
    m = Image.new("L", (w, h), 0); d = ImageDraw.Draw(m)
    top = [(x, rnd.randint(0, h // 9)) for x in range(int(w * 0.02), int(w * 0.985), 16)]
    bot = [(x, h - rnd.randint(0, h // 9)) for x in range(int(w * 0.985), int(w * 0.02), -16)]
    left = [(rnd.randint(0, int(w * 0.05)), y) for y in range(h, 0, -12)]
    right = [(w - rnd.randint(0, int(w * 0.06)), y) for y in range(0, h, 12)]
    d.polygon(top + right + bot + left, fill=255)
    for _ in range(22):
        y = rnd.randint(0, h); L = rnd.randint(int(w * 0.04), int(w * 0.14)); th = rnd.randint(2, 8)
        if rnd.random() < 0.5: d.line([(w - L, y), (w + 4, y + rnd.randint(-5, 5))], fill=255, width=th)
        else: d.line([(-4, y), (L, y + rnd.randint(-5, 5))], fill=255, width=th)
    for _ in range(10):   # spatter
        x = rnd.choice([rnd.randint(0, int(w * 0.08)), rnd.randint(int(w * 0.92), w)]); y = rnd.randint(0, h); r = rnd.randint(2, 6)
        d.ellipse([x - r, y - r, x + r, y + r], fill=255)
    m = m.filter(ImageFilter.GaussianBlur(0.9))
    tile = Image.new("RGBA", (w, h), color + (0,)); tile.putalpha(m)
    shade = Image.new("RGBA", (w, h), tuple(int(c * 0.55) for c in color) + (0,))
    g = Image.new("L", (w, h), 0); gd = ImageDraw.Draw(g)
    for y in range(h): gd.line([(0, y), (w, y)], fill=int(110 * (y / h) ** 1.5))
    shade.putalpha(Image.composite(g, Image.new("L", (w, h), 0), m))
    return Image.alpha_composite(tile, shade)


def paste_shadowed(im, layer, xy, blur=10, off=(6, 10), alpha=170):
    a = layer.split()[3].point(lambda v: v * alpha // 255)
    sh = Image.new("L", im.size, 0); sh.paste(a, (xy[0] + off[0], xy[1] + off[1]))
    im.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(blur)))
    im.alpha_composite(layer, xy)


def flag(code, w=170, h=114):
    f = Image.new("RGB", (w, h), WHITE); d = ImageDraw.Draw(f)
    if code == "JP":
        r = h * 0.3; d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=(188, 0, 45))
    elif code == "CH":
        f = Image.new("RGB", (h, h), (218, 41, 28)); d = ImageDraw.Draw(f); a, b = h * 0.19, h * 0.31
        d.rectangle([h / 2 - a / 2, h / 2 - b, h / 2 + a / 2, h / 2 + b], fill=WHITE)
        d.rectangle([h / 2 - b, h / 2 - a / 2, h / 2 + b, h / 2 + a / 2], fill=WHITE)
    elif code == "DE":
        for i, c in enumerate([(0, 0, 0), (221, 0, 0), (255, 206, 0)]): d.rectangle([0, i * h / 3, w, (i + 1) * h / 3], fill=c)
    elif code == "AT":
        for i, c in enumerate([(200, 16, 46), WHITE, (200, 16, 46)]): d.rectangle([0, i * h / 3, w, (i + 1) * h / 3], fill=c)
    elif code == "IN":
        for i, c in enumerate([(255, 153, 51), WHITE, (19, 136, 8)]): d.rectangle([0, i * h / 3, w, (i + 1) * h / 3], fill=c)
        r = h / 7.5; d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], outline=(0, 0, 128), width=3)
        for k in range(24):
            a = k * math.pi / 12; d.line([(w / 2, h / 2), (w / 2 + r * math.cos(a), h / 2 + r * math.sin(a))], fill=(0, 0, 128), width=1)
    elif code == "CN":
        d.rectangle([0, 0, w, h], fill=(222, 41, 16))
        def star(cx, cy, r, rot=0):
            pts = [(cx + (r if k % 2 == 0 else r * 0.382) * math.sin(rot + k * math.pi / 5), cy - (r if k % 2 == 0 else r * 0.382) * math.cos(rot + k * math.pi / 5)) for k in range(10)]
            d.polygon(pts, fill=(255, 222, 0))
        u = h / 20; star(5 * u, 5 * u, 3 * u)
        for x, y in [(10, 2), (12, 4), (12, 7), (10, 9)]: star(x * u, y * u, u, math.atan2(y - 5, x - 5) + math.pi / 2)
    elif code == "US":
        for i in range(13): d.rectangle([0, i * h / 13, w, (i + 1) * h / 13], fill=(178, 34, 52) if i % 2 == 0 else WHITE)
        cw, chh = w * 0.4, h * 7 / 13; d.rectangle([0, 0, cw, chh], fill=(60, 59, 110))
        for r in range(9):
            for c in range(6 if r % 2 == 0 else 5):
                x = cw / 12 * (2 * c + 1 + (r % 2)); y = chh / 10 * (r + 1); d.ellipse([x - 2.6, y - 2.6, x + 2.6, y + 2.6], fill=WHITE)
    elif code == "GB-SCT":
        d.rectangle([0, 0, w, h], fill=(0, 94, 184)); t = h * 0.2
        d.line([(0, 0), (w, h)], fill=WHITE, width=int(t)); d.line([(0, h), (w, 0)], fill=WHITE, width=int(t))
    elif code == "GB":
        d.rectangle([0, 0, w, h], fill=(1, 33, 105)); t = h * 0.2
        d.line([(0, 0), (w, h)], fill=WHITE, width=int(t)); d.line([(0, h), (w, 0)], fill=WHITE, width=int(t))
        d.line([(0, 0), (w, h)], fill=(200, 16, 46), width=int(t * 0.35)); d.line([(0, h), (w, 0)], fill=(200, 16, 46), width=int(t * 0.35))
        d.rectangle([w / 2 - h / 6, 0, w / 2 + h / 6, h], fill=WHITE); d.rectangle([0, h / 3, w, 2 * h / 3], fill=WHITE)
        d.rectangle([w / 2 - h / 10, 0, w / 2 + h / 10, h], fill=(200, 16, 46)); d.rectangle([0, h / 2 - h / 10, w, h / 2 + h / 10], fill=(200, 16, 46))
    elif code == "FR":
        for i, c in enumerate([(0, 35, 149), WHITE, (237, 41, 57)]): d.rectangle([i * w / 3, 0, (i + 1) * w / 3, h], fill=c)
    elif code == "TH":
        for y0, y1, c in [(0, 1, (165, 25, 49)), (1, 2, WHITE), (2, 4, (45, 42, 74)), (4, 5, WHITE), (5, 6, (165, 25, 49))]:
            d.rectangle([0, y0 * h / 6, w, y1 * h / 6], fill=c)
    elif code == "NO":
        u, v = w / 22, h / 16; d.rectangle([0, 0, w, h], fill=(186, 12, 47))
        d.rectangle([6 * u, 0, 10 * u, h], fill=WHITE); d.rectangle([0, 6 * v, w, 10 * v], fill=WHITE)
        d.rectangle([7 * u, 0, 9 * u, h], fill=(0, 32, 91)); d.rectangle([0, 7 * v, w, 9 * v], fill=(0, 32, 91))
    elif code == "HK":
        d.rectangle([0, 0, w, h], fill=(222, 41, 16))
        for k in range(5):
            a = k * 2 * math.pi / 5 - math.pi / 2; cx, cy = w / 2 + h * 0.2 * math.cos(a), h / 2 + h * 0.2 * math.sin(a)
            d.ellipse([cx - h * 0.11, cy - h * 0.06, cx + h * 0.11, cy + h * 0.06], fill=WHITE)
    elif code == "BR":
        d.rectangle([0, 0, w, h], fill=(0, 156, 59))
        d.polygon([(w * 0.08, h / 2), (w / 2, h * 0.1), (w * 0.92, h / 2), (w / 2, h * 0.9)], fill=(255, 223, 0))
        r = h * 0.25; d.ellipse([w / 2 - r, h / 2 - r, w / 2 + r, h / 2 + r], fill=(0, 39, 118))
    elif code == "VN":
        d.rectangle([0, 0, w, h], fill=(218, 37, 29)); r = h * 0.3
        pts = [(w / 2 + (r if k % 2 == 0 else r * 0.382) * math.sin(k * math.pi / 5), h / 2 - (r if k % 2 == 0 else r * 0.382) * math.cos(k * math.pi / 5)) for k in range(10)]
        d.polygon(pts, fill=(255, 205, 0))
    elif code == "RU":
        for i, c in enumerate([WHITE, (0, 57, 166), (213, 43, 30)]): d.rectangle([0, i * h / 3, w, (i + 1) * h / 3], fill=c)
    elif code == "PT":
        d.rectangle([0, 0, w, h], fill=(218, 41, 28)); d.rectangle([0, 0, w * 0.4, h], fill=(4, 106, 56))
        r = h * 0.22; d.ellipse([w * 0.4 - r, h / 2 - r, w * 0.4 + r, h / 2 + r], outline=(255, 225, 0), width=4)
        s = h * 0.11; d.rectangle([w * 0.4 - s * 0.8, h / 2 - s, w * 0.4 + s * 0.8, h / 2 + s], fill=WHITE, outline=(218, 41, 28), width=2)
    else:
        return None
    f = f.convert("RGBA")
    # gentle wave shading so it reads as cloth
    sh = Image.new("L", f.size, 0); sd = ImageDraw.Draw(sh)
    for x in range(f.width): sd.line([(x, 0), (x, f.height)], fill=int(40 + 40 * math.sin(x / f.width * 2 * math.pi * 1.2)))
    f = Image.composite(Image.new("RGBA", f.size, (0, 0, 0, 255)), f, sh.point(lambda v: v // 2))
    b = Image.new("RGBA", (f.width + 10, f.height + 10), WHITE + (255,)); b.alpha_composite(f, (5, 5))
    return b.rotate(4, expand=True, resample=Image.BICUBIC)


def arrow(im, p0, p2, bend=-0.35):
    """Thick red curved arrow from p0 to p2 with a black edge."""
    d = ImageDraw.Draw(im)
    mx, my = (p0[0] + p2[0]) / 2, (p0[1] + p2[1]) / 2; dx, dy = p2[0] - p0[0], p2[1] - p0[1]
    p1 = (mx - dy * bend, my + dx * bend)
    pts = [((1 - t) ** 2 * p0[0] + 2 * (1 - t) * t * p1[0] + t * t * p2[0], (1 - t) ** 2 * p0[1] + 2 * (1 - t) * t * p1[1] + t * t * p2[1]) for t in [i / 120 for i in range(121)]]
    ang = math.atan2(p2[1] - pts[-8][1], p2[0] - pts[-8][0]); L = 70
    end = (p2[0] - 0.6 * L * math.cos(ang), p2[1] - 0.6 * L * math.sin(ang))
    body = [p for p in pts if math.dist(p, p2) > 0.6 * L] + [end]
    tri = [p2, (p2[0] - L * math.cos(ang - 0.55), p2[1] - L * math.sin(ang - 0.55)), (p2[0] - L * math.cos(ang + 0.55), p2[1] - L * math.sin(ang + 0.55))]
    d.line(body, fill=BLACK, width=30, joint="curve"); d.polygon(tri, fill=BLACK, outline=BLACK, width=8)
    d.line(body, fill=RED, width=20, joint="curve"); d.polygon(tri, fill=RED)


def torn_box(w, h, seed=5):
    rnd = random.Random(seed)
    top = [(x, rnd.randint(0, 22)) for x in range(0, w + 1, 14)]
    bot = [(x, h - rnd.randint(0, 22)) for x in range(w, -1, -14)]
    m = Image.new("L", (w, h), 0); ImageDraw.Draw(m).polygon(top + [(w, h // 2)] + bot + [(0, h // 2)], fill=255)
    paper = Image.new("RGBA", (w, h), (250, 248, 242, 0)); pd = ImageDraw.Draw(paper)
    for _ in range(900):   # light paper grain
        x, y = rnd.randint(0, w - 1), rnd.randint(0, h - 1); v = rnd.randint(225, 245); pd.point((x, y), fill=(v, v, v - 4, 255))
    paper.putalpha(m)
    return paper


def question(q, maxw, maxh):
    """Fit the question onto up to 2 lines; returns (font, rows) with {} kept for colouring."""
    words = q.split(" ")
    best = None
    for split in range(1, len(words)):
        rows = [" ".join(words[:split]), " ".join(words[split:])]
        diff = abs(len(rows[0]) - len(rows[1]))
        if best is None or diff < best[0]: best = (diff, rows)
    rows = best[1] if len(words) > 2 else [q]
    s = 120
    while s > 30:
        f = font(s)
        if max(f.getlength(r.replace("{", "").replace("}", "")) for r in rows) <= maxw and s * 1.08 * len(rows) <= maxh: break
        s -= 2
    return font(s), rows


def cover_to(im, w, h, cx=0.5, cy=0.5, zoom=1.0):
    ar = w / h; iw, ih = im.size
    ch = ih / zoom; cw = ch * ar
    if cw > iw / zoom: cw = iw / zoom; ch = cw / ar
    x = min(max(cx * iw - cw / 2, 0), iw - cw); y = min(max(cy * ih - ch / 2, 0), ih - ch)
    return im.crop((int(x), int(y), int(x + cw), int(y + ch))).resize((w, h), Image.LANCZOS)


def card(spec, hero):
    from PIL import ImageEnhance
    crop = spec.get("crop", [0.5, 0.5, 1.0])
    if spec.get("band", hero.width > hero.height):
        # landscape source: show it big in a band below the headline (more of the frame, train clear of the text),
        # with a blurred copy of the same picture behind the text at the top
        top = int(spec.get("band_top", 0.30) * H)
        bg = cover(hero, crop[0], crop[1], 1.0).filter(ImageFilter.GaussianBlur(28))
        band = cover_to(hero, W, H - top, *crop)
        m = Image.new("L", band.size, 255); md = ImageDraw.Draw(m)
        for y in range(140): md.line([(0, y), (W, y)], fill=int(255 * y / 140))
        bg.paste(band, (0, top), m); im = bg
    else:
        im = cover(hero, *crop)
    im = ImageEnhance.Color(im).enhance(1.4); im = ImageEnhance.Contrast(im).enhance(1.12); im = ImageEnhance.Brightness(im).enhance(1.06)
    im = im.filter(ImageFilter.UnsharpMask(radius=2.4, percent=130, threshold=2)).convert("RGBA")
    # darken the top for the text, a touch at the bottom
    g = Image.new("L", (W, H), 0); gd = ImageDraw.Draw(g)
    for y in range(H):
        k = max(0.0, 1 - y / 900) ** 1.3 * 175 + max(0.0, (y - 1500) / 420) ** 2 * 90
        gd.line([(0, y), (W, y)], fill=int(min(200, k)))
    im = Image.composite(Image.new("RGBA", (W, H), (8, 12, 30, 255)), im, g)

    # title banner with flag
    fl = flag(spec.get("flag", "")) if spec.get("flag") else None
    ban = brush((1050, 170), RED, seed=21); paste_shadowed(im, ban, (15, 52))
    tx0 = 40 + (fl.width + 18 if fl else 20); maxw = 1040 - tx0
    s = 96
    while s > 40 and font(s).getlength(spec["title"]) > maxw: s -= 2
    ft = font(s)
    if fl: paste_shadowed(im, fl, (34, 137 - fl.height // 2), blur=6, off=(4, 6))
    shadowed_text(im, (tx0, 137 - s * 0.62), spec["title"], ft, WHITE, stroke=max(3, s // 16))

    # headline
    s = 260
    while s > 80 and font(s).getlength(spec["headline"]) > 1000: s -= 4
    fh = font(s); hw = fh.getlength(spec["headline"])
    hy = 240
    gradient_text(im, ((W - hw) / 2, hy), spec["headline"], fh, stroke=max(8, s // 14))
    y = hy + s * 1.12

    # claims on brushes
    sizes = []
    for t in spec["claims"]:
        s = 160
        while s > 50 and font(s).getlength(t) > 950: s -= 2
        sizes.append(s)
    sizes = [min(s, int(1.3 * min(sizes))) for s in sizes]   # a short claim may not shout over a long one
    for k, (t, col, tc, s) in enumerate(zip(spec["claims"], [RED, YEL], [WHITE, BLACK], sizes)):
        f = font(s); tw = f.getlength(t)
        bw, bh = int(tw + 150), int(s * 1.25)
        b = brush((bw, bh), col, seed=31 + k)
        tl = Image.new("RGBA", b.size, (0, 0, 0, 0)); td = ImageDraw.Draw(tl)
        if tc == WHITE:
            sh = Image.new("L", b.size, 0); ImageDraw.Draw(sh).text(((bw - tw) / 2 + 4, bh * 0.1 + 6), t, font=f, fill=200, stroke_width=s // 16)
            tl.paste((0, 0, 0, 255), (0, 0), sh.filter(ImageFilter.GaussianBlur(5)))
            td.text(((bw - tw) / 2, bh * 0.1), t, font=f, fill=WHITE, stroke_width=s // 16, stroke_fill=BLACK)
        else:
            td.text(((bw - tw) / 2, bh * 0.1), t, font=f, fill=BLACK)
        b.alpha_composite(tl)
        b = b.rotate(2.5 if k == 0 else -1.5, expand=True, resample=Image.BICUBIC)
        x = int((W - b.width) / 2 + (-20 if k == 0 else 25))
        paste_shadowed(im, b, (x, int(y)))
        y += b.height * 0.86
    claims_bottom = y

    # arrow at the train
    if spec.get("arrow"):
        (x0, y0), (x1, y1) = spec["arrow"]
        arrow(im, (x0 * W, max(y0 * H, claims_bottom - 30)), (x1 * W, y1 * H), spec.get("bend", -0.35))

    # torn paper question box
    bw, bh = 1010, 340
    f, rows = question(spec["question"], bw - 270, bh - 80)
    box = torn_box(bw, bh); bd = ImageDraw.Draw(box)
    lh = f.size * 1.08; yy = (bh - lh * len(rows)) / 2 - f.size * 0.06; red = False
    for r in rows:
        xx = 40
        for part in r.replace("{", "\x00{").replace("}", "}\x00").split("\x00"):
            if not part: continue
            if part.startswith("{"): red = True; part = part[1:]
            end = part.endswith("}"); txt = part[:-1] if end else part
            bd.text((xx, yy), txt, font=f, fill=RED if red else (12, 12, 12)); xx += f.getlength(txt)
            if end: red = False
        yy += lh
    box = box.rotate(3, expand=True, resample=Image.BICUBIC)
    bx, by = 20, int(spec.get("box_y", 0.775) * H)
    paste_shadowed(im, box, (bx, by), blur=12, off=(8, 12), alpha=190)
    fq = font(300)
    qx, qy = W - 205, by - 130
    shadowed_text(im, (qx, qy), "?", fq, RED, stroke=10)
    return im.convert("RGB")


def main():
    ep = sys.argv[1]; spec = json.load(open(os.path.join(ep, "opener.json"), encoding="utf-8"))
    from make_thumb import get_source
    src = spec["source"]
    hero = Image.open(os.path.join(ep, src["local"])).convert("RGB") if "local" in src else get_source(src)
    if "--raw" in sys.argv:   # the whole source frame with a 10% grid, for placing the crop and the arrow
        r = hero.copy(); r.thumbnail((1600, 1600)); d = ImageDraw.Draw(r)
        for k in range(1, 10):
            d.line([(r.width * k / 10, 0), (r.width * k / 10, r.height)], fill=(255, 255, 0), width=1)
            d.line([(0, r.height * k / 10), (r.width, r.height * k / 10)], fill=(255, 255, 0), width=1)
            d.text((r.width * k / 10 + 3, 3), str(k), fill=(255, 255, 0)); d.text((3, r.height * k / 10 + 3), str(k), fill=(255, 255, 0))
        r.save(os.path.join(ep, "opener_raw.jpg"), quality=85)
    im = card(spec, hero)
    im.save(os.path.join(ep, "opener.png"))
    if len(sys.argv) < 3 or sys.argv[2].startswith("--"):
        print("card", os.path.join(ep, "opener.png")); return
    video = sys.argv[2]
    vw, vh, fps = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height,r_frame_rate",
                                  "-of", "csv=p=0", video], capture_output=True, text=True, check=True).stdout.strip().split(",")
    sec = float(spec.get("seconds", 1.0))
    big = os.path.join(ep, "opener_full.png"); im.resize((int(vw), int(vh)), Image.LANCZOS).save(big)
    im.save(os.path.join(ep, "thumbnail.jpg"), quality=90)
    out = video[:-4] + "_open.mp4"
    # card: a gentle push-in; sound: a short soft whoosh, then the Short's own audio pushed back by `sec`
    fc = (f"[0:v]scale={vw}:{vh},setsar=1,fps={fps},"
          f"scale=w='iw*(1+0.035*t/{sec})':h=-2:eval=frame,crop={vw}:{vh},format=yuv420p,trim=duration={sec},setpts=PTS-STARTPTS[o];"
          f"[1:v]setsar=1,fps={fps},format=yuv420p[m];[o][m]concat=n=2:v=1:a=0[v];"
          f"anoisesrc=d={sec}:c=pink:a=0.5,highpass=f=300,lowpass=f=3500,afade=t=in:d={sec * 0.55},afade=t=out:st={sec * 0.55}:d={sec * 0.45},"
          f"volume=0.22,aformat=sample_rates=48000:channel_layouts=stereo[w];"
          f"[1:a]aformat=sample_rates=48000:channel_layouts=stereo[ma];[w][ma]concat=n=2:v=0:a=1[a]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-loop", "1", "-framerate", fps, "-t", str(sec), "-i", big, "-i", video,
                    "-filter_complex", fc, "-map", "[v]", "-map", "[a]", "-c:v", "libx264", "-crf", "16", "-preset", "medium",
                    "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", out], check=True)
    print(out)


if __name__ == "__main__":
    main()
