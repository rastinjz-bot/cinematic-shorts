"""python demo.py [folder]   Makes a small demo film with no footage needed: draws three clips (sun, moon, lamp), makes its own music, wind and whoosh, and writes film.json.
Everything in it is generated here, so it is free to use. The idea to notice: the round shape stays at the same place on screen, so the pictures melt into each other."""
import json, subprocess, sys
from pathlib import Path
import numpy as np

out = Path(sys.argv[1] if len(sys.argv) > 1 else "demo-film").resolve(); A = out / "assets"; A.mkdir(parents=True, exist_ok=True)
W, H, FPS, SEC, SR = 960, 540, 25, 5, 48000
y, x = np.mgrid[0:H, 0:W].astype(np.float32); rng = np.random.default_rng(4)
glow = lambda cx, cy, r, soft: 1 / (1 + np.exp(np.clip((np.hypot(x - cx, y - cy) - r) / soft, -60, 60)))
hill = lambda base, amp, k, ph: (y > base + amp * np.sin(x / k + ph)).astype(np.float32)
C = lambda r, g, b: np.array([r, g, b], np.float32)


def mix(img, m, col): return img * (1 - m[..., None]) + col * m[..., None]


def sun(t):
    img = C(70, 60, 110) + (y / H)[..., None] * C(165, 75, -30); cx, cy = W * (.62 - .03 * t), H * (.40 + .012 * t)
    img = mix(img, glow(cx, cy, 150, 60) * .45, C(255, 170, 90)); img = mix(img, glow(cx, cy, 78, 1.5), C(255, 228, 170))
    img = mix(img, hill(H * .66, 22, 140, 1 + t * .15), C(70, 40, 60)); return mix(img, hill(H * .80, 30, 90, 3 + t * .35), C(26, 18, 34))


flakes = rng.random((260, 3))
def moon(t):
    img = C(10, 18, 42) + (y / H)[..., None] * C(26, 38, 58); cx, cy = W * (.40 + .02 * t), H * .46
    img = mix(img, glow(cx, cy, 140, 55) * .35, C(120, 150, 210)); m = glow(cx, cy, 80, 1.5); img = mix(img, m, C(222, 230, 244))
    for a, b, r in ((-25, -18, 16), (22, 12, 22), (-6, 34, 10)): img = mix(img, glow(cx + a, cy + b, r, 2) * .28, C(120, 130, 155))
    img = mix(img, hill(H * .78, 26, 120, 2 + t * .3), C(196, 208, 226)); return snow(img, t)


def snow(img, t):
    for fx, fy, s in flakes:
        px, py = int((fx * W + 40 * t * (s + .4)) % W), int((fy * H + 130 * t * (s + .5)) % H); r = 1 + int(s * 2); img[py:py + r, px:px + r] = 235
    return img


def lamp(t):
    a = .5 * np.sin(t * 2.2 - 1.2); cx, cy = W * .5 + 330 * np.sin(a), H * -.18 + 370 * np.cos(a)
    img = C(24, 18, 16) + (np.sin(x / 37) * 3 + np.sin(y / 53) * 3)[..., None]; img = mix(img, glow(cx, cy, 260, 110) * .5, C(190, 110, 50))
    d = np.abs((x - W * .5) * (cy + H * .18) - (y + H * .18) * (cx - W * .5)) / 370; img = mix(img, ((d < 2.5) & (y < cy)).astype(np.float32), C(60, 44, 36)); return mix(img, glow(cx, cy, 80, 1.5), C(255, 226, 170))


def clip(name, f):
    p = subprocess.Popen(["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-vf", "scale=1920:1080:flags=bicubic", "-c:v", "libx264", "-crf", "16", "-pix_fmt", "yuv420p", str(A / name)], stdin=subprocess.PIPE)
    for k in range(SEC * FPS): p.stdin.write(f(k / FPS).clip(0, 255).astype(np.uint8).tobytes())
    p.stdin.close(); p.wait(); print("made", name)


def wav(name, s):
    s = np.stack([s, np.roll(s, 300)], 1) if s.ndim == 1 else s
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "f32le", "-ar", str(SR), "-ac", "2", "-i", "-", str(A / name)], input=(s / (abs(s).max() + 1e-9) * .7).astype(np.float32).tobytes(), check=True); print("made", name)


def noise(n, lo, hi):
    f = np.fft.rfft(rng.standard_normal(n)); q = np.fft.rfftfreq(n, 1 / SR); return np.fft.irfft(f * np.exp(-(q / hi) ** 2) * (1 - np.exp(-(q / lo) ** 2)) / np.sqrt(q + 20), n)


for n, f in (("sun.mp4", sun), ("moon.mp4", moon), ("lamp.mp4", lamp)): clip(n, f)
T = np.arange(SR * 14) / SR; m = np.zeros_like(T)
for k, chord in enumerate(([146.8, 220, 293.7, 349.2], [116.5, 174.6, 233.1, 349.2], [174.6, 220, 261.6, 440], [130.8, 196, 261.6, 329.6])):
    e = np.exp(-((T - (k * 3.2 + 1.8)) / 1.7) ** 2)
    for fq in chord: m += e * sum(np.sin(2 * np.pi * fq * h * T + h) / h ** 2.2 for h in (1, 2, 3)) * (1 + .15 * np.sin(2 * np.pi * .2 * T + fq))
wav("music.wav", m); wav("wind.wav", noise(SR * 9, 120, 900) * (1 + .4 * np.sin(np.arange(SR * 9) / SR * .9)))
n = SR * 2; e = np.exp(-((np.arange(n) / SR - 1.0) / .28) ** 2); wav("whoosh.wav", noise(n, 300, 2600) * e)

L = [2.6, 2.8, 2.4, 3.2]; S = [0] + [round(float(v), 2) for v in np.cumsum(L)]
film = dict(
    music={"file": "music.wav", "from": 0, "gain": 3, "fade_in": .3, "fade_out": 1.8},
    bed=[{"file": "wind.wav", "gain": 4}], hits=[{"sfx": "whoosh.wav", "at": S[3], "gain": -6}],
    titles=[{"text": "SAME PLACE,", "at": .4, "to": 2.5, "style": "title", "y": 1240, "size": 104}, {"text": "SAME SHAPE", "at": 2.9, "to": 5.2, "style": "title", "y": 1240, "size": 104},
            {"text": "Your eye never has to search", "at": 5.6, "to": 7.7}, {"text": "MADE WITH CINEMATIC SHORTS", "at": 8.4, "to": S[4], "style": "sub", "y": 1270}, {"text": "WHAT WILL YOU MAKE?", "at": 8.9, "to": S[4], "style": "ask", "y": 1350}],
    shots=[{"src": "sun.mp4", "at": .3, "len": L[0], "path": [[0, .62, .40], [5, .47, .46]]},
           {"src": "moon.mp4", "at": .6, "len": L[1], "path": [[0, .40, .46], [5, .50, .46]], "join": "dissolve", "d": .5},
           {"src": "lamp.mp4", "at": .5, "len": L[2], "path": [[t / 5, round(.5 + 330 / 960 * float(np.sin(.5 * np.sin(t / 5 * 2.2 - 1.2))), 3)] for t in range(26)], "join": "dissolve", "d": .5},
           {"src": "sun.mp4", "at": 1.2, "len": L[3], "path": [[0, .62, .40], [5, .47, .46]], "zoom": [1.0, 1.12], "join": "dissolve", "d": .5}])
(out / "film.json").write_text(json.dumps(film, indent=1), encoding="utf8")
print(f"\nNow run:  python {Path(__file__).with_name('film.py')} {out} --draft")
