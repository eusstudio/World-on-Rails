#!/usr/bin/env python3
"""Pop-up "Subscribe" label: a red button with a bell and a short follow line. It slides in, stays a few
seconds and fades away (Nad, 13 Dec 2026: a label that disappears once shown).

  python3 tools/subscribe_label.py --png OUT.png WIDTH              # just the label picture
  python3 tools/subscribe_label.py VIDEO.mp4 START SECONDS [OUT]    # burn it into a video (vertical or wide)
Prints the output path. Any failure leaves the video as it was and prints the input path."""
import os, subprocess, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont

FD = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts")
def F(name, size): return ImageFont.truetype(os.path.join(FD, name), int(size))

def label(width):
    k = width / 1000.0
    W, H = int(1000 * k), int(330 * k)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0)); ds = ImageDraw.Draw(sh)
    bx0, by0, bx1, by1 = 140 * k, 30 * k, 860 * k, 200 * k
    ds.rounded_rectangle((bx0 + 8 * k, by0 + 12 * k, bx1 + 8 * k, by1 + 12 * k), 40 * k, fill=(0, 0, 0, 150))
    sh = sh.filter(ImageFilter.GaussianBlur(14 * k)); im.alpha_composite(sh)
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((bx0, by0, bx1, by1), 40 * k, fill=(229, 9, 20, 255))
    # bell
    cx, cy = bx0 + 95 * k, (by0 + by1) / 2
    d.pieslice((cx - 34 * k, cy - 44 * k, cx + 34 * k, cy + 24 * k), 180, 360, fill="white")
    d.rectangle((cx - 34 * k, cy - 10 * k, cx + 34 * k, cy + 18 * k), fill="white")
    d.polygon([(cx - 46 * k, cy + 30 * k), (cx + 46 * k, cy + 30 * k), (cx + 34 * k, cy + 14 * k), (cx - 34 * k, cy + 14 * k)], fill="white")
    d.ellipse((cx - 11 * k, cy + 30 * k, cx + 11 * k, cy + 50 * k), fill="white")
    d.text((bx0 + 160 * k, cy + 4 * k), "SUBSCRIBE", font=F("Inter-Black.otf", 92 * k), fill="white", anchor="lm")
    d.text((W / 2, by1 + 70 * k), "& follow World on Rails", font=F("Inter-Bold.otf", 58 * k), fill=(255, 255, 255, 255),
           anchor="mm", stroke_width=int(5 * k), stroke_fill=(0, 0, 0, 200))
    return im

def burn(video, start, secs, out=None):
    out = out or os.path.splitext(video)[0] + "_sub.mp4"
    w, h = map(int, subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                                    "-of", "csv=p=0", video], capture_output=True, text=True, check=True).stdout.strip().split(","))
    lw = int(w * (0.80 if h > w else 0.42)); png = os.path.splitext(out)[0] + "_label.png"; label(lw).save(png)
    lh = Image.open(png).height
    y0 = int(h * (0.62 if h > w else 0.70)); x = (w - lw) // 2
    t0, t1 = float(start), float(start) + float(secs)
    fc = (f"[1:v]format=rgba,fade=t=in:st={t0:.2f}:d=0.35:alpha=1,fade=t=out:st={t1 - 0.5:.2f}:d=0.5:alpha=1[l];"
          f"[0:v][l]overlay=x={x}:y='{y0}+max(0,1-(t-{t0:.2f})/0.35)*{int(h * 0.04)}':enable='between(t,{t0:.2f},{t1:.2f})':format=auto,format=yuv420p[v]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", video, "-loop", "1", "-framerate", "30", "-i", png, "-filter_complex", fc,
                    "-map", "[v]", "-map", "0:a?", "-c:v", "libx264", "-preset", "medium", "-crf", "16", "-pix_fmt", "yuv420p",
                    "-c:a", "copy", "-shortest", "-movflags", "+faststart", out], check=True)
    return out

if __name__ == "__main__":
    if sys.argv[1] == "--png":
        label(int(sys.argv[3]) if len(sys.argv) > 3 else 1000).save(sys.argv[2]); print(sys.argv[2])
    else:
        try: print(burn(sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] if len(sys.argv) > 4 else None))
        except Exception as e:
            print("::warning::subscribe label skipped:", e, file=sys.stderr); print(sys.argv[1])
