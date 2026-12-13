#!/usr/bin/env python3
"""
Animated world railways Short: original flat-vector animation (pycairo) mixed with a few
real CC photos. Every frame is a pure function of time.

  python3 render_anim.py EPISODE_DIR [--preview]

Reads episode.json (scenes with "kind": anim scene name or "photo"), reuses the Kokoro
voice, captions and music from render_rail.py.
"""
import json, math, os, subprocess, sys, tempfile, wave
import numpy as np, cairo
from PIL import Image, ImageDraw, ImageFilter, ImageEnhance
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import render_rail as R
import look as L

W, H, FPS, SR = 1080, 1920, 30, 48000
# SCALE=2 renders 4K (2160x3840). Layout stays in 1080x1920 units; cairo and the
# PIL text layer are scaled, and clips and photos are sampled at full resolution.
S = int(os.environ.get("SCALE", "1"))
NAVY = (0.043, 0.071, 0.125); SKY2 = (0.10, 0.17, 0.30); HILL = (0.13, 0.21, 0.30); HILL2 = (0.09, 0.15, 0.23)
WHITE = (0.96, 0.97, 0.98); BLUE = (0.12, 0.31, 0.85); AMBER = (1.0, 0.77, 0.0); RED = (1.0, 0.30, 0.30)
CONC = (0.62, 0.66, 0.72); DARK = (0.06, 0.07, 0.10); YEL = (1.0, 0.86, 0.10)
RAIL_Y = 1240


def ease(x):
    x = min(1.0, max(0.0, x)); return 0.5 - 0.5 * math.cos(math.pi * x)


def spring(t, w=12.0, z=0.72):
    if t <= 0: return 0.0
    wd = w * math.sqrt(1 - z * z)
    return 1 - math.exp(-z * w * t) * (math.cos(wd * t) + (z * w / wd) * math.sin(wd * t))


def rgb(c, a=1.0):
    return (*c, a)


# ------------------------------------------------------------------ drawing helpers
def rrect(c, x, y, w, h, r):
    c.new_sub_path(); c.arc(x + w - r, y + r, r, -math.pi / 2, 0); c.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    c.arc(x + r, y + h - r, r, math.pi / 2, math.pi); c.arc(x + r, y + r, r, math.pi, 1.5 * math.pi); c.close_path()


def sky(c, top=NAVY, bot=SKY2):
    g = cairo.LinearGradient(0, 0, 0, H); g.add_color_stop_rgb(0, *top); g.add_color_stop_rgb(1, *bot)
    c.set_source(g); c.paint()


def ridge(c, off, base, amp, col, seed, period=1400):
    c.move_to(0, H)
    for x in range(0, W + 41, 20):
        u = (x + off) / period * 2 * math.pi
        y = base - amp * (0.55 * math.sin(u + seed) + 0.3 * math.sin(2.3 * u + 2 * seed) + 0.15 * math.sin(5.1 * u + seed))
        c.line_to(x, y)
    c.line_to(W, H); c.close_path(); c.set_source_rgb(*col); c.fill()


def fuji(c, cx, base, s, col=(0.17, 0.25, 0.38), snow=(0.92, 0.94, 0.98)):
    c.move_to(cx - 520 * s, base); c.curve_to(cx - 300 * s, base - 120 * s, cx - 140 * s, base - 380 * s, cx - 70 * s, base - 470 * s)
    c.line_to(cx + 70 * s, base - 470 * s); c.curve_to(cx + 140 * s, base - 380 * s, cx + 300 * s, base - 120 * s, cx + 520 * s, base)
    c.close_path(); c.set_source_rgb(*col); c.fill()
    c.move_to(cx - 70 * s, base - 470 * s); c.line_to(cx + 70 * s, base - 470 * s); c.line_to(cx + 165 * s, base - 330 * s)
    for k in range(6):
        xx = cx + 165 * s - k * 66 * s; c.line_to(xx - 33 * s, base - (300 + 25 * (k % 2)) * s)
    c.line_to(cx - 165 * s, base - 330 * s); c.close_path(); c.set_source_rgb(*snow); c.fill()


def train(c, nose, y, L, h=120, body=WHITE, stripe=BLUE, car=520, lights=True):
    """Side-view high-speed train facing right; nose = x of tip, y = rail top."""
    nl = h * 3.2; x0 = nose - L; top = y - h - 22; bot = y - 22
    c.save()
    c.move_to(x0, bot); c.line_to(x0, top + 18); c.curve_to(x0, top, x0, top, x0 + 18, top)
    c.line_to(nose - nl, top)
    c.curve_to(nose - nl * 0.45, top, nose - nl * 0.05, bot - h * 0.42, nose, bot - h * 0.12)
    c.curve_to(nose + 4, bot - h * 0.02, nose - 10, bot, nose - 40, bot)
    c.close_path(); path = c.copy_path()
    c.set_source_rgb(*body); c.fill_preserve(); c.clip()
    c.set_source_rgb(*stripe); c.rectangle(x0, bot - h * 0.42, L, h * 0.10); c.fill()
    c.rectangle(x0, bot - h * 0.28, L, h * 0.04); c.fill()
    c.set_source_rgba(0, 0, 0, 0.10); c.rectangle(x0, bot - h * 0.18, L, h * 0.18); c.fill()
    # windows
    c.set_source_rgb(0.10, 0.13, 0.20)
    first = x0 + 40
    xx = first
    while xx < nose - nl - 30:
        if ((xx - x0) % car) < car - 60:
            rrect(c, xx, top + h * 0.22, 26, h * 0.20, 6); c.fill()
        xx += 46
    # car joints
    c.set_source_rgba(0, 0, 0, 0.35); c.set_line_width(3)
    jx = nose - nl - 60
    while jx > x0:
        c.move_to(jx, top); c.line_to(jx, bot); c.stroke(); jx -= car
    # cockpit
    c.move_to(nose - nl * 0.62, top + h * 0.10)
    c.curve_to(nose - nl * 0.40, top + h * 0.06, nose - nl * 0.22, top + h * 0.20, nose - nl * 0.16, top + h * 0.34)
    c.line_to(nose - nl * 0.55, top + h * 0.34); c.close_path(); c.set_source_rgb(0.08, 0.11, 0.18); c.fill()
    c.restore()
    if lights:
        c.set_source_rgba(1, 0.95, 0.75, 0.95); c.arc(nose - 26, bot - h * 0.16, 6, 0, 2 * math.pi); c.fill()
    # bogies
    c.set_source_rgb(*DARK)
    bx = nose - nl * 0.75
    while bx > x0 + 40:
        rrect(c, bx - 70, bot - 4, 140, 22, 6); c.fill()
        c.set_source_rgb(0.25, 0.27, 0.31)
        for dx in (-40, 40): c.arc(bx + dx, y - 8, 9, 0, 2 * math.pi); c.fill()
        c.set_source_rgb(*DARK)
        bx -= car / 2


def viaduct(c, off, y=RAIL_Y, ground=1560, pitch=210, rise=1.0):
    top = ground - (ground - y) * rise
    c.set_source_rgb(*CONC); c.rectangle(0, top, W, 34); c.fill()
    c.set_source_rgb(0.45, 0.49, 0.55); c.rectangle(0, top + 34, W, 10); c.fill()
    c.set_source_rgb(0.52, 0.56, 0.62)
    x = -((off) % pitch)
    while x < W + pitch:
        c.rectangle(x, top + 44, 34, max(0, ground - top - 44)); c.fill(); x += pitch
    c.set_source_rgb(0.80, 0.82, 0.86); c.rectangle(0, top - 6, W, 6); c.fill()   # rail


def catenary(c, off, y=RAIL_Y, pitch=520):
    c.set_source_rgb(0.40, 0.44, 0.50); c.set_line_width(7)
    x = -(off % pitch)
    while x < W + pitch:
        c.move_to(x, y + 30); c.line_to(x, y - 230); c.line_to(x + 70, y - 230); c.stroke(); x += pitch
    c.set_line_width(2.5); c.move_to(0, y - 190); c.line_to(W, y - 190); c.stroke()


def speedlines(c, t, n=26, y0=900, y1=1500, speed=2600, seed=3):
    rng = np.random.default_rng(seed)
    ys = rng.uniform(y0, y1, n); ls = rng.uniform(120, 420, n); ph = rng.uniform(0, 3000, n)
    c.set_line_width(3)
    for y, l, p in zip(ys, ls, ph):
        x = W + 400 - ((t * speed + p) % (W + 900))
        c.set_source_rgba(1, 1, 1, 0.22); c.move_to(x, y); c.line_to(x + l, y); c.stroke()


def stars(c, n=60, seed=5):
    rng = np.random.default_rng(seed)
    for x, y, r in zip(rng.uniform(0, W, n), rng.uniform(450, 1000, n), rng.uniform(1.2, 3.0, n)):
        c.set_source_rgba(1, 1, 1, 0.55); c.arc(x, y, r, 0, 2 * math.pi); c.fill()


def ground(c, y=1560, col=(0.07, 0.12, 0.17)):
    c.set_source_rgb(*col); c.rectangle(0, y, W, H - y); c.fill()


def check(c, x, y, s, a):
    c.set_source_rgba(0.24, 0.86, 0.55, a); c.arc(x, y, 30 * s, 0, 2 * math.pi); c.fill()
    c.set_source_rgba(1, 1, 1, a); c.set_line_width(7 * s)
    c.move_to(x - 13 * s, y + 1 * s); c.line_to(x - 3 * s, y + 11 * s); c.line_to(x + 15 * s, y - 11 * s); c.stroke()


# ------------------------------------------------------------------ text (PIL layer)
TEXT = []   # per-frame queue of (kind, args) drawn by PIL after cairo


def big_text(s, x, y, size, col=(255, 196, 0), face="Inter-Black.otf"):
    TEXT.append((s, x, y, size, col, face))


# ------------------------------------------------------------------ scenes
def world(c, t, speed, cam=0.0):
    """Shared moving landscape. speed in px/s for the near layer; returns distance travelled."""
    d = speed if callable(speed) is False else speed
    return d


def sc_hook(c, lt, dur, P):
    sky(c); d = 1500 * lt
    stars(c)
    fuji(c, 760 - d * 0.03, 1180, 1.0, col=(0.20, 0.30, 0.46))
    ridge(c, d * 0.12, 1250, 70, HILL, 1.0)
    ridge(c, d * 0.35, 1380, 60, HILL2, 2.0)
    viaduct(c, d); catenary(c, d)
    ground(c)
    z = 1 + 0.06 * ease(lt / dur)
    c.save(); c.translate(W / 2, RAIL_Y); c.scale(z, z); c.translate(-W / 2, -RAIL_Y)
    nose = 960 + 30 * math.sin(lt * 1.3) - 1400 * (1 - spring(lt, 6, 0.9))
    train(c, nose, RAIL_Y - 6 + 2 * math.sin(lt * 23), 3400, h=160, car=640)
    c.restore()
    speedlines(c, lt)
    yr = int(round(60 * ease((lt - 0.6) / (dur * 0.6))))
    big_text(str(yr), W / 2, 700, 240)
    big_text("YEARS ON THE RAILS" if lt > 0.6 else "", W / 2, 840, 52, (255, 255, 255), "Inter-Bold.otf")


def sc_photo(c, lt, dur, P):
    im = P["surf"]; bg = P["bgsurf"]
    c.set_source_surface(bg, 0, 0); c.paint()
    (x0, y0, z0), (x1, y1, z1) = P["kb"]; u = ease(lt / dur)
    cx, cy, z = x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, z0 + (z1 - z0) * u
    pw, ph = W, 1100; py = 480
    iw, ih = im.get_width(), im.get_height()
    s = max(pw / iw, ph / ih) * z
    ox = min(0, max(pw - iw * s, pw / 2 - cx * iw * s)); oy = min(0, max(ph - ih * s, ph / 2 - cy * ih * s))
    c.save(); c.rectangle(0, py, pw, ph); c.clip(); c.translate(ox, py + oy); c.scale(s, s)
    c.set_source_surface(im, 0, 0); c.get_source().set_filter(cairo.FILTER_GOOD); c.paint(); c.restore()
    c.set_source_rgb(*AMBER); c.rectangle(0, py - 4, W, 4); c.fill(); c.rectangle(0, py + ph, W, 4); c.fill()
    ov = P.get("overlay")
    if ov: OVERLAYS[ov](c, lt, dur)
    TEXT.append(("Photo: " + P["credit"], W - 24, py + ph - 30, 24, (235, 235, 235), "Inter-Medium.otf", "rs"))


def ov_gauge(c, lt, dur):
    cx, cy, r = 830, 1400, 150
    c.set_source_rgba(0.04, 0.06, 0.10, 0.82); c.arc(cx, cy, r + 26, 0, 2 * math.pi); c.fill()
    a0, a1 = math.radians(140), math.radians(400)
    c.set_line_width(16); c.set_source_rgba(1, 1, 1, 0.18); c.arc(cx, cy, r, a0, a1); c.stroke()
    v = 210 * ease((lt - 1.0) / (dur * 0.55))
    c.set_source_rgb(*AMBER); c.arc(cx, cy, r, a0, a0 + (a1 - a0) * v / 300); c.stroke()
    ang = a0 + (a1 - a0) * v / 300
    c.set_line_width(7); c.set_source_rgb(1, 1, 1); c.move_to(cx, cy); c.line_to(cx + (r - 30) * math.cos(ang), cy + (r - 30) * math.sin(ang)); c.stroke()
    big_text(f"{int(v)}", cx, cy + 62, 70, (255, 255, 255))
    big_text("km/h", cx, cy + 112, 30, (255, 196, 0), "Inter-Bold.otf")
    a = ease(lt / 0.5)
    c.set_source_rgba(0.04, 0.06, 0.10, 0.82 * a); rrect(c, 40, 1300, 330, 130, 20); c.fill()
    if a > 0.5:
        big_text("OCT 1, 1964", 205, 1348, 46, (255, 196, 0)); big_text("first bullet train", 205, 1398, 30, (255, 255, 255), "Inter-Bold.otf")


def ov_count(c, lt, dur):
    c.set_source_rgba(0.04, 0.06, 0.10, 0.85); rrect(c, 90, 1290, 900, 240, 30); c.fill()
    n = int(round(154 * ease((lt - 0.3) / (dur * 0.35))))
    big_text(str(n), 290, 1385, 120); big_text("on board", 290, 1470, 40, (255, 255, 255), "Inter-Bold.otf")
    a = ease((lt - dur * 0.55) / 0.5)
    if a > 0:
        big_text("0", 790, 1385, int(120 * (0.6 + 0.4 * spring(lt - dur * 0.55))), (61, 220, 151))
        big_text("injured", 790, 1470, 40, (255, 255, 255), "Inter-Bold.otf")
    c.set_source_rgba(1, 1, 1, 0.25); c.rectangle(538, 1320, 4, 180); c.fill()


def ov_quake(c, lt, dur):
    """Speed box falling to zero once the sensor fires, over real footage."""
    fire = dur * 0.25
    a = ease(lt / 0.4)
    c.set_source_rgba(0.04, 0.06, 0.10, 0.82 * a); rrect(c, 300, 1280, 480, 220, 28); c.fill()
    v = 285 if lt < fire else int(round(285 * (1 - ease((lt - fire) / (dur * 0.6)))))
    col = (255, 255, 255) if lt < fire else (61, 220, 151) if v == 0 else (255, 120, 90)
    big_text(f"{v} km/h", W / 2, 1360, 84, col)
    big_text("SENSOR: QUAKE DETECTED" if lt >= fire else "SENSOR: QUIET", W / 2, 1450, 34,
             (255, 90, 90) if lt >= fire else (200, 210, 220), "Inter-Bold.otf")
    if fire <= lt < fire + 1.6 and int(lt * 6) % 2 == 0:
        big_text("POWER CUT", W / 2, 1210, 64, (255, 90, 90))


OVERLAYS = {"gauge": ov_gauge, "count": ov_count, "quake": ov_quake}

CLIPCACHE = {}


def clip_frame(P, t):
    """Frame of a real clip, pre-cut to 1080x1920 JPEGs at FPS in P['frames']."""
    d = P["frames"]; n = P["nframes"]
    k = min(max(int(t * FPS), 0), n - 1)
    key = (d, k)
    if key not in CLIPCACHE:
        if len(CLIPCACHE) > 90: CLIPCACHE.clear()
        im = Image.open(os.path.join(d, f"{k + 1:05d}.jpg")).convert("RGB")
        CLIPCACHE[key] = pil_to_surface(im)
    return CLIPCACHE[key][0]


def sc_clip(c, lt, dur, P):
    surf = clip_frame(P, lt + 0.35)
    c.save(); c.scale(1 / S, 1 / S); c.set_source_surface(surf, 0, 0); c.paint(); c.restore()
    for y0, y1, a0, a1 in ((0, 360, 0.55, 0.0), (1460, H, 0.0, 0.72)):   # light shade only behind the text
        g = cairo.LinearGradient(0, y0, 0, y1); g.add_color_stop_rgba(0, 0.03, 0.05, 0.09, a0); g.add_color_stop_rgba(1, 0.03, 0.05, 0.09, a1)
        c.set_source(g); c.rectangle(0, y0, W, y1 - y0); c.fill()
    ov = P.get("overlay")
    if ov: OVERLAYS[ov](c, lt, dur)
    TEXT.append(("Video: " + P["credit"], W - 24, 1590, 24, (235, 235, 235), "Inter-Medium.otf", "rs"))


def sc_tracks(c, lt, dur, P):
    sky(c); d = 300 * lt
    ridge(c, d * 0.2, 1250, 60, HILL, 0.4)
    ground(c, 1430, (0.09, 0.14, 0.19))
    # road with cars
    c.set_source_rgb(0.16, 0.18, 0.22); c.rectangle(0, 1500, W, 120); c.fill()
    c.set_source_rgba(1, 1, 1, 0.5); c.set_line_width(5); c.set_dash([40, 40], -(lt * 300) % 80)
    c.move_to(0, 1560); c.line_to(W, 1560); c.stroke(); c.set_dash([])
    for k, (lane, sp, col) in enumerate([(1530, 260, (0.95, 0.35, 0.30)), (1590, -320, (0.30, 0.65, 0.95)), (1530, 260, (0.95, 0.80, 0.30))]):
        x = (k * 520 + lt * sp) % (W + 400) - 200
        c.set_source_rgb(*col); rrect(c, x, lane - 34, 150, 44, 12); c.fill()
        c.set_source_rgb(0.1, 0.12, 0.16)
        for dx in (32, 118): c.arc(x + dx, lane + 10, 13, 0, 2 * math.pi); c.fill()
    # level crossing sign crossed out, then viaduct rises
    a = 1 - ease((lt - dur * 0.32) / 0.4)
    if a > 0:
        cx, cy = W / 2, 820
        c.set_source_rgba(1, 1, 1, a); c.set_line_width(26)
        for s in (1, -1): c.move_to(cx - 150, cy - 150 * s); c.line_to(cx + 150, cy + 150 * s); c.stroke()
        c.set_source_rgba(*RED, a); c.arc(cx, cy, 240, 0, 2 * math.pi); c.set_line_width(30); c.stroke()
        c.move_to(cx - 170, cy + 170); c.line_to(cx + 170, cy - 170); c.stroke()
        big_text("0 LEVEL CROSSINGS" if lt > 0.4 else "", W / 2, 1140, 64, (255, 255, 255))
    rise = spring(lt - dur * 0.35, 7, 0.85)
    if rise > 0:
        top = 1500 - (1500 - 1080) * rise
        c.set_source_rgb(*CONC); c.rectangle(0, top, W, 34); c.fill()
        c.set_source_rgb(0.52, 0.56, 0.62)
        for x in range(60, W, 300): c.rectangle(x, top + 34, 40, 1500 - top - 34); c.fill()
        c.set_source_rgb(0.80, 0.82, 0.86); c.rectangle(0, top - 6, W, 6); c.fill()
        tt = lt - dur * 0.55
        if tt > 0:
            nose = -200 + 2600 * tt
            train(c, nose, top - 6, 2600, h=100)
            speedlines(c, lt, 14, top - 160, top + 10, 2000)


def sc_doctor(c, lt, dur, P):
    cut = dur * 0.30
    if lt < cut + 0.4:
        sc_photo(c, lt, cut + 0.4, P)
    if lt > cut:
        m = ease((lt - cut) / 0.4)
        c.save(); c.rectangle(0, H * (1 - m), W, H * m); c.clip()
        TEXT[:] = [x for x in TEXT if not str(x[0]).startswith("Photo:")] if m > 0.5 else TEXT
        sky(c, (0.05, 0.08, 0.14), (0.12, 0.18, 0.28)); d = 1300 * lt
        ridge(c, d * 0.15, 1230, 60, HILL, 3.0); ridge(c, d * 0.4, 1370, 50, HILL2, 1.5)
        viaduct(c, d); catenary(c, d); ground(c)
        nose = 820
        # scanning beams
        ph = (lt * 3) % 1
        c.set_source_rgba(1.0, 0.9, 0.2, 0.35 + 0.25 * math.sin(lt * 20))
        c.move_to(nose - 330, RAIL_Y - 40); c.line_to(nose - 400, RAIL_Y - 2); c.line_to(nose - 260, RAIL_Y - 2); c.close_path(); c.fill()
        c.move_to(nose - 700, RAIL_Y - 150); c.line_to(nose - 760, RAIL_Y - 190); c.line_to(nose - 640, RAIL_Y - 190); c.close_path(); c.fill()
        train(c, nose, RAIL_Y - 6, 2400, body=YEL, stripe=BLUE)
        # checkmarks dropped behind the train, drifting left with the world
        for k in range(6):
            born = cut + 0.5 + k * 0.35
            if lt > born:
                x = nose - 380 - 700 * (lt - born)
                if x > -60:
                    check(c, x, RAIL_Y + 80, 0.9, min(1, (lt - born) * 4))
        big_text("RAILS ✓   WIRES ✓" if lt > cut + 0.8 else "", W / 2, 900, 58, (255, 255, 255))
        c.restore()


def sc_quake(c, lt, dur, P):
    sky(c, (0.05, 0.07, 0.12), (0.10, 0.14, 0.22))
    surf = 1080
    # train speed: full until power cut, then decelerates to 0
    tcut = dur * 0.38; full = 1300.0
    def dist(t):
        if t < tcut: return full * t
        T = 2.6; u = min(t - tcut, T)
        return full * tcut + full * (u - u * u / (2 * T))
    def speed(t):
        return full if t < tcut else max(0.0, full * (1 - (t - tcut) / 2.6))
    d = dist(lt)
    stars(c, 40, 8)
    ridge(c, d * 0.15, 950, 50, HILL, 2.2)
    viaduct(c, d, y=surf - 60, ground=surf); catenary(c, d, y=surf - 60)
    powered = lt < tcut
    if not powered:   # wire dead: dim it
        c.set_source_rgba(0.05, 0.07, 0.12, 0.6); c.rectangle(0, surf - 260, W, 80); c.fill()
    train(c, 900, surf - 66, 2600, h=100, lights=powered)
    # earth cross-section
    c.set_source_rgb(0.20, 0.15, 0.12); c.rectangle(0, surf, W, H - surf); c.fill()
    c.set_source_rgb(0.15, 0.11, 0.09); c.rectangle(0, surf + 220, W, H - surf - 220); c.fill()
    ex, ey = 150, 1560
    c.set_source_rgb(*RED); c.arc(ex, ey, 14, 0, 2 * math.pi); c.fill()
    sx = 330  # sensor just below the surface
    tp = 0.4; vp = 420; ts = tcut + 0.5; vs = 300
    rp = (lt - tp) * vp
    c.save(); c.rectangle(0, surf, W, H - surf); c.clip()
    if rp > 0:
        c.save()
        for k in range(3):
            rr = rp - k * 70
            if rr > 0:
                c.set_source_rgba(*AMBER, max(0, 0.9 - k * 0.3)); c.set_line_width(6); c.arc(ex, ey, rr, math.pi, 2 * math.pi); c.stroke()
        c.restore()
    rs = (lt - ts) * vs
    if rs > 0:
        for k in range(3):
            rr = rs - k * 60
            if rr > 0:
                c.set_source_rgba(*RED, max(0, 0.9 - k * 0.3)); c.set_line_width(12); c.arc(ex, ey, rr, math.pi, 2 * math.pi); c.stroke()
    c.restore()
    hit = math.hypot(sx - ex, surf + 40 - ey) / vp + tp
    on = lt > hit
    c.set_source_rgb(0.25, 0.27, 0.32); rrect(c, sx - 40, surf + 18, 80, 50, 10); c.fill()
    c.set_source_rgb(*(AMBER if on and int(lt * 6) % 2 == 0 else (0.45, 0.48, 0.54))); c.arc(sx, surf + 43, 14, 0, 2 * math.pi); c.fill()
    big_text("SENSOR", sx, surf + 105, 32, (255, 255, 255), "Inter-Bold.otf")
    if lt > tp + 0.3: big_text("first tremor", 700, 1300, 40, (255, 196, 0), "Inter-Bold.otf")
    if rs > 120: big_text("strong shaking", 700, 1460, 40, (255, 110, 110), "Inter-Bold.otf")
    if lt > tcut: big_text("POWER CUT", W / 2, 790, 76, (255, 110, 110))
    v = int(round(285 * speed(lt) / full))
    c.set_source_rgba(0.04, 0.06, 0.10, 0.85); rrect(c, W / 2 - 190, 540, 380, 140, 24); c.fill()
    big_text(f"{v} km/h", W / 2, 610, 66, (255, 255, 255) if v > 0 else (61, 220, 151))
    if powered: speedlines(c, lt, 12, surf - 250, surf - 60, 2000)


def sc_close(c, lt, dur, P):
    u = ease(lt / dur)
    top = (0.05 + 0.25 * u, 0.08 + 0.15 * u, 0.16 + 0.05 * u); bot = (0.25 + 0.6 * u, 0.20 + 0.35 * u, 0.30 + 0.05 * u)
    sky(c, top, bot)
    c.set_source_rgba(1.0, 0.75, 0.35, 0.9); c.arc(W / 2 + 120, 1100 - 260 * u, 90, 0, 2 * math.pi); c.fill()
    d = 900 * lt
    fuji(c, W / 2, 1180, 1.25)
    ridge(c, d * 0.3, 1330, 50, HILL2, 4.0)
    viaduct(c, d, y=1300, ground=1600); catenary(c, d, y=1300)
    ground(c, 1600)
    nose = -400 + 1700 * ease(lt / (dur * 0.7)) + 220
    train(c, nose + 600, 1294, 2800)
    speedlines(c, lt, 14, 1150, 1290, 2200)


SCENES = {"clip": sc_clip, "hook": sc_hook, "photo": sc_photo, "tracks": sc_tracks, "doctor": sc_doctor, "quake": sc_quake, "close": sc_close}


# ------------------------------------------------------------------ assembly
class SD:
    """ImageDraw that takes 1080x1920 layout units and draws at S times the size."""
    def __init__(self, d): self.d = d
    def _b(self, box): return [v * S for v in box]
    def text(self, xy, s, **k):
        if "stroke_width" in k: k["stroke_width"] = k["stroke_width"] * S
        return self.d.text((xy[0] * S, xy[1] * S), s, **k)
    def textlength(self, s, **k): return self.d.textlength(s, **k) / S
    def rectangle(self, box, *a, **k): return self.d.rectangle(self._b(box), *a, **k)
    def ellipse(self, box, *a, **k): return self.d.ellipse(self._b(box), *a, **k)
    def rounded_rectangle(self, box, radius=0, *a, **k): return self.d.rounded_rectangle(self._b(box), radius * S, *a, **k)


if S > 1:
    _font1 = R.font
    R.font = lambda name, size: _font1(name, size * S)


def pil_to_surface(img):
    img = img.convert("RGBA"); b = bytearray(img.tobytes("raw", "BGRA"))
    return cairo.ImageSurface.create_for_data(b, cairo.FORMAT_ARGB32, img.width, img.height), b


def load_avatar(ep_dir, n_scenes):
    """Talking-head clips made by SadTalker from audio/seg{i}.wav, decoded to frames per scene."""
    av = {}
    d = os.path.join(ep_dir, "avatar")
    for i in range(n_scenes):
        f = os.path.join(d, f"seg{i}.mp4")
        if not os.path.exists(f): continue
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-vf", f"fps={FPS},scale={AV * S}:{AV * S}:flags=lanczos", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                             capture_output=True, check=True).stdout
        P = AV * S; n = len(raw) // (P * P * 3)
        av[i] = np.frombuffer(raw[:n * P * P * 3], np.uint8).reshape(n, P, P, 3)
    return av


AV = 300


def render(ep_dir, preview=False, audio_only=False):
    fn = os.environ.get("EPISODE") or ("episode_anim.json" if os.path.exists(os.path.join(ep_dir, "episode_anim.json")) else "episode.json")
    E = json.load(open(os.path.join(ep_dir, fn)))
    tmp = tempfile.mkdtemp()
    R.prepare_lexicon([R.spoken(s["say"], E.get("spell")) for s in E["scenes"]], tmp, E.get("lexicon"))
    segs, voice, t = [], [], 0.35
    os.makedirs(os.path.join(ep_dir, "audio"), exist_ok=True)
    for k, sc in enumerate(E["scenes"]):
        a = R.tts(R.spoken(sc["say"], E.get("spell")), tmp, E.get("speed", 1.0)); d = len(a) / SR
        with wave.open(os.path.join(ep_dir, "audio", f"seg{k}.wav"), "w") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((np.clip(a, -1, 1) * 32767).astype(np.int16).tobytes())
        segs.append((t, d)); voice.append(a); t += d + 0.28
    if audio_only:
        print("segments", [round(d, 2) for _, d in segs]); return
    AVF = load_avatar(ep_dir, len(E["scenes"]))
    AP = AV * S; yy, xx = np.mgrid[0:AP, 0:AP]; rr = np.hypot(xx - AP / 2 + 0.5, yy - AP / 2 + 0.5)
    MASK = Image.fromarray((np.clip(AP / 2 - 4 * S - rr, 0, 1) * 255).astype(np.uint8))
    total = t + 0.6; print(f"duration {total:.1f}s")
    vtr = np.zeros(int(total * SR) + SR, np.float32)
    for (s, d), a in zip(segs, voice): vtr[int(s * SR):int(s * SR) + len(a)] += a
    mix = vtr + music_bed(ep_dir, vtr); mix /= max(1e-6, np.abs(mix).max()) / 0.9
    wav = os.path.join(tmp, "mix.wav")
    with wave.open(wav, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    keep = []
    for sc in E["scenes"]:
        if sc.get("img"):
            im = L.photo(Image.open(os.path.join(ep_dir, "img", sc["img"])))
            s1, b1 = pil_to_surface(im); s2, b2 = pil_to_surface(R.make_bg(im)); keep += [b1, b2]
            sc["surf"], sc["bgsurf"] = s1, s2
    starts = [s - (0.35 if i == 0 else 0.14) for i, (s, _) in enumerate(segs)]
    ends0 = starts[1:] + [total]
    for k, sc in enumerate(E["scenes"]):
        if sc.get("clip"):
            fd = os.path.join(tmp, f"clip{k}"); os.makedirs(fd, exist_ok=True)
            need = ends0[k] - starts[k] + 1.2
            cx = sc.get("cx", 0.5)
            src = os.path.join(ep_dir, "clips", sc["clip"])
            norm = L.clip_filter(src, float(sc.get("start", 0)), need)      # lift hazy or dark footage
            vf = (f"fps={FPS},scale=-2:{H * S}:flags=lanczos,crop={W * S}:{H * S}:(iw-{W * S})*{cx}:0,"
                  + sc.get("vf", norm + L.GRADE + ",unsharp=13:11:0.4:3:3:0,unsharp=5:5:0.6:5:5:0"))
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", str(sc.get("start", 0)), "-t", f"{need:.2f}",
                            "-i", os.path.join(ep_dir, "clips", sc["clip"]), "-vf", vf, "-q:v", "3", os.path.join(fd, "%05d.jpg")], check=True)
            sc["frames"] = fd; sc["nframes"] = len(os.listdir(fd))
            print("clip", k, sc["clip"], sc["nframes"], "frames")
    ends = starts[1:] + [total]
    chunks = [R.caption_words(sc.get("cap", sc["say"]), d) for sc, (s, d) in zip(E["scenes"], segs)]
    surf = cairo.ImageSurface(cairo.FORMAT_RGB24, W * S, H * S); WIPE = 0.32

    def draw_scene(c, i, tt):
        sc = E["scenes"][i]; SCENES[sc["kind"]](c, tt - starts[i], ends[i] - starts[i], sc)

    def frame(n):
        tt = n / FPS; TEXT.clear()
        i = max([k for k in range(len(starts)) if starts[k] <= tt] or [0])
        c = cairo.Context(surf); c.set_antialias(cairo.ANTIALIAS_BEST); c.scale(S, S)
        draw_scene(c, i, tt)
        # transition: a train sweeps across and the next scene appears behind it
        if E.get("style") == "real":
            if i + 1 < len(starts) and tt > ends[i] - 0.18:
                u = ease((tt - (ends[i] - 0.18)) / 0.18)
                keep_text = list(TEXT)
                c.push_group(); draw_scene(c, i + 1, tt); c.pop_group_to_source(); c.paint_with_alpha(u)
                TEXT[:] = keep_text if u < 0.5 else TEXT[len(keep_text):]
        elif i + 1 < len(starts) and tt > ends[i] - WIPE / 2:
            u = ease((tt - (ends[i] - WIPE / 2)) / WIPE); x = -300 + (W + 900) * u
            keep_text = list(TEXT); TEXT.clear()
            c.save(); c.rectangle(0, 0, max(0, x - 600), H); c.clip(); draw_scene(c, i + 1, tt); c.restore()
            TEXT[:] = keep_text if x < W / 2 else TEXT
            c.set_source_rgba(1, 1, 1, 0.9); c.rectangle(0, 0, 0, 0)
            train(c, x, 1010, 2400, h=180)
            speedlines(c, tt, 30, 600, 1200, 3200, seed=9)
        elif i > 0 and tt < starts[i] + WIPE / 2:
            u = ease((tt - (starts[i] - WIPE / 2)) / WIPE); x = -300 + (W + 900) * u
            c.save(); c.rectangle(max(0, x - 600), 0, W, H); c.clip(); TEXT_backup = list(TEXT); TEXT.clear()
            draw_scene(c, i - 1, tt); c.restore(); TEXT[:] = TEXT_backup
            train(c, x, 1010, 2400, h=180)
        surf.flush()
        img = Image.frombuffer("RGB", (W * S, H * S), bytes(surf.get_data()), "raw", "BGRX", 0, 1).copy()
        d = SD(ImageDraw.Draw(img))
        for item in TEXT:
            s, x, y, size, col, face = item[:6]; anchor = item[6] if len(item) > 6 else "mm"
            if s: d.text((x, y), s, font=R.font(face, size), fill=col, anchor=anchor, stroke_width=max(2, size // 14), stroke_fill=(8, 10, 16))
        d.rectangle((0, 0, int(W * tt / total), 10), fill=(255, 196, 0))
        tag = E.get("tag", "")
        f = R.font("Inter-Bold.otf", 40); tw = d.textlength(tag, font=f)
        d.rounded_rectangle((W / 2 - tw / 2 - 26, 92, W / 2 + tw / 2 + 26, 156), 32, fill=(255, 196, 0))
        d.text((W / 2, 124), tag, font=f, fill=(8, 10, 16), anchor="mm")
        R.draw_headline(d, E["scenes"][i]["head"], tt - starts[i])
        s0, du = segs[i]
        if tt >= s0 - 0.05: R.draw_caption(d, chunks[i], tt - s0)
        if i in AVF:
            fr = AVF[i]; k = int((tt - s0) * FPS)
            pop = min(1.0, max(0.0, (tt - starts[i]) / 0.25))
            if 0 <= k < len(fr) or k < 0:
                face = Image.fromarray(fr[min(max(k, 0), len(fr) - 1)])
                cx, cy = W - AV / 2 - 40, 1130
                r = AV / 2 * (0.6 + 0.4 * pop)
                d.ellipse((cx - r - 8, cy - r - 8, cx + r + 8, cy + r + 8), fill=(255, 196, 0))
                sz = int(2 * r)
                if sz > 10:
                    sp = sz * S; img.paste(face.resize((sp, sp), Image.LANCZOS), (int((cx - r) * S), int((cy - r) * S)), MASK.resize((sp, sp), Image.LANCZOS))
                f2 = R.font("Inter-Bold.otf", 30); lab = E.get("presenter", "MIRA")
                lw = d.textlength(lab, font=f2)
                d.rounded_rectangle((cx - lw / 2 - 18, cy + r - 6, cx + lw / 2 + 18, cy + r + 40), 22, fill=(8, 10, 16))
                d.text((cx, cy + r + 17), lab, font=f2, fill=(255, 196, 0), anchor="mm")
        return img

    if preview:
        for k, (s, d) in enumerate(segs):
            for j, f in enumerate((0.25, 0.75)):
                frame(int((s + d * f) * FPS)).resize((360, 640)).save(os.path.join(tmp, f"p{k}{j}.png"))
        ims = [Image.open(os.path.join(tmp, f"p{k}{j}.png")) for k in range(len(segs)) for j in range(2)]
        sheet = Image.new("RGB", (360 * 7, 640 * 2))
        for k in range(len(segs)):
            for j in range(2): sheet.paste(ims[k * 2 + j], (k * 360, j * 640))
        sheet.save("/tmp/anim_sheet.jpg", quality=85)
        tr = int(ends[0] * FPS); frame(tr).resize((540, 960)).save("/tmp/anim_wipe.jpg")
        print("preview ok"); return
    out = os.path.join(ep_dir, E.get("out") or ("video_presenter.mp4" if AVF else "video_animated.mp4"))
    if S > 1: out = out[:-4] + "_4k.mp4"
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * S}x{H * S}", "-r", str(FPS),
                           "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p",
                           "-c:a", "aac", "-b:a", "192k", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-shortest",
                           "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for n in range(int(total * FPS)):
        ff.stdin.write(frame(n).tobytes())
    ff.stdin.close(); ff.wait(); print("wrote", out)


def music_bed(ep_dir, vtr):
    """Soothing background music from the episode's music.* file (fetched from Commons by media.txt and credited
    in description.txt), kept well under the narration. No file, or any problem with it: narration only.
    The old synthesised chords-and-clacks track is not used any more (13 Dec 2026)."""
    import glob
    n = len(vtr); files = sorted(glob.glob(os.path.join(ep_dir, "music.*")))
    if not files:
        print("no music file: narration only", flush=True); return np.zeros(n, np.float32)
    try:
        st = os.path.join(ep_dir, "music_start.txt")
        start = float(open(st).read().strip()) if os.path.exists(st) else 0.0
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{start:.2f}", "-i", files[0], "-t", f"{n / SR + 1:.2f}",
                              "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], check=True, capture_output=True).stdout
        a = np.frombuffer(raw, np.float32).copy()
        if len(a) < SR: raise ValueError("music file too short")
        while len(a) < n: a = np.concatenate([a, a])
        a = a[:n]; a /= max(1e-6, np.sqrt(np.mean(a ** 2)))
        fi, fo = min(n, SR), min(n, int(1.5 * SR))
        a[:fi] *= np.linspace(0, 1, fi, dtype=np.float32); a[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
        voiced = np.abs(vtr) > 0.01
        vrms = np.sqrt(np.mean(vtr[voiced] ** 2)) if voiced.any() else 0.1
        talk = np.clip(np.convolve(voiced.astype(np.float32), np.ones(SR // 2) / (SR // 2), "same") * 4, 0, 1)
        print(f"music {os.path.basename(files[0])} from {start:.0f}s", flush=True)
        return (a * vrms * (0.30 - 0.18 * talk)).astype(np.float32)      # ~18 dB under the voice while it speaks
    except Exception as e:
        print("::warning::music skipped, narration only:", e, flush=True); return np.zeros(n, np.float32)


if __name__ == "__main__":
    render(sys.argv[1], "--preview" in sys.argv, "--audio-only" in sys.argv)
