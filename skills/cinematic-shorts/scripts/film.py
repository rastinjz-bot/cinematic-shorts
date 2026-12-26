"""Film engine: turns film.json into a smooth, cinematic vertical video.

python film.py <folder> [--draft | --sound]      --draft: quick half-size preview   --sound: redo only the sound

Reads <folder>/film.json, writes final.mp4 (best quality), upload.mp4 (smaller) and sound.wav.
Every option is explained in references/film-json.md. File paths may be absolute, or relative to the film folder,
to <folder>/assets, or to the folder you run the command from.
Needs ffmpeg and ffprobe on PATH (or set FFMPEG / FFPROBE), and numpy, scipy, pillow. FILM_WORKERS=2 lowers memory use.
"""
import json, os, re, shutil, subprocess, sys
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont
from scipy import ndimage as nd
from scipy.interpolate import PchipInterpolator

HERE = Path(__file__).resolve().parent
FF = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
FP = os.environ.get("FFPROBE") or shutil.which("ffprobe") or "ffprobe"
WORKERS = int(os.environ.get("FILM_WORKERS") or min(4, max(1, (os.cpu_count() or 2) // 2)))
MAX_H = 1440                                                                  # bigger sources are read at this height: saves memory, enough for a 1080x1920 crop
W, H, FPS, SR = 1080, 1920, 24, 48000
D_DEF = {"cut": 0, "melt": 4 / 24, "dissolve": 12 / 24, "whip": 10 / 24, "push": 10 / 24, "smoke": 18 / 24}


def probe(p):
    o = subprocess.run([FP, "-v", "error", "-select_streams", "v", "-show_entries", "stream=width,height,r_frame_rate", "-of", "csv=p=0", str(p)], capture_output=True, text=True).stdout.strip().split("\n")[0].split(",")
    a, b = o[2].split("/")
    return int(o[0]), int(o[1]), float(a) / float(b)


def find(folder, p):
    for q in (Path(p), folder / p, folder / "assets" / p, Path.cwd() / p):
        if q.is_file():
            return q.resolve()
    raise SystemExit(f"File not found: {p}\nLooked in {folder}, {folder / 'assets'} and {Path.cwd()}")


def film_speed(fps):
    return min((24 * k / fps for k in (1, 2, 3)), key=lambda s: abs(s - 1) if s <= 1.01 else 9)


# ------------------------------------------------------------------ colour
M = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]]) / np.array([[.9505], [1], [1.089]])
MI = np.linalg.inv(M)


def to_lab(x):
    x = np.where(x > .04045, ((x + .055) / 1.055) ** 2.4, x / 12.92) @ M.T
    f = np.where(x > .008856, np.cbrt(np.maximum(x, 1e-9)), 7.787 * x + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def to_rgb(l):
    y = (l[..., 0] + 16) / 116
    f = np.stack([y + l[..., 1] / 500, y, y - l[..., 2] / 200], -1)
    x = np.where(f > .2069, f ** 3, (f - 16 / 116) / 7.787) @ MI.T
    x = np.clip(x, 0, 1)
    return np.where(x > .0031308, 1.055 * x ** (1 / 2.4) - .055, 12.92 * x)


def make_lut(px, out, mid=43, warm=0.0, sat=1.0, n=33):
    """professional order: 1 balance (neutral greys), 2 exposure and contrast to a common level, 3 one film look for all shots"""
    l = to_lab(px.reshape(-1, 3) / 255.0)
    L, c = l[:, 0], np.hypot(l[:, 1], l[:, 2])
    grey = (c < 16) & (L > 18) & (L < 90)
    cast = l[grey][:, 1:].mean(0) if grey.mean() > .04 else np.zeros(2)
    cast = np.clip(cast, -9, 9) * .7
    p2, p50, p98 = np.percentile(L, [2, 50, 98])
    t50 = p50 + np.clip(mid - p50, -20, 20) * .88
    xs = np.array([0, max(p2, 1.5), 0, 0, 100.0]); xs[2] = max(p50, xs[1] + 6); xs[3] = max(min(p98, 97), xs[2] + 8)
    ys = np.array([0, min(6, p2 + 3), t50, max(min(91, p98 + 14), t50 + 24), 98.0]); ys[3] = min(ys[3], 95, t50 + 1.45 * (xs[3] - xs[2]) + 4)          # hazy shots stay soft: never stretched into burnt whites
    ys[1] = max(ys[1], t50 - 1.55 * (xs[2] - xs[1]))
    curve = PchipInterpolator(xs, ys)
    g = np.linspace(0, 1, n)
    b_, g_, r_ = np.meshgrid(g, g, g, indexing="ij")                       # .cube: red fastest
    q = to_lab(np.stack([r_, g_, b_], -1).reshape(-1, 3))
    q[:, 1:] -= cast * np.clip(q[:, :1] / 30, 0, 1)
    L0 = q[:, 0].copy()
    q[:, 0] = curve(np.clip(L0, 0, 100))
    mc = np.median(c[c > 4]) if (c > 4).any() else 10
    q[:, 1:] *= np.clip(15 / mc, .75, 1.3) ** .6 * sat
    # the look: soft S, teal shadows, warm light, rich but never neon, deep colours a little denser (like print film)
    x = q[:, 0] / 100
    x = x + .055 * np.sin((x - .5) * 2 * np.pi) * -1 * -1 * np.where(x < .5, 1, .8)
    ch = np.hypot(q[:, 1], q[:, 2])
    lim = 62 * np.tanh(ch / 62) / np.maximum(ch, 1e-6)
    q[:, 1:] *= lim[:, None] * (.55 + .45 * np.clip(x / .3, 0, 1))[:, None]
    x -= .0011 * np.minimum(ch, 60) * np.clip(1 - abs(x - .5) * 1.4, 0, 1)
    sh, hi = np.clip(1 - x / .5, 0, 1) ** 1.2, np.clip((x - .45) / .55, 0, 1) ** 1.1
    keep = np.clip(1 - ch / 45, .15, 1)                                     # strong colours (a red car, skin) keep their hue
    q[:, 1] += (-3.2 * sh + 1.6 * hi) * keep
    q[:, 2] += ((-6.5 * sh + 6.5 * hi) + warm) * keep
    q[:, 0] = np.clip(x, 0, 1) * 100 * .965 + 1.6                           # soft black, soft white
    rgb = to_rgb(q)
    Path(out).write_text(f"LUT_3D_SIZE {n}\n" + "\n".join("%.5f %.5f %.5f" % tuple(v) for v in rgb))
    return [float(v) for v in (p2, p50, p98)] + [float(v) for v in cast]


# ------------------------------------------------------------------ one shot
def shot_job(a):
    s, src, work, i, n, pre, draft = a
    w, h, fps = probe(src)
    big = h > MAX_H
    if big:
        w, h = int(round(w * MAX_H / h / 2)) * 2, MAX_H
    sp = s["_speed"]
    k = [p for p in s.get("path", [[0, .5]])]
    r = s.get("ramp")
    spd = np.array([1 + (r["top"] - 1) * np.exp(-(((j - pre) / FPS - r["peak"]) / r["width"]) ** 2) for j in range(n)]) if r else np.full(n, sp)
    pos = np.concatenate([[0], np.cumsum(spd)[:-1]]) / FPS                    # source seconds after the first frame
    tt, xx = [p[0] for p in k], [p[1] for p in k]
    z0, z1 = s.get("zoom", [1.0, 1.0])
    yy = [p[2] if len(p) > 2 else s.get("y", .5) for p in k]
    at = s["at"] - pre / FPS * sp

    def box(j):
        t = at + pos[j]
        if len(tt) > 1:
            x = float(PchipInterpolator(tt, xx)(np.clip(t, tt[0], tt[-1])))
        else:
            x = xx[0]
        y = float(np.interp(t, tt, yy))
        z = z0 + (z1 - z0) * np.clip(j / max(n - 1, 1), 0, 1)
        bh = min(h, w * H / W) / z; bw = bh * W / H
        x0 = np.clip(x * w - bw * s.get("sx", .5), 0, w - bw); y0 = np.clip(y * h - bh / 2, 0, h - bh)
        return float(x0), float(y0), float(x0 + bw), float(y0 + bh)

    vf = f"setpts=(PTS-STARTPTS)/{sp:.5f}"
    vf += f",minterpolate=fps={FPS}:mi_mode=mci:mc_mode=aobmc:me_mode=bidir:vsbmc=1:scd=none" if s.get("smooth") and not draft else f",fps={FPS}"
    if r:
        vf = f"fps={FPS}"
    if big:
        vf = f"scale={w}:{h}," + vf
    need = int(np.ceil(pos[-1] * FPS)) + 8 if r else n
    raw = subprocess.Popen([FF, "-v", "error", "-ss", f"{max(at, 0):.4f}", "-t", f"{(need / FPS if r else n / FPS * sp) + .3:.3f}", "-i", str(src), "-an", "-vf", vf, "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE)
    sz = w * h * 3
    fr = []
    while len(fr) < need:
        b = raw.stdout.read(sz)
        if len(b) < sz:
            break
        fr.append(b)
    raw.stdout.close(); raw.kill()
    if r and fr:                                                              # fast frames are blends of the frames they skip = natural motion blur
        A = [np.frombuffer(f, np.uint8) for f in fr]; fr = []
        for j in range(n):
            i0 = min(pos[j] * FPS, len(A) - 1); m = max(1, int(round(spd[j] * .7))); q = [A[min(int(round(i0)) + z, len(A) - 1)] for z in range(m)]
            fr.append(q[0].tobytes() if m == 1 else (sum(x.astype(np.uint16) for x in q) // m).astype(np.uint8).tobytes())
    if not fr:
        raise RuntimeError(f"no frames: {src} {at}")
    while len(fr) < n:
        fr.append(fr[-1])
    img = lambda j: Image.frombuffer("RGB", (w, h), fr[j])
    sam = np.concatenate([np.asarray(img(j).resize((54, 96), Image.BOX, box=box(j)), np.float32).reshape(-1, 3) for j in np.linspace(0, n - 1, 9).astype(int)])
    st = make_lut(sam, work / f"l{i:02d}.cube", s.get("bright", 43), s.get("warm", 0), s.get("sat", 1.0))
    ow, oh = (W // 2, H // 2) if draft else (W, H)
    out = work / f"s{i:02d}.mp4"
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ow}x{oh}", "-r", str(FPS), "-i", "-", "-vf", f"lut3d=l{i:02d}.cube:interp=tetrahedral,unsharp=5:5:.45:3:3:0", "-c:v", "libx264", "-preset", "ultrafast", "-crf", "8", "-pix_fmt", "yuv444p", str(out)], stdin=subprocess.PIPE, cwd=work)
    for j in range(n):
        enc.stdin.write(img(j).resize((ow, oh), Image.BICUBIC if not draft else Image.BILINEAR, box=box(j)).tobytes())
    enc.stdin.close(); enc.wait()
    return i, st


# ------------------------------------------------------------------ transitions
LIN = (np.arange(256) / 255.0).astype(np.float32) ** 2.2
UNL = (np.linspace(0, 1, 4097) ** (1 / 2.2) * 255 + .5).astype(np.uint8)
mixl = lambda A, B, m: UNL[((LIN[A] * (1 - m) + LIN[B] * m) * 4096).astype(np.int32)]


def warp_x(A, off, blur):
    h, w = A.shape[:2]
    a = A[::2, ::2].astype(np.float32)
    idx = np.arange(w // 2) + off / 2
    p = 2 * (w // 2)
    idx = np.abs((idx + p // 2) % p - p // 2).astype(int).clip(0, w // 2 - 1)     # mirrored edges: never a black border
    a = nd.uniform_filter1d(a[:, idx], max(1, int(blur / 2)), axis=1, mode="reflect")
    a = nd.uniform_filter1d(a, max(1, int(blur / 5)), axis=1, mode="reflect")
    return np.asarray(Image.fromarray(a.clip(0, 255).astype(np.uint8)).resize((w, h), Image.BILINEAR))


def zoomed(A, z, spread):
    h, w = A.shape[:2]
    im = Image.fromarray(A)
    acc = 0
    for q in np.linspace(z - spread, z + spread, 6):
        q = max(q, 1.0); bw, bh = w / q, h / q
        acc = acc + np.asarray(im.resize((w // 2, h // 2), Image.BILINEAR, box=((w - bw) / 2, (h - bh) / 2, (w + bw) / 2, (h + bh) / 2)), np.float32)
    return np.asarray(Image.fromarray((acc / 6).astype(np.uint8)).resize((w, h), Image.BILINEAR))


def blend(kind, A, B, p, d):
    s = p * p * (3 - 2 * p)
    if kind in ("dissolve", "melt"):
        return mixl(A, B, np.float32(s))
    if kind == "whip":
        w = A.shape[1]
        va, vb = p ** 2.2, (1 - p) ** 2.2
        m = np.float32(np.clip((p - .36) / .28, 0, 1))
        a = warp_x(A, d * w * .9 * va, 6 + 420 * p ** 1.5) if m < 1 else A
        b = warp_x(B, -d * w * .9 * vb, 6 + 420 * (1 - p) ** 1.5) if m > 0 else B
        return mixl(a, b, m)
    if kind == "push":
        m = np.float32(np.clip((p - .34) / .32, 0, 1))
        a = zoomed(A, 1 + .55 * p ** 2, .09 * p) if m < 1 else A
        b = zoomed(B, 1 + .32 * (1 - p) ** 2, .07 * (1 - p)) if m > 0 else B
        return mixl(a, b, m)
    if kind == "smoke":
        g = nd.gaussian_filter(A[::12, ::12].mean(-1).astype(np.float32), 3)
        r = np.argsort(np.argsort(g.ravel())).reshape(g.shape) / g.size            # brightest smoke opens first
        m = np.clip((r - (1.12 - 1.42 * s)) / .30, 0, 1); m = m * m * (3 - 2 * m)
        m = np.asarray(Image.fromarray((m * 255).astype(np.uint8)).resize((A.shape[1], A.shape[0]), Image.BICUBIC), np.float32)[..., None] / 255
        return mixl(A, B, m)
    return B if p >= .5 else A


# ------------------------------------------------------------------ titles
def font(name, size):
    return ImageFont.truetype(str(HERE / "fonts" / name), size)


STY = {"title": ("BarlowCondensed-Bold.ttf", 118, 10, 1360), "sub": ("BarlowCondensed-SemiBold.ttf", 54, 12, 1478), "cap": ("TitilliumWeb-SemiBold.ttf", 62, 0, 1430),
       "name": ("BarlowCondensed-SemiBold.ttf", 40, 10, 1330), "ask": ("BarlowCondensed-Bold.ttf", 82, 4, 1330)}


def text_png(t, k, out):
    f0, size, track, y = STY[t.get("style", "cap")]
    y = t.get("y", y); size = t.get("size", size)
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0)); d = ImageDraw.Draw(im)
    for line in t["text"].split("\n"):
        while True:
            f = font(f0, size); tw = sum(f.getlength(c) + track for c in line) - track if track else f.getlength(line)
            if tw <= W - 130:
                break
            size -= 2
        x = (W - tw) / 2
        if track:
            for c in line:
                d.text((x, y), c, font=f, fill=(246, 243, 236, 255)); x += f.getlength(c) + track
        else:
            d.text((x, y), line, font=f, fill=(246, 243, 236, 255))
        y += int(size * 1.16)
    a = im.getchannel("A")
    sh = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    soft = np.asarray(a.filter(ImageFilter.GaussianBlur(22)), np.float32) * 1.7 + np.asarray(a.filter(ImageFilter.GaussianBlur(5)), np.float32) * .55
    sh.putalpha(Image.fromarray(np.clip(soft, 0, 165).astype(np.uint8)))
    Image.alpha_composite(sh, im).save(out)


def furniture(out, brand):
    """soft light fall-off (the eye stays on the subject), a gentle floor for the text, a small quiet brand mark"""
    y, x = np.mgrid[0:H, 0:W].astype(np.float32)
    r = np.sqrt(((x - W / 2) / (W * .74)) ** 2 + ((y - H * .47) / (H * .66)) ** 2)
    a = np.clip((r - .52) / .75, 0, 1) ** 1.6 * 150 + np.clip((y - H * .62) / (H * .38), 0, 1) ** 1.5 * 62
    im = np.zeros((H, W, 4), np.uint8); im[..., 3] = a.clip(0, 175)
    im = Image.fromarray(im); d = ImageDraw.Draw(im)
    if brand:
        f = font("TitilliumWeb-Black.ttf", 34); t = str(brand).upper()
        tw = sum(f.getlength(c) + 9 for c in t); x0 = (W - tw) / 2 + 8
        d.polygon([(x0 - 30, 129), (x0 - 20, 129), (x0 - 28, 155), (x0 - 38, 155)], fill=(225, 6, 0, 235))
        for c in t:
            d.text((x0, 118), c, font=f, fill=(255, 255, 255, 205)); x0 += f.getlength(c) + 9
    im.save(out)


# ------------------------------------------------------------------ sound
def pcm(src, a=0.0, d=None, af="anull"):
    c = [FF, "-v", "error", "-ss", f"{max(a, 0):.4f}"] + (["-t", f"{d:.4f}"] if d else []) + ["-i", str(src), "-vn", "-af", af, "-ac", "2", "-ar", str(SR), "-f", "f32le", "-"]
    x = np.frombuffer(subprocess.run(c, capture_output=True).stdout, np.float32).reshape(-1, 2).copy()
    if not len(x): print(f"  note: no sound found in {Path(src).name} at {max(a, 0):.2f} s")
    return x


db = lambda x: 10 ** (x / 20)


def level(x, target):
    if not len(x): return x                                                   # a clip without sound
    m = np.sqrt(nd.uniform_filter1d((x ** 2).mean(1), SR // 10) + 1e-12)
    act = m[m > np.percentile(m, 95) * .12]
    return x * min(db(target) / (np.sqrt((act ** 2).mean()) + 1e-9), 40)


def fades(x, i, o):
    n, m = min(int(i * SR), len(x)), min(int(o * SR), len(x))
    if n: x[:n] *= np.sin(np.linspace(0, np.pi / 2, n))[:, None]
    if m: x[-m:] *= np.cos(np.linspace(0, np.pi / 2, m))[:, None]
    return x


def put(bus, x, t):
    i = int(round(t * SR))
    if i < 0: x, i = x[-i:], 0
    x = x[:max(0, len(bus) - i)]
    bus[i:i + len(x)] += x


def sound(F, shots, starts, total, folder, out):
    N = int(total * SR); get = lambda p: find(folder, p)
    nat, voi, bed, mus, hit = (np.zeros((N, 2), np.float32) for _ in range(5))
    def natural(k):
        s = shots[k]
        if s.get("nat") is None: return None
        lead, tail = s.get("lead", .35 if k else 0), s.get("tail", .8)
        sp = s["_speed"]
        x = pcm(get(s.get("natsrc", s["src"])), s.get("natat", s["at"]) - lead * sp, (s["len"] + lead + tail) * sp, f"highpass=f=45,atempo={max(sp, .5):.4f}")
        return fades(level(x, -25 + s["nat"]), max(lead * 2, .05) if k else .5, tail * 1.6), starts[k] - lead
    def voice(v):
        x = pcm(get(v["src"]), v["from"] - .12, v["to"] - v["from"] + .34, "highpass=f=85,adeclick=w=40:o=75,acompressor=threshold=0.09:ratio=3:attack=8:release=160,equalizer=f=3200:t=q:w=1.1:g=1.5,deesser=i=0.55:m=0.6:f=0.5,equalizer=f=7500:t=q:w=1.2:g=-4" + (f",lowpass=f={v['lp']}" if v.get("lp") else ""))
        return fades(level(x, -18.5 + v.get("gain", 0)), .10, .26), v["at"] - .12
    def effect(q):
        x = pcm(get(q["sfx"]))
        if not len(x): return x, 0
        m = nd.uniform_filter1d(abs(x).mean(1), 480)
        pk = q.get("peak", m.argmax() / SR); x = x / (abs(x).max() + 1e-9) * db(-9 + q.get("gain", 0))
        if q.get("len"): x = fades(x[:int(q["len"] * SR)], 0, min(1.2, q["len"] / 2))
        return x, q["at"] - pk
    with ThreadPoolExecutor(8) as ex:
        A, B, C = list(ex.map(natural, range(len(shots)))), list(ex.map(voice, F.get("voices", []))), list(ex.map(effect, F.get("hits", [])))
    for r in A:
        if r: put(nat, *r)
    for r in B: put(voi, *r)
    for r in C: put(hit, *r)
    for b in F.get("bed", []):
        x = pcm(get(b["file"]), b.get("from", 0)); a, z = b.get("at", 0), b.get("to", total)
        n = int((z - a) * SR); X = int(1.5 * SR); y = fades(x.copy(), 1.5, 1.5) if len(x) > 4 * X else x.copy(); L = np.zeros((n, 2), np.float32); i = 0
        while i < n:                                                         # loop with long crossfades
            put(L, y, i / SR); i += max(len(y) - X, SR)
        put(bed, fades(level(L, -34 + b.get("gain", 0)), b.get("fade", 1.0 if a else .15), 1.0), a)
    T = np.arange(N) / SR
    m = F.get("music")
    if m:
        x = pcm(get(m["file"]), m.get("from", 0), total + .5)
        put(mus, level(x, -23 + m.get("gain", 0)), 0)
        if m.get("points"):
            mus *= db(np.interp(T, *zip(*m["points"])))[:, None].astype(np.float32)
        fades(mus, m.get("fade_in", .4), m.get("fade_out", 1.8))
    # smooth ducking: starts 0.3 s before the voice, comes back over a second. No pumping, no jumps
    v = np.sqrt(nd.uniform_filter1d((voi ** 2).mean(1), SR // 8).clip(0)); on = (v > db(-38)).astype(np.float32)
    on = nd.maximum_filter1d(on[::480], 27); on = nd.gaussian_filter1d(on, 11); on = np.interp(T, np.arange(len(on)) * .01, on)[:, None]
    duck = lambda x, q: x * db(-q * on).astype(np.float32)
    mix = voi + duck(nat, F.get("duck_nat", 14)) + duck(bed, 4) + duck(mus, F.get("duck_music", 6)) + duck(hit, 3)
    e = nd.gaussian_filter1d(np.sqrt(nd.uniform_filter1d((mix ** 2).mean(1), SR // 20).clip(0))[::480], 6); e = np.interp(T, np.arange(len(e)) * .01, e)
    g = np.where(e > db(-19), (np.maximum(e, 1e-6) / db(-19)) ** -.45, 1.0); mix *= g[:, None].astype(np.float32)          # glue
    fades(mix, .05, F.get("end_fade", .7))
    raw = out.with_name("mix.wav")
    subprocess.run([FF, "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", str(raw)], input=mix.astype(np.float32).tobytes(), check=True)
    gain = 0.0
    for _ in range(3):                                                       # real standards: -14 LUFS, true peak under -1 dB
        af = f"volume={gain:.2f}dB,aresample=192000,alimiter=limit=0.80:attack=4:release=120:level=disabled,aresample={SR}"
        r = subprocess.run([FF, "-hide_banner", "-y", "-i", str(raw), "-af", af + ",ebur128=peak=true", "-ar", str(SR), "-c:a", "pcm_s16le", str(out)], capture_output=True, text=True, errors="replace").stderr
        I = float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r)[-1])
        if abs(I + 14) < .3 or I < -60: break
        gain += -14 - I
    return I


# ------------------------------------------------------------------ main
def render(folder, draft=False, sound_only=False):
    folder = Path(folder).resolve(); F = json.loads((folder / "film.json").read_text(encoding="utf-8"))
    work = folder / "_film"; work.mkdir(exist_ok=True)
    S = F["shots"]
    if F.get("snap"):                                                        # move every cut to the nearest beat
        b = np.array(F["music"]["beats"], float) - F["music"].get("from", 0)
        t = np.cumsum([s["len"] for s in S]); q = [b[abs(b - x).argmin()] if abs(b - x).min() < F["snap"] and not s.get("free") else x for x, s in zip(t, S)]; q[-1] = t[-1]
        for s, n in zip(S, np.diff([0] + q)): s["len"] = float(n)
    edge = np.round(np.cumsum([0] + [s["len"] for s in S]) * FPS).astype(int)
    src = lambda s: find(folder, s["src"])
    half = [0] + [int(round((s.get("d") or D_DEF[s.get("join", "cut")]) * FPS / 2)) if s.get("join", "cut") != "cut" else 0 for s in S[1:]] + [0]
    for i, s in enumerate(S):
        s["_speed"] = s.get("speed") or film_speed(probe(src(s))[2]); s["len"] = (edge[i + 1] - edge[i]) / FPS
    cuts_in = lambda s: json.loads(c.read_text()) if (c := Path(str(src(s)) + ".cuts.json")).exists() else []
    for i, s in enumerate(S):
        r = s.get("ramp"); used = s["len"] * s["_speed"] if not r else s["len"] + (r["top"] - 1) * r["width"] * 1.7725
        s["_used"] = used; a, b = s["at"] - half[i] / FPS * s["_speed"], s["at"] + used + half[i + 1] / FPS * s["_speed"]
        bad = [c for c in cuts_in(s) if a + .02 < c < b - .02]
        if bad: print(f"  !! shot {i} {s['src']} {a:.2f}-{b:.2f} has the source's own cut inside at {bad}")
    jobs = [(s, src(s), work, i, int(edge[i + 1] - edge[i] + half[i] + half[i + 1]), half[i], draft) for i, s in enumerate(S)]
    total = edge[-1] / FPS
    if sound_only:                                                           # keep the picture, change only the sound (seconds instead of minutes)
        I = sound(F, S, edge[:-1] / FPS, total, folder, folder / "sound.wav")
        for f in ("final.mp4", "upload.mp4"):
            subprocess.run([FF, "-v", "error", "-y", "-i", str(folder / f), "-i", str(folder / "sound.wav"), "-map", "0:v", "-map", "1:a", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k", "-t", f"{total:.3f}", "-movflags", "+faststart", str(work / f)], check=True)
            os.replace(work / f, folder / f)
        return print(f"OK sound only {folder.name}: {I:.1f} LUFS")
    with ProcessPoolExecutor(WORKERS) as ex, ThreadPoolExecutor(1) as tx:
        au = tx.submit(sound, F, S, edge[:-1] / FPS, total, folder, folder / "sound.wav")
        for i, st in ex.map(shot_job, jobs):
            print(f"  shot {i:2d} {S[i]['src'][-28:]:28s} {S[i]['at']:7.2f} {S[i]['len']:.2f}s x{S[i]['_speed']:.2f} {S[i].get('join', 'cut'):8s} was black/mid/white {st[0]:.0f}/{st[1]:.0f}/{st[2]:.0f} cast {st[3]:+.0f},{st[4]:+.0f}")
        I = au.result()
    ow, oh = (W // 2, H // 2) if draft else (W, H)
    # titles + light + grain in one encode
    furniture(work / "furn.png", F.get("brand", "")); tt = F.get("titles", [])
    for k, t in enumerate(tt): text_png(t, k, work / f"t{k:02d}.png")
    ins, fc = ["-loop", "1", "-r", str(FPS), "-i", str(work / "furn.png")], [f"[0:v]scale={W}:{H}:flags=bilinear,format=yuv444p,split[a][b];[b]scale=270:480,format=gbrp,lutrgb=r='max(val-165,0)*2.6':g='max(val-175,0)*1.35':b='max(val-185,0)*.8',gblur=sigma=9,scale={W}:{H}:flags=bicubic,format=gbrp[hal];[a]format=gbrp[aa];[aa][hal]blend=all_mode=screen:all_opacity=.42,format=yuv444p[h];[h]noise=c0s=7:c0f=t+u[g];[g][1:v]overlay=format=auto:shortest=1[x0]"]
    for k, t in enumerate(tt):
        d = t["to"] - t["at"]; f = t.get("fade", .22 if t.get("style", "cap") == "cap" else .5)
        ins += ["-loop", "1", "-r", str(FPS), "-t", f"{d:.3f}", "-i", str(work / f"t{k:02d}.png")]
        fc.append(f"[{k + 2}:v]format=rgba,fade=t=in:st=0:d={f}:alpha=1,fade=t=out:st={d - f:.3f}:d={f}:alpha=1,setpts=PTS+{t['at']:.3f}/TB[t{k}];[x{k}][t{k}]overlay=eof_action=pass:format=auto[x{k + 1}]")
    fc.append(f"[x{len(tt)}]format=yuv420p[v]")
    out = folder / ("draft.mp4" if draft else "final.mp4"); na = 2 + len(tt)
    enc = subprocess.Popen([FF, "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{ow}x{oh}", "-r", str(FPS), "-i", "-"] + ins + ["-i", str(folder / "sound.wav"), "-filter_complex", ";".join(fc), "-map", "[v]", "-map", f"{na}:a", "-r", str(FPS), "-t", f"{total:.3f}",
                            "-c:v", "libx264", "-preset", "veryfast" if draft else "fast", "-crf", "24" if draft else "18", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", str(out)], stdin=subprocess.PIPE)
    sz = ow * oh * 3
    dec = lambda i: subprocess.Popen([FF, "-v", "error", "-i", str(work / f"s{i:02d}.mp4"), "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], stdout=subprocess.PIPE, bufsize=sz * 4)
    get = lambda p: np.frombuffer(p.stdout.read(sz), np.uint8).reshape(oh, ow, 3)
    cur = dec(0)
    for i in range(len(S)):
        for _ in range(edge[i + 1] - edge[i] - half[i] - half[i + 1]):
            enc.stdin.write(cur.stdout.read(sz))
        if i + 1 < len(S):
            nx = dec(i + 1); n = 2 * half[i + 1]; kind, dr = S[i + 1].get("join", "cut"), S[i + 1].get("dir", 1)
            pairs = [(get(cur), get(nx)) for _ in range(n)]
            if n:
                with ThreadPoolExecutor(6) as tx:
                    for o in tx.map(lambda q: blend(kind, q[1][0], q[1][1], (q[0] + 1) / (n + 1), dr), enumerate(pairs)): enc.stdin.write(o.tobytes())
            cur.stdout.close(); cur.wait(); cur = nx
    enc.stdin.close(); enc.wait(); cur.stdout.close()
    if not draft:
        subprocess.run([FF, "-v", "error", "-y", "-i", str(out), "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-maxrate", "9M", "-bufsize", "16M", "-c:a", "copy", "-movflags", "+faststart", str(folder / "upload.mp4")])
    use = {}
    for s in S: use[s["src"]] = use.get(s["src"], 0) + s["_used"]
    print(f"OK {folder.name}: {total:.1f}s, {len(S)} shots, {I:.1f} LUFS | source seconds: " + ", ".join(f"{Path(k).name} {v:.1f}" for k, v in use.items()))


if __name__ == "__main__":
    render(sys.argv[1], "--draft" in sys.argv, "--sound" in sys.argv)
