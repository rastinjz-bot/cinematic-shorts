"""Craft score 0-100 for smooth, matched editing.

python score.py <video> [<video> ...] [--cuts] [--ref]     --cuts: list every hard cut   --ref: letterboxed film, measure the full picture

There is no official standard for "good editing": this is only a yardstick for ONE style. Three professional trailers
scored 69-76 on it, because trailers cut hard and fast on purpose, and soft blends are not counted as cuts.
Only the loudness part follows real practice (about -14 LUFS, true peak under -1 dB).
Story, taste and emotion cannot be measured: they need eyes and ears.
"""
import os, re, shutil, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np
from scipy import ndimage as nd

FF = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"
FPS, SR = 24, 16000


def frames(p, ref):
    """RGB frames of the PICTURE area only (no bars, title, captions)"""
    crop = "crop=iw:ih*0.74:0:ih*0.13,scale=128:72" if ref else "crop=iw:ih*0.50:0:ih*0.18,scale=108:96"
    w, h = (128, 72) if ref else (108, 96)
    raw = subprocess.run([FF, "-v", "error", "-i", str(p), "-an", "-vf", f"fps={FPS},{crop}", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
    return np.frombuffer(raw, np.uint8).reshape(-1, h, w, 3).astype(np.float32) / 255


def lab(x):
    x = np.where(x > .04045, ((x + .055) / 1.055) ** 2.4, x / 12.92)
    m = np.array([[.4124, .3576, .1805], [.2126, .7152, .0722], [.0193, .1192, .9505]]) / np.array([[.9505], [1], [1.089]])
    f = np.cbrt(np.maximum(x @ m.T.astype(np.float32), .008856))
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def shift(a, b):
    """camera movement between two grey frames in pixels (phase correlation)"""
    w = np.outer(np.hanning(a.shape[0]), np.hanning(a.shape[1]))
    A, B = np.fft.rfft2((a - a.mean()) * w), np.fft.rfft2((b - b.mean()) * w)
    r = np.fft.irfft2(A.conj() * B / (abs(A.conj() * B) + 1e-6), a.shape)
    y, x = np.unravel_index(r.argmax(), r.shape)
    return (y - a.shape[0] if y > a.shape[0] // 2 else y), (x - a.shape[1] if x > a.shape[1] // 2 else x)


def attention(g):
    """where people look in a few frames: what moves differently from the camera, plus local contrast, plus a pull to the centre"""
    h, w = g.shape[1:]
    m = np.zeros((h, w))
    for a, b in zip(g, g[1:]):
        m += abs(nd.shift(b, [-s for s in shift(a, b)], order=0, mode="nearest") - a)
    c = abs(g[-1] - nd.gaussian_filter(g[-1], 9))
    m, c = nd.gaussian_filter(m, 5), nd.gaussian_filter(c, 5)
    y, x = np.mgrid[0:h, 0:w]
    s = (m / (m.max() + 1e-6) * .65 + c / (c.max() + 1e-6) * .35) * np.exp(-(((x / w - .5) / .45) ** 2 + ((y / h - .5) / .5) ** 2) / 2)
    s = s ** 4
    return (s * x).sum() / s.sum() / w, (s * y).sum() / s.sum() / h


def cuts_of(rgb):
    g = rgb.mean(-1)
    d = abs(np.diff(g, axis=0)).mean((1, 2))
    hist = np.stack([np.histogram(f, 24, (0, 1))[0] for f in g]) / g[0].size
    hd = abs(np.diff(hist, axis=0)).sum(1) / 2
    s = d * 3 + hd
    med = nd.median_filter(s, 13)
    k = [i + 1 for i in range(1, len(s) - 1) if s[i] > .30 and s[i] > 2.6 * med[i] + .06 and s[i] == s[max(0, i - 3):i + 4].max()]
    return k


def ramp(v, good, bad):
    """1.0 at 'good' or better, 0.0 at 'bad' or worse"""
    return float(np.clip((v - bad) / (good - bad), 0, 1))


def measure(p, ref=False):
    with ThreadPoolExecutor(3) as ex:
        fr = ex.submit(frames, p, ref)
        au = ex.submit(lambda: np.frombuffer(subprocess.run([FF, "-v", "error", "-i", str(p), "-vn", "-ac", "1", "-ar", str(SR), "-f", "f32le", "-"], capture_output=True).stdout, np.float32))
        lo = ex.submit(lambda: subprocess.run([FF, "-hide_banner", "-i", str(p), "-vn", "-af", "ebur128=peak=true", "-f", "null", "-"], capture_output=True, text=True, errors="replace").stderr[-900:])
        rgb, a, l = fr.result(), au.result(), lo.result()
    g = rgb.mean(-1)
    cuts = cuts_of(rgb)
    rows = []
    for k in cuts:
        A, B = rgb[max(0, k - 6):k - 0], rgb[k + 1:k + 7]
        if len(A) < 4 or len(B) < 4 or min(A[-1].mean(), B[0].mean()) < .03:
            continue
        ga, gb = A.mean(-1), B.mean(-1)
        ax, ay = attention(ga[-5:]); bx, by = attention(gb[:5])
        la, lb = lab(A[-2]), lab(B[1])
        va, vb = np.array(shift(ga[-3], ga[-2])), np.array(shift(gb[1], gb[2]))
        mo = lambda q: float(abs(np.diff(q, axis=0)).mean() * 100)
        rows.append(dict(t=k / FPS, eye=float(np.hypot(ax - bx, ay - by)), light=float(abs(la[..., 0].mean() - lb[..., 0].mean())),
                         colour=float(np.hypot(*(la[..., 1:].mean((0, 1)) - lb[..., 1:].mean((0, 1))))),
                         contrast=float(abs(la[..., 0].std() - lb[..., 0].std())), ma=mo(ga[-4:]), mb=mo(gb[:4]),
                         clash=bool(va[1] * vb[1] < -8)))
    # sound: 50 ms level curve
    n = SR // 20
    e = 20 * np.log10(np.sqrt((a[:len(a) // n * n].reshape(-1, n) ** 2).mean(1)) + 1e-5)
    s3 = nd.uniform_filter1d(e, 3)
    d = s3[6:] - s3[:-6]                                              # change over 0.3 s
    body = e[10:-20] if len(e) > 60 else e
    med = np.median(body)
    num = lambda k: float(re.findall(k + r":\s+(-?[\d.]+|-inf)", l)[-1])
    I, TP, LRA = num("I"), num("Peak"), num("LRA")
    mins = len(rgb) / FPS / 60
    ups = nd.label(d > 12)[1] / mins                                  # sudden rises a minute
    downs = nd.label(d < -14)[1] / mins                               # sudden drops a minute
    holes = float((body < med - 22).mean())
    L = lab(rgb[::12])
    lo5, hi95 = np.percentile(L[..., 0], 5), np.percentile(L[..., 0], 95)
    shots = np.diff([0] + cuts + [len(rgb)]) / FPS
    return dict(rows=rows, n=len(cuts), asl=float(shots.mean()), short=float((shots < .8).mean()), I=I, TP=TP, LRA=LRA, ups=ups, downs=downs, holes=holes,
                black=float(lo5), white=float(hi95), sat=float(np.hypot(L[..., 1], L[..., 2]).mean()), lightsd=float(L[..., 0].mean((1, 2)).std()), dur=len(rgb) / FPS)


def score(m):
    r = m["rows"]
    q = lambda k: np.array([x[k] for x in r]) if r else np.array([0.])
    move = np.array([min(1, max(x["ma"], x["mb"]) / 3) for x in r]) if r else np.array([1.])
    P = {
        "eye trace (subject stays where you look)": (20, np.mean([ramp(v, .10, .38) for v in q("eye")])),
        "light match across cuts": (12, np.mean([ramp(v, 5, 26) for v in q("light")])),
        "colour match across cuts": (12, np.mean([ramp(v, 4, 18) for v in q("colour")])),
        "cuts land on movement": (10, float(move.mean())),
        "no direction clash": (4, 1 - float(np.mean(q("clash")))),
        "rhythm (no flash cuts)": (7, ramp(m["short"], .05, .5) * ramp(m["asl"], 1.8, .7)),
        "film contrast and colour": (10, ramp(m["black"], 9, 28) * .35 + ramp(m["white"] - m["black"], 62, 32) * .4 + ramp(abs(m["sat"] - 15), 7, 17) * .25),
        "no sudden sound jumps": (12, ramp(m["ups"], 4, 26) * .6 + ramp(m["downs"], 2, 16) * .4),
        "no sound holes": (6, ramp(m["holes"], .01, .15)),
        "loudness standard": (7, ramp(abs(m["I"] + 14), 1.5, 8) * .6 + ramp(m["TP"], -.9, .8) * .4),
    }
    return round(sum(w * v for w, v in P.values()), 1), P


def main():
    ref, det = "--ref" in sys.argv, "--cuts" in sys.argv
    vids = [v for v in sys.argv[1:] if not v.startswith("--")]
    with ThreadPoolExecutor(4) as ex:
        ms = list(ex.map(lambda v: measure(v, ref), vids))
    for v, m in zip(vids, ms):
        tot, P = score(m)
        print(f"\n{Path(v).parent.name}/{Path(v).name}: {tot}/100   {m['n']} cuts, avg shot {m['asl']:.1f}s, {m['I']:.1f} LUFS, peak {m['TP']:.1f}, "
              f"rises {m['ups']:.1f}/min, drops {m['downs']:.1f}/min, holes {m['holes'] * 100:.0f}%, black {m['black']:.0f}, white {m['white']:.0f}, sat {m['sat']:.0f}")
        print("   " + " | ".join(f"{k.split(' (')[0]} {w * x:.0f}/{w}" for k, (w, x) in P.items()))
        r = m["rows"]
        if r:
            print("   median per cut: " + ", ".join(f"{k} {np.median([x[k] for x in r]):.2f}" for k in ("eye", "light", "colour", "contrast", "ma", "mb")))
        if det:
            for x in r:
                print(f"     {x['t']:6.2f}s eye {x['eye']:.2f} light {x['light']:4.0f} colour {x['colour']:4.0f} move {x['ma']:.1f}>{x['mb']:.1f}{' CLASH' if x['clash'] else ''}")


if __name__ == "__main__":
    main()
