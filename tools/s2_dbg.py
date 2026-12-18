"""s2 test only: find where an HDR clip turns black in the Short renderer's clip filter."""
import subprocess, sys, os
sys.path.insert(0, 'pipeline'); import look as L
src = sys.argv[1]
norm = L.clip_filter(src, 2, 6); print("FILTER", repr(norm), flush=True)
tail = L.GRADE + ",unsharp=13:11:0.4:3:3:0,unsharp=5:5:0.6:5:5:0"
base = "fps=30,scale=-2:3840:flags=lanczos,crop=2160:3840:(iw-2160)*0.5:0,"
variants = {"plain": base.rstrip(","), "norm": base + norm.rstrip(","), "grade": base + L.GRADE,
            "full": base + norm + tail, "fmt8_full": "format=yuv420p," + base + tail,
            "tonemap": "zscale=t=linear:npl=100,format=gbrpf32le,zscale=p=bt709,tonemap=hable:desat=0,zscale=t=bt709:m=bt709:r=tv,format=yuv420p," + base + tail}
for k, vf in variants.items():
    out = f"/tmp/v_{k}.jpg"
    r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "3", "-i", src, "-frames:v", "1", "-vf", vf, "-q:v", "3", out], capture_output=True, text=True)
    y = subprocess.run(["ffmpeg", "-v", "error", "-i", out, "-vf", "signalstats,metadata=print:key=lavfi.signalstats.YAVG:file=-", "-f", "null", "-"], capture_output=True, text=True).stdout.strip().splitlines()
    print("YAVG", k, y[-1] if y else "none", r.stderr[-300:].replace("\n", " "), flush=True)
