"""python small.py <film folder> [...]   Makes upload_small.mp4 (about 9 MB, x265 two-pass) from upload.mp4, for places with a 10 MB limit. Prints size and likeness (SSIM, 1 = identical)."""
import re, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

dirs = [Path(a).resolve() for a in sys.argv[1:]] or sys.exit(__doc__)
BT = "-colorspace bt709 -color_primaries bt709 -color_trc bt709".split()


def ff(a, cwd): return subprocess.run(["ffmpeg", "-hide_banner", "-y", *a], cwd=cwd, capture_output=True, text=True, errors="replace", check=True).stderr


def one(d):
    i, o = str(d / "upload.mp4"), d / "upload_small.mp4"
    sec = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", i], capture_output=True, text=True, check=True).stdout)
    br = f"{int((9.1e6 * 8 / sec - 200000) / 1000)}k"
    with tempfile.TemporaryDirectory() as w:
        v = lambda n: ["-c:v", "libx265", "-preset", "slow", "-b:v", br, "-pix_fmt", "yuv420p", "-x265-params", f"pass={n}:pools=5:log-level=error"]
        ff(["-i", i, "-an", *v(1), "-f", "null", "-"], w)
        ff(["-i", i, *v(2), "-tag:v", "hvc1", *BT, "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(o)], w)
        q = re.findall(r"All:([\d.]+)", ff(["-i", str(o), "-i", i, "-lavfi", "ssim", "-f", "null", "-"], w))[-1]
    mb = o.stat().st_size / 1e6
    return f"{d.name}: {mb:.2f} MB, {sec:.1f} s, likeness {q}" + ("" if mb < 10 else "   !! over 10 MB")


with ThreadPoolExecutor(3) as ex:
    for r in ex.map(one, dirs): print(r)
