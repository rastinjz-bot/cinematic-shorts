"""python srccuts.py <video> [<video> ...]   Finds the cuts inside source videos and saves them beside each one as <video>.cuts.json (film.py and strip.py read it).
It misses some cuts and sees a few that are not there, so always look at the strip as well."""
import json, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import numpy as np


def cuts(p):
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=r_frame_rate", "-of", "csv=p=0", p], capture_output=True, text=True).stdout.strip().split("\n")[0].strip(",").split("/")
    f = float(r[0]) / float(r[1])
    b = subprocess.run(["ffmpeg", "-v", "error", "-threads", "4", "-i", p, "-an", "-vf", "scale=48:27", "-pix_fmt", "rgb24", "-f", "rawvideo", "-"], capture_output=True).stdout
    a = np.frombuffer(b, np.uint8).reshape(-1, 27 * 48 * 3).astype(np.float32)
    d = np.abs(np.diff(a, axis=0)).mean(1)
    m = np.array([np.median(d[max(0, i - 12):i + 13]) for i in range(len(d))])
    return p, [round((i + 1) / f, 2) for i in np.where((d > 14) & (d > 3 * m + 5))[0]]


if __name__ == "__main__":
    with ThreadPoolExecutor(4) as ex: out = dict(ex.map(cuts, sys.argv[1:]))
    for k, v in out.items():
        Path(str(Path(k).resolve()) + ".cuts.json").write_text(json.dumps([float(x) for x in v])); print(Path(k).name, len(v), [float(x) for x in v])
