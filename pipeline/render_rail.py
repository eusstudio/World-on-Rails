#!/usr/bin/env python3
"""
World railways Shorts renderer (free, offline).

  python3 render_rail.py EPISODE_DIR [--preview]

EPISODE_DIR holds episode.json and img/. Writes video.mp4 (1080x1920, 30fps),
thumbnail.png (1280x720), cover.png and metadata.txt.
Visuals: real CC-licensed photos (Wikimedia Commons) with Ken Burns motion.
Voice: Kokoro-82M af_heart via sherpa-onnx (same model as the Money Math pipeline).
Music: an original pad plus a soft rail rhythm, synthesised with numpy.
"""
import json, math, os, re, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageEnhance

W, H, FPS, SR = 1080, 1920, 30, 48000
INK = (255, 255, 255); ACC = (255, 196, 0); DARK = (8, 10, 16)
FD = "/usr/share/fonts/opentype/inter/"
KOKORO_DIR = os.environ.get("KOKORO_DIR", "/mnt/project-files/youtube-channel/models/kokoro-multi-lang-v1_0")
VOICE_SID = 3            # af_heart
PANEL = (0, 480, W, 1580)  # sharp photo band
_fc = {}


def font(name, size):
    k = (name, int(size))
    if k not in _fc:
        _fc[k] = ImageFont.truetype(FD + name, int(size))
    return _fc[k]


def ease(x):
    x = min(1.0, max(0.0, x)); return 0.5 - 0.5 * math.cos(math.pi * x)


# ------------------------------------------------------------------ voice
_tts = None; _lex = None


EXTRA_LEX = None   # path of a small lexicon with inflected words the base lexicon lacks


def lexicon():
    global _lex
    if _lex is None:
        _lex = {}
        with open(f"{KOKORO_DIR}/lexicon-us-en.txt", encoding="utf-8") as f:
            for ln in f:
                k, _, v = ln.rstrip("\n").partition(" ")
                _lex.setdefault(k, v)
    return _lex


VOICELESS = set("ptkfθsʃʧ")
SIBILANT = set("szʃʒʧʤ")


def guess_phones(word):
    """Phonemes for an inflected word from its base form (passengers, derailed, Japan's)."""
    L = lexicon(); w = word.lower().replace("\u2019", "'")
    rules = [("'s", "", "S"), ("ies", "y", "S"), ("es", "", "S"), ("s", "", "S"), ("ied", "y", "D"),
             ("ed", "", "D"), ("ed", "e", "D"), ("d", "", "D"), ("ing", "", "G"), ("ing", "e", "G")]
    for suf, add, kind in rules:
        if w.endswith(suf) and w[: -len(suf)] + add in L:
            base = L[w[: -len(suf)] + add]; last = base.replace(" ", "")[-1:]
            if kind == "S": tail = "ɪ z" if last in SIBILANT else ("s" if last in VOICELESS else "z")
            elif kind == "D": tail = "ɪ d" if last in "td" else ("t" if last in VOICELESS else "d")
            else: tail = "ɪ ŋ"
            return base + " " + tail
    return None


def _speech():
    """longform/speech.py: shared place-name spellings (SPELL) and pronunciations (LEX)."""
    sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "longform"))
    try:
        import speech; return speech
    except ImportError:
        return None


def spoken(text, spell=None):
    """The narration as the voice should read it: shared spellings (Bergün -> Berguen) plus the episode's own.
    Captions keep the original text."""
    sp = _speech()
    for a, b in {**(sp.SPELL if sp else {}), **(spell or {})}.items(): text = text.replace(a, b)
    return text


def prepare_lexicon(texts, tmp, manual=None):
    """Words the voice can't say are skipped silently, so give every word a pronunciation: base lexicon,
    then the shared list in longform/speech.py and the episode's own "lexicon", then guessed inflections."""
    global EXTRA_LEX
    sp = _speech()
    man = {k.lower(): v for k, v in {**(sp.LEX if sp else {}), **(manual or {})}.items()}
    extra, missing = {}, []
    for t in texts:
        for w in oov_words(t):
            if w.lower() in man: continue
            ph = guess_phones(w)
            if ph: extra[w.lower().replace("\u2019", "'")] = ph
            else: missing.append(w)
    if missing: print("WARNING no pronunciation for:", sorted(set(missing)))
    print("added to lexicon:", extra)
    EXTRA_LEX = os.path.join(tmp, "extra-lex.txt")
    with open(EXTRA_LEX, "w", encoding="utf-8") as f:
        for k, v in {**extra, **man}.items(): f.write(f"{k} {v}\n")
    return sorted(set(missing))


def kokoro():
    global _tts
    if _tts is None:
        import sherpa_onnx
        d = KOKORO_DIR
        cfg = sherpa_onnx.OfflineTtsConfig(model=sherpa_onnx.OfflineTtsModelConfig(
            kokoro=sherpa_onnx.OfflineTtsKokoroModelConfig(
                model=f"{d}/model.onnx", voices=f"{d}/voices.bin", tokens=f"{d}/tokens.txt",
                data_dir=f"{d}/espeak-ng-data", dict_dir=f"{d}/dict",
                lexicon=(EXTRA_LEX + "," if EXTRA_LEX else "") + f"{d}/lexicon-us-en.txt,{d}/lexicon-zh.txt"),
            num_threads=4),
            max_num_sentences=1)
        _tts = sherpa_onnx.OfflineTts(cfg)
    return _tts


def oov_words(text):
    L = lexicon()
    return [w for w in re.findall(r"[A-Za-z']+", text.replace("\u2019", "'")) if w.lower() not in L]


def tts(text, tmp, speed=1.0):
    import soundfile as sf
    a = kokoro().generate(text, sid=VOICE_SID, speed=speed)
    raw = os.path.join(tmp, "raw.wav"); out = os.path.join(tmp, "v.wav")
    sf.write(raw, np.asarray(a.samples, np.float32), a.sample_rate)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", raw, "-af",
                    "highpass=f=70,acompressor=threshold=-20dB:ratio=2:attack=8:release=120",
                    "-ar", str(SR), "-ac", "1", out], check=True)
    with wave.open(out) as w:
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float32) / 32768


# ------------------------------------------------------------------ music
def music(dur, seed=7):
    n = int(round(dur * SR)); t = np.arange(n) / SR; out = np.zeros(n, np.float32)
    chords = [[220.0, 261.63, 329.63], [174.61, 220.0, 261.63], [196.0, 246.94, 293.66], [164.81, 207.65, 246.94]]
    bar = 4.0
    for i in range(int(dur / bar) + 1):
        s = int(i * bar * SR); e = min(n, int((i + 1) * bar * SR + 0.6 * SR))
        if s >= n: break
        tt = np.arange(e - s) / SR
        env = np.minimum(1, tt / 1.2) * np.exp(-np.maximum(0, tt - bar) * 4)
        for f in chords[i % 4]:
            out[s:e] += (0.05 * np.sin(2 * np.pi * f * tt) + 0.02 * np.sin(2 * np.pi * f * 2.001 * tt)) * env
        sub = 0.06 * np.sin(2 * np.pi * chords[i % 4][0] / 2 * tt) * env
        out[s:e] += sub
    rng = np.random.default_rng(seed)
    clack = rng.normal(0, 1, int(0.03 * SR)).astype(np.float32)
    clack *= np.exp(-np.arange(clack.size) / (0.006 * SR))
    clack = np.convolve(clack, np.ones(8) / 8, "same")
    for beat in np.arange(0, dur, 1.0):          # da-dum ... da-dum, like rail joints
        for off, g in ((0.0, 0.10), (0.18, 0.07)):
            s = int((beat + off) * SR)
            if s + clack.size < n: out[s:s + clack.size] += g * clack
    fade = np.minimum(1, np.minimum(t / 1.0, (dur - t) / 1.5))
    return out * fade


# ------------------------------------------------------------------ visuals
def cover_crop(img, aspect, cx, cy, zoom):
    iw, ih = img.size
    ch = ih / zoom; cw = ch * aspect
    if cw > iw: cw = iw / zoom; ch = cw / aspect
    x0 = min(max(0, cx * iw - cw / 2), iw - cw); y0 = min(max(0, cy * ih - ch / 2), ih - ch)
    return (x0, y0, x0 + cw, y0 + ch)


def make_bg(img):
    b = img.copy()
    box = cover_crop(b, W / H, 0.5, 0.5, 1.0)
    b = b.resize((W, H), Image.BILINEAR, box=box).filter(ImageFilter.GaussianBlur(40))
    return ImageEnhance.Brightness(b).enhance(0.62)


def wrap(d, text, f, maxw):
    lines, cur = [], ""
    for w in text.split():
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= maxw: cur = t
        else: lines.append(cur); cur = w
    lines.append(cur); return lines


def draw_headline(d, text, lt):
    a = ease(lt / 0.35)
    f = font("Inter-Black.otf", 92)
    lines = wrap(d, text.upper(), f, W - 120)
    y = 300 - (len(lines) - 1) * 52 + (1 - a) * 40
    for ln in lines:
        parts = ln.split("#")
        d.text((W / 2, y), ln, font=f, fill=ACC if any(c.isdigit() for c in ln) else INK, anchor="mm",
               stroke_width=6, stroke_fill=DARK)
        y += 104


def caption_words(text, dur):
    ws = text.split(); L = [len(w) + 2 for w in ws]; tot = sum(L); t = 0; out = []
    for w, l in zip(ws, L):
        out.append((w, t, t + dur * l / tot)); t += dur * l / tot
    chunks, cur = [], []
    for item in out:
        cur.append(item)
        if len(cur) == 3 or item[0][-1] in ".,?!": chunks.append(cur); cur = []
    if cur: chunks.append(cur)
    return chunks


def draw_caption(d, chunks, lt):
    for ch in chunks:
        if ch[0][1] <= lt < ch[-1][2] + 0.05 or (ch is chunks[-1] and lt >= ch[0][1]):
            f = font("Inter-ExtraBold.otf", 70)
            words = [w for w, _, _ in ch]
            total = d.textlength(" ".join(words), font=f)
            x = W / 2 - total / 2; y = 1690
            for w, s, e in ch:
                col = ACC if s <= lt < e else INK
                d.text((x, y), w, font=f, fill=col, anchor="lm", stroke_width=6, stroke_fill=DARK)
                x += d.textlength(w + " ", font=f)
            return


def render(ep_dir, preview=False):
    E = json.load(open(os.path.join(ep_dir, "episode.json")))
    tmp = tempfile.mkdtemp()
    imgs = {}
    # ---- voice per scene
    segs, t = [], 0.35
    voice = []
    prepare_lexicon([sc["say"] for sc in E["scenes"]], tmp)
    for sc in E["scenes"]:
        a = tts(sc["say"], tmp, E.get("speed", 1.0))
        d = len(a) / SR
        segs.append((t, d)); voice.append(a); t += d + 0.28
    total = t + 0.6
    print(f"duration {total:.1f}s")
    vtrack = np.zeros(int(total * SR) + SR, np.float32)
    for (s, d), a in zip(segs, voice):
        i = int(s * SR); vtrack[i:i + len(a)] += a
    mix = vtrack + music(len(vtrack) / SR) * 0.55
    mix /= max(1e-6, np.abs(mix).max()) / 0.9
    wav = os.path.join(tmp, "mix.wav")
    with wave.open(wav, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((mix * 32767).astype(np.int16).tobytes())
    # ---- scene visuals
    for sc in E["scenes"]:
        p = os.path.join(ep_dir, "img", sc["img"])
        if p not in imgs:
            im = Image.open(p).convert("RGB"); imgs[p] = (im, make_bg(im))
    starts = [s - (0.35 if i == 0 else 0.14) for i, (s, _) in enumerate(segs)]
    ends = starts[1:] + [total]
    chunks = [caption_words(sc.get("cap", sc["say"]), d) for sc, (s, d) in zip(E["scenes"], segs)]
    pw, ph = PANEL[2] - PANEL[0], PANEL[3] - PANEL[1]

    def scene_img(i, tt):
        sc = E["scenes"][i]; im, bg = imgs[os.path.join(ep_dir, "img", sc["img"])]
        u = ease((tt - starts[i]) / max(0.1, ends[i] - starts[i]))
        (x0, y0, z0), (x1, y1, z1) = sc["kb"]
        box = cover_crop(im, pw / ph, x0 + (x1 - x0) * u, y0 + (y1 - y0) * u, z0 + (z1 - z0) * u)
        fr = bg.copy()
        fr.paste(im.resize((pw, ph), Image.BILINEAR, box=box), (PANEL[0], PANEL[1]))
        return fr

    def frame(n):
        tt = n / FPS
        i = max(k for k in range(len(starts)) if starts[k] <= tt) if tt >= starts[0] else 0
        fr = scene_img(i, tt)
        if i + 1 < len(starts) and tt > ends[i] - 0.25:      # crossfade into next scene
            fr = Image.blend(fr, scene_img(i + 1, tt), ease((tt - (ends[i] - 0.25)) / 0.25))
        d = ImageDraw.Draw(fr)
        d.rectangle((0, PANEL[1] - 4, W, PANEL[1]), fill=ACC); d.rectangle((0, PANEL[3], W, PANEL[3] + 4), fill=ACC)
        d.rectangle((0, 0, int(W * tt / total), 10), fill=ACC)
        tag = E.get("tag", "")
        if tag:
            f = font("Inter-Bold.otf", 40); tw = d.textlength(tag, font=f)
            d.rounded_rectangle((W / 2 - tw / 2 - 26, 92, W / 2 + tw / 2 + 26, 156), 32, fill=ACC)
            d.text((W / 2, 124), tag, font=f, fill=DARK, anchor="mm")
        sc = E["scenes"][i]
        draw_headline(d, sc["head"], tt - starts[i])
        s, du = segs[i]
        if tt >= s - 0.05: draw_caption(d, chunks[i], tt - s)
        cr = sc.get("credit")
        if cr:
            d.text((W - 24, PANEL[3] - 18), "Photo: " + cr, font=font("Inter-Medium.otf", 24),
                   fill=(235, 235, 235), anchor="rs", stroke_width=2, stroke_fill=DARK)
        return fr

    nfr = int(total * FPS)
    if preview:
        for k, sec in enumerate([0.5] + [s + d * 0.6 for s, d in segs]):
            frame(int(sec * FPS)).save(os.path.join(ep_dir, f"probe_{k}.png"))
        return
    out = os.path.join(ep_dir, "video.mp4")
    ff = subprocess.Popen(["ffmpeg", "-y", "-v", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}",
                           "-r", str(FPS), "-i", "-", "-i", wav, "-c:v", "libx264", "-preset", "medium", "-crf", "20",
                           "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k",
                           "-af", "loudnorm=I=-14:TP=-1.5:LRA=11", "-shortest", "-movflags", "+faststart", out],
                          stdin=subprocess.PIPE)
    for n in range(nfr):
        ff.stdin.write(frame(n).tobytes())
    ff.stdin.close(); ff.wait()
    frame(int((segs[0][0] + segs[0][1] * 0.7) * FPS)).save(os.path.join(ep_dir, "cover.png"))
    # ---- thumbnail
    th = E["thumb"]; im = imgs[os.path.join(ep_dir, "img", th["img"])][0]
    T = im.resize((1280, 720), Image.LANCZOS, box=cover_crop(im, 16 / 9, *th["focus"], 1.0))
    T = ImageEnhance.Brightness(T).enhance(0.8); d = ImageDraw.Draw(T)
    f = font("Inter-Black.otf", 110); y = 120
    for k, ln in enumerate(th["lines"]):
        d.text((th.get("x", 640), y), ln, font=f, fill=ACC if k == 0 else INK, anchor="mm", stroke_width=10, stroke_fill=DARK)
        y += 130
    T.save(os.path.join(ep_dir, "thumbnail.png"))
    with open(os.path.join(ep_dir, "metadata.txt"), "w") as m:
        m.write(E["title"] + "\n\n" + E["description"] + "\n")
    print("wrote", out)


if __name__ == "__main__":
    render(sys.argv[1], "--preview" in sys.argv)
