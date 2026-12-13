#!/usr/bin/env python3
"""Widescreen 4K long-form renderer for World on Rails (free tools only: ffmpeg, Pillow, Kokoro).

  python3 render_long.py EPISODE_DIR [--preview]

EPISODE_DIR/long.json:
 {"title": "...", "out": "long_4k.mp4",
  "beats": [ {"chapter": "optional chapter title", "say": "narration",
              "shots": [ {"clip": "file.mp4", "start": 3.0, "credit": "Author, CC BY 4.0", "w": 1},
                         {"photo": "file.jpg", "credit": "...", "zoom": "in"|"out"|"pan"},
                         {"title": "BIG OPENING TITLE", "sub": "subtitle", "clip": "...", "start": 0} ] } ] }
Clips live in EPISODE_DIR/clips, photos in EPISODE_DIR/img.  --preview renders a contact sheet only.
Each shot is graded (contrast, saturation, gentle S-curve) and sharpened (stronger on upscaled sources),
encoded straight to the final quality, then the shots are joined without re-encoding.
"""
import json, os, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
sys.path.append(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pipeline"))
import look as L                                       # shared bright, punchy house look
W, H, FPS, SR = 3840, 2160, 30, 48000
SCALE = float(os.environ.get("LONG_SCALE", "1"))      # 0.5 = 1080p test render
OW, OH = int(W * SCALE) // 2 * 2, int(H * SCALE) // 2 * 2
FD = "/usr/share/fonts/opentype/inter/"
GRADE = L.GRADE
CLARITY = "unsharp=13:11:0.4:3:3:0"                   # local contrast, cuts through haze
CRF = os.environ.get("LONG_CRF", "17"); PRESET = os.environ.get("LONG_PRESET", "faster")


def font(n, s): return ImageFont.truetype(FD + n, int(s * SCALE))


def probe(path):
    j = json.loads(subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                   "stream=width,height:format=duration", "-of", "json", path], capture_output=True, text=True).stdout)
    s = j["streams"][0]; return s["width"], s["height"], float(j["format"]["duration"])


def overlay_png(path, credit=None, chapter=None, title=None, sub=None, tag=None, subscribe=False):
    im = Image.new("RGBA", (OW, OH), (0, 0, 0, 0)); d = ImageDraw.Draw(im); k = SCALE
    if subscribe:    # pop-up Subscribe label (same look as the Shorts); render_shot fades it in and out
        try:
            sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "tools"))
            import subscribe_label
            lab = subscribe_label.label(int(OW * 0.36))
            im.alpha_composite(lab, ((OW - lab.width) // 2, int(OH * 0.64)))
        except Exception as e:
            print("subscribe label skipped:", e, flush=True)
    if tag:          # small label on the opening preview, e.g. COMING UP
        f = font("Inter-Black.otf", 54); tw = d.textlength(tag, font=f)
        d.rounded_rectangle((90 * k, 80 * k, 90 * k + tw + 70 * k, 170 * k), 16 * k, fill=(255, 196, 0, 235))
        d.text((125 * k, 125 * k), tag, font=f, fill=(20, 20, 20, 255), anchor="lm")
    if credit:
        f = font("Inter-Medium.otf", 34); t = credit
        tw = d.textlength(t, font=f)
        d.rounded_rectangle((OW - tw - 90 * k, OH - 96 * k, OW - 40 * k, OH - 40 * k), 14 * k, fill=(0, 0, 0, 120))
        d.text((OW - 65 * k, OH - 68 * k), t, font=f, fill=(235, 235, 235, 230), anchor="rm")
    if chapter:
        f = font("Inter-Black.otf", 120); f2 = font("Inter-Bold.otf", 44)
        x, y = 170 * k, OH - 380 * k
        d.rectangle((x - 40 * k, y - 70 * k, x - 22 * k, y + 120 * k), fill=(255, 196, 0, 255))
        d.text((x, y - 40 * k), "WORLD ON RAILS", font=f2, fill=(255, 196, 0, 255), anchor="ls")
        d.text((x, y + 95 * k), chapter.upper(), font=f, fill=(255, 255, 255, 255), anchor="ls",
               stroke_width=int(4 * k), stroke_fill=(0, 0, 0, 160))
    if title:
        f = font("Inter-Black.otf", 230); f2 = font("Inter-SemiBold.otf", 70)
        d.text((OW / 2, OH / 2 - 20 * k), title, font=f, fill=(255, 255, 255, 255), anchor="ms",
               stroke_width=int(6 * k), stroke_fill=(0, 0, 0, 170))
        if sub: d.text((OW / 2, OH / 2 + 110 * k), sub, font=f2, fill=(255, 196, 0, 255), anchor="ms",
                       stroke_width=int(3 * k), stroke_fill=(0, 0, 0, 170))
    im.save(path)


def render_shot(ep, sh, dur, out, tmp, idx, fade_in=False, fade_out=False):
    ov = os.path.join(tmp, f"ov{idx}.png")
    overlay_png(ov, sh.get("credit"), sh.get("_chapter"), sh.get("title"), sh.get("sub"), sh.get("_tag"), sh.get("_subscribe"))
    fades = []
    if fade_in: fades.append("fade=t=in:st=0:d=0.6")
    if fade_out: fades.append(f"fade=t=out:st={dur - 0.6:.2f}:d=0.6")
    if sh.get("clip"):
        src = os.path.join(ep, "clips", sh["clip"]); sw, shh, sd = probe(src)
        up = shh < 2000                                   # upscaled source: sharpen harder
        sharp = CLARITY + "," + ("unsharp=7:7:1.1:5:5:0.0" if up else "unsharp=5:5:0.6:5:5:0.0")
        st = float(sh.get("start", 0))
        speed = float(sh.get("speed", 1.0))
        if st + dur * speed > sd: st = max(0.0, sd - dur * speed - 0.05)
        cz = float(sh.get("crop_zoom", 1.0))   # >1 trims the edges, e.g. 1.35 with cy 1 drops labels at the top
        vf = (f"setpts=PTS/{speed},fps={FPS},scale={int(OW * cz) // 2 * 2}:{int(OH * cz) // 2 * 2}:force_original_aspect_ratio=increase:flags=lanczos,"
              f"crop={OW}:{OH}:(iw-{OW})*{sh.get('cx', 0.5)}:(ih-{OH})*{sh.get('cy', 0.5)},"
              f"{L.clip_filter(src, st, dur * speed)}{GRADE},{sharp}")
        inp = ["-ss", f"{st:.2f}", "-t", f"{dur * speed + 0.2:.2f}", "-i", src]
    else:
        src = os.path.join(ep, "img", sh["photo"]); im = Image.open(src).convert("RGB")
        if im.mode == "RGB" and not sh.get("bw"):
            im = L.photo(im)                                # normalise levels, grade and sharpen the still
        big = os.path.join(tmp, f"big{idx}.png")
        # cover-crop to 16:9 at 1.25x output size, then a slow push in / pull out / pan via crop
        r = W / H; iw, ih = im.size
        if iw / ih > r: nw = int(ih * r); im = im.crop(((iw - nw) // 2, 0, (iw - nw) // 2 + nw, ih))
        else: nh = int(iw / r); y0 = int((ih - nh) * sh.get("cy", 0.5)); im = im.crop((0, y0, iw, y0 + nh))
        BW, BH = int(OW * 1.3) // 2 * 2, int(OH * 1.3) // 2 * 2
        im.resize((BW, BH), Image.LANCZOS).save(big)
        z = sh.get("zoom", "in"); D = max(dur, 0.1)
        if z == "pan":
            vf = (f"scale={int(OW * 1.22) // 2 * 2}:{int(OH * 1.22) // 2 * 2}:flags=lanczos,"
                  f"crop={OW}:{OH}:x='(iw-{OW})*min(1,t/{D:.2f})':y='(ih-{OH})/2',")
        else:
            a, b = (1.0, 1.22) if z == "in" else (1.22, 1.0)
            fz = f"({a}+({b}-{a})*min(1,t/{D:.2f}))"
            vf = (f"scale=w='trunc({OW}*{fz}/2)*2':h='trunc({OH}*{fz}/2)*2':eval=frame:flags=lanczos,"
                  f"crop={OW}:{OH},")
        vf += f"{CLARITY},unsharp=5:5:0.4:5:5:0.0"     # photo already graded by look.photo
        inp = ["-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 0.2:.2f}", "-i", big]
    vf += ",format=yuv420p"
    fc = f"[0:v]{vf}[b];[1:v]format=rgba[o];[b][o]overlay=0:0:format=auto"
    if sh.get("_chapter") or sh.get("title") or sh.get("_subscribe"):
        fc = (f"[0:v]{vf}[b];[1:v]format=rgba,fade=t=in:st=0.4:d=0.6:alpha=1,fade=t=out:st={min(dur - 0.7, 4.5):.2f}:d=0.6:alpha=1[o];"
              f"[b][o]overlay=0:0:format=auto")
    if fades: fc += "," + ",".join(fades)
    fc += ",format=yuv420p[v]"
    subprocess.run(["ffmpeg", "-v", "error", "-y", *inp, "-loop", "1", "-framerate", str(FPS), "-t", f"{dur + 0.2:.2f}", "-i", ov,
                    "-filter_complex", fc, "-map", "[v]", "-frames:v", str(int(round(dur * FPS))), "-r", str(FPS),
                    "-c:v", "libx264", "-preset", PRESET, "-crf", CRF, "-profile:v", "high", "-pix_fmt", "yuv420p",
                    "-x264-params", "keyint=60:min-keyint=60", out], check=True)


def main(ep, preview=False):
    import render_rail as R
    E = json.load(open(os.path.join(ep, "long.json"), encoding="utf-8"))
    tmp = tempfile.mkdtemp(prefix="long_")
    off = 1 if E.get("preview") else 0
    beats = E["beats"] = with_preview(E)
    for ref in E.get("subscribe", []):    # [[beat, shot], ...] as written: where the Subscribe label pops up
        try: beats[ref[0] + off]["shots"][ref[1]]["_subscribe"] = True
        except (IndexError, KeyError): print("subscribe label: no shot", ref, flush=True)
    import speech
    for b in beats:
        if b.get("say"): b["say"] = speech.say(b["say"])
    tl = os.path.join(ep, "timeline.npz")
    if not os.path.exists(tl):    # the voice is only needed when narrating; later stages reuse the saved timeline
        R.prepare_lexicon([b["say"] for b in beats if b.get("say")], tmp)
        man = {**speech.LEX, **E.get("lexicon", {})}
        keep = [l for l in open(R.EXTRA_LEX, encoding="utf-8") if l.split(" ", 1)[0] not in man]
        with open(R.EXTRA_LEX, "w", encoding="utf-8") as f:
            f.writelines(keep); f.writelines(f"{k} {v}\n" for k, v in man.items())
    if os.path.exists(tl):        # planned earlier (parallel render): reuse narration and timing
        z = np.load(tl, allow_pickle=True); voice = list(z["voice"])
        for b, (bt, bd) in zip(beats, z["times"]): b["_t"], b["_d"] = float(bt), float(bd)
        t = float(z["end"])
    else:
        t, voice = float(E.get("lead", 1.2)), []
        for b in beats:
            if b.get("say"):
                a = R.tts(b["say"], tmp, E.get("speed", 1.0)); d = len(a) / SR
            else:
                a = np.zeros(1, np.float32); d = float(b.get("dur", 4))
            b["_t"], b["_d"] = t, d; voice.append(a)
            t += d + float(b.get("gap", E.get("gap", 0.55)))
        if os.environ.get("PLAN_ONLY"):
            np.savez(tl, voice=np.array(voice, dtype=object), times=np.array([(b["_t"], b["_d"]) for b in beats]), end=t)
            print(f"planned {(t + 2) / 60:.1f} min", flush=True)
            if t + 2 > 890:   # YouTube refuses uploads over 15:00 until the channel is verified
                sys.exit(f"script runs {t + 2:.0f} s, over 14:50; shorten it")
            return
    total = t + 2.0
    print(f"duration {total / 60:.1f} min, {len(beats)} beats", flush=True)
    if total > 890:   # YouTube refuses uploads over 15:00 until the channel is verified
        sys.exit(f"script runs {total:.0f} s, over 14:50; shorten it")
    # shot timeline: each beat's span is split across its shots by weight
    shots = []
    for i, b in enumerate(beats):
        start = 0.0 if i == 0 else b["_t"] - 0.25
        end = beats[i + 1]["_t"] - 0.25 if i + 1 < len(beats) else total
        ws = [float(s.get("w", 1)) for s in b["shots"]]; span = end - start; acc = start
        for j, s in enumerate(b["shots"]):
            d = span * ws[j] / sum(ws)
            if j == 0 and b.get("chapter"): s["_chapter"] = b["chapter"]
            shots.append((s, acc, d, bool(b.get("chapter")) and j == 0)); acc += d
    if preview:
        cols = 8; th = (480, 270); rows = (len(shots) + cols - 1) // cols
        sheet = Image.new("RGB", (cols * th[0], rows * th[1]), (20, 20, 20))
        for k, (s, a, d, _) in enumerate(shots):
            out = os.path.join(tmp, f"p{k}.jpg")
            render_shot(ep, s, min(d, 1.0), os.path.join(tmp, f"p{k}.mp4"), tmp, k)
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-sseof", "-0.2", "-i", os.path.join(tmp, f"p{k}.mp4"), "-frames:v", "1", out], check=True)
            sheet.paste(Image.open(out).resize(th), ((k % cols) * th[0], (k // cols) * th[1]))
        sheet.save(os.path.join(ep, "contact_sheet.jpg"), quality=88); print("sheet ok"); return
    segdir = os.environ.get("SEGDIR", os.path.join(ep, "segs")); os.makedirs(segdir, exist_ok=True)
    part = os.environ.get("PART")            # "i/n": render every n-th shot only, for parallel jobs
    pi, pn = (int(x) for x in part.split("/")) if part else (0, 1)
    segs = []
    for k, (s, a, d, chap) in enumerate(shots):
        out = os.path.join(segdir, f"s{k:03d}.mp4"); segs.append(os.path.abspath(out))
        if k % pn != pi or (os.environ.get("ASSEMBLE") and os.path.exists(out)): continue
        render_shot(ep, s, d, out, tmp, k, fade_in=(k == 0), fade_out=(k == len(shots) - 1))
        print(f"shot {k + 1}/{len(shots)} {d:.1f}s", flush=True)
    if part: print("part done", part, flush=True); return
    lst = os.path.join(tmp, "list.txt")
    open(lst, "w").write("".join(f"file '{p}'\n" for p in segs))
    vtr = np.zeros(int(total * SR) + SR, np.float32)
    for b, a in zip(beats, voice): s0 = int(b["_t"] * SR); vtr[s0:s0 + len(a)] += a
    mix = vtr + music_bed(ep, vtr, E)
    mix /= max(1e-6, np.abs(mix).max()) / 0.9
    wav = os.path.join(tmp, "mix.wav")
    with wave.open(wav, "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR); w.writeframes((mix * 32767).astype(np.int16).tobytes())
    out = os.path.join(ep, E.get("out", "long_4k.mp4"))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", lst, "-i", wav, "-map", "0:v", "-map", "1:a",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-ac", "2", "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                    "-shortest", "-movflags", "+faststart", out], check=True)
    # chapters for the YouTube description
    ch = [f"{int(b['_t'] // 60)}:{int(b['_t'] % 60):02d} {b['chapter']}" for b in beats if b.get("chapter")]
    if ch and not beats[0].get("chapter"): ch.insert(0, "0:00 Intro")
    elif ch: ch[0] = "0:00 " + ch[0].split(" ", 1)[1]
    open(os.path.join(ep, "chapters.txt"), "w").write("\n".join(ch) + "\n")
    print("wrote", out, flush=True)


def with_preview(E):
    """Put the opening preview in front of the beats: a quick montage of shots taken from later in the video,
    with one line of narration on what is coming. long.json:
      "preview": {"say": "Coming up: ...", "shots": [[beat, shot], [beat, shot, clip_start], ...]}
    Beat and shot numbers count from 0 in the beats list as written."""
    import copy
    pv, beats = E.get("preview"), E["beats"]
    if not pv or (beats and beats[0].get("_preview")): return beats
    shots = []
    for ref in pv["shots"]:
        sh = copy.deepcopy(beats[ref[0]]["shots"][ref[1]])
        for k in ("title", "sub", "_chapter"): sh.pop(k, None)
        sh["w"] = 1; sh["_tag"] = pv.get("tag", "COMING UP")
        if len(ref) > 2 and "clip" in sh: sh["start"] = ref[2]
        shots.append(sh)
    return [{"_preview": True, "say": pv["say"], "shots": shots, "gap": pv.get("gap", 0.8)}] + beats


def music_bed(ep, vtr, E):
    """Background music from EP/music (fetched from Commons, credited in the description), played in order,
    crossfaded, looped if short and faded out at the end. It sits well under the narration (about 20 dB
    below the voice while someone speaks, about 11 dB below in the pauses). No files: no music at all.
    The old synthesised chords-and-clacks track is not used any more (13 Dec 2026)."""
    d = os.path.join(ep, "music")
    files = sorted(os.path.join(d, f) for f in os.listdir(d)) if os.path.isdir(d) else []
    n = len(vtr)
    if not files:
        print("no music files: narration only", flush=True); return np.zeros(n, np.float32)
    xf = 3 * SR
    tracks = []
    for f in files:
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", f, "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"],
                             check=True, capture_output=True).stdout
        a = np.frombuffer(raw, np.float32).copy()
        nz = np.flatnonzero(np.abs(a) > 1e-3)           # trim silence at both ends
        if len(nz): a = a[nz[0]:nz[-1] + 1]
        rms = np.sqrt(np.mean(a ** 2)) if len(a) else 0
        if rms > 0: tracks.append(a / rms)               # every track at the same loudness
        print(f"music {os.path.basename(f)} {len(a) / SR:.0f}s", flush=True)
    bed = np.zeros(0, np.float32); k = 0
    while len(bed) < n and tracks:
        a = tracks[k % len(tracks)]; k += 1
        if len(bed) >= xf and len(a) > 2 * xf:
            ramp = np.linspace(0, 1, xf, dtype=np.float32)
            head = bed[-xf:] * (1 - ramp) + a[:xf] * ramp
            bed = np.concatenate([bed[:-xf], head, a[xf:]])
        else:
            bed = np.concatenate([bed, a])
    bed = bed[:n].astype(np.float32)
    fo = min(6 * SR, n); bed[-fo:] *= np.linspace(1, 0, fo, dtype=np.float32)
    fi = min(2 * SR, n); bed[:fi] *= np.linspace(0, 1, fi, dtype=np.float32)
    voiced = np.abs(vtr) > 0.01
    vrms = np.sqrt(np.mean(vtr[voiced] ** 2)) if voiced.any() else 0.1
    talk = np.convolve(voiced.astype(np.float32), np.ones(SR) / SR, "same")      # ~1 s smoothing, no pumping
    talk = np.clip(talk * 4, 0, 1)
    under, gaps = float(E.get("music_under", 0.10)), float(E.get("music_gaps", 0.28))
    gain = vrms * (gaps - (gaps - under) * talk)
    return bed * gain


if __name__ == "__main__":
    main(sys.argv[1], "--preview" in sys.argv)
