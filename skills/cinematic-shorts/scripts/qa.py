"""Quality check a finished video like an editor would: listen for gaps, jumps and cut-off words,
and look for black/frozen frames. Writes qa.png (waveform + loudness + frames) and qa.txt.

Usage: python qa.py "<film folder or video.mp4>"      (the speech part needs faster-whisper; it is skipped without it)
"""
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
FF = os.environ.get("FFMPEG") or shutil.which("ffmpeg") or "ffmpeg"


def ff(args):
    return subprocess.run([FF, "-hide_banner"] + args, capture_output=True, text=True, encoding="utf-8",
                          errors="replace").stderr


def main(target):
    p = Path(target)
    video = p / "final.mp4" if p.is_dir() else p
    folder = video.parent
    out, issues = [], []
    dur = float(re.search(r"Duration: (\d+):(\d+):([\d.]+)", ff(["-i", str(video)])).groups()[2]) + \
        60 * int(re.search(r"Duration: (\d+):(\d+)", ff(["-i", str(video)])).group(2))
    out.append(f"VIDEO {video} ({dur:.1f}s)")

    # --- audio: loudness every 100 ms ---
    raw = subprocess.run([FF, "-v", "quiet", "-i", str(video), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True).stdout
    a = np.frombuffer(raw, np.int16).astype(np.float32) / 32768.0
    win = 1600
    n = len(a) // win
    rms = np.sqrt(np.mean(a[:n * win].reshape(n, win) ** 2, axis=1) + 1e-12)
    db = 20 * np.log10(rms)
    med = float(np.median(db))
    out.append(f"AUDIO median level {med:.1f} dB")
    # gaps: >= 0.3 s more than 18 dB under the median
    quiet = db < med - 18
    i = 0
    while i < n:
        if quiet[i]:
            j = i
            while j < n and quiet[j]:
                j += 1
            if j - i >= 3 and i > 2 and j < n - 3:
                issues.append(f"{i / 10:5.1f}s  SOUND HOLE {(j - i) / 10:.1f}s (near silence)")
            i = j
        i += 1
    # jumps: level change > 12 dB between neighbouring 300 ms windows
    sm = np.convolve(db, np.ones(3) / 3, mode="same")
    for k in range(3, n - 3):
        jump = sm[k + 2] - sm[k - 1]
        if abs(jump) > 12 and abs(sm[k + 1] - sm[k]) > 6:
            issues.append(f"{k / 10:5.1f}s  LEVEL JUMP {jump:+.0f} dB")
    # clicks: big sample-to-sample steps
    d = np.abs(np.diff(a))
    for idx in np.where(d > 0.6)[0][:10]:
        issues.append(f"{idx / 16000:5.1f}s  CLICK / POP")

    # --- speech: words cut off at the edges of clips, long pauses ---
    try:
        from faster_whisper import WhisperModel
        model = WhisperModel("small", device="cpu", compute_type="int8")
        segs, _ = model.transcribe(a, word_timestamps=True, vad_filter=False)
        words = [w for s in segs for w in (s.words or [])]
        out.append("HEARD: " + " ".join(w.word.strip() for w in words))
        for w1, w2 in zip(words, words[1:]):
            gap = w2.start - w1.end
            if gap > 1.0:
                issues.append(f"{w1.end:5.1f}s  SPEECH PAUSE {gap:.1f}s ('{w1.word.strip()}' -> '{w2.word.strip()}')")
        for w in words:
            if w.probability < 0.35 and len(w.word.strip()) > 2:
                issues.append(f"{w.start:5.1f}s  UNCLEAR WORD '{w.word.strip()}' (p={w.probability:.2f}), maybe cut off")
    except Exception as e:
        out.append(f"(speech check skipped: {e})")

    # --- video: black or frozen frames, cuts ---
    bl = ff(["-i", str(video), "-vf", "blackdetect=d=0.15:pix_th=0.12", "-an", "-f", "null", "-"])
    for m in re.finditer(r"black_start:([\d.]+) black_end:([\d.]+)", bl):
        issues.append(f"{float(m.group(1)):5.1f}s  BLACK FRAMES {float(m.group(2)) - float(m.group(1)):.2f}s")
    # a short video that opens on black loses people in the first second
    op = ff(["-t", "2", "-i", str(video), "-vf", "blackdetect=d=0.1:pix_th=0.12", "-an", "-f", "null", "-"])
    m = re.search(r"black_start:([\d.]+) black_end:([\d.]+)", op)
    blocked = bool(m) and float(m.group(1)) < 0.3
    if blocked:
        issues.append(f"  0.0s  OPENS ON BLACK until {float(m.group(2)):.2f}s: fix this before you publish")
    fr = ff(["-i", str(video), "-vf", "freezedetect=n=0.002:d=0.8", "-an", "-f", "null", "-"])
    for m in re.finditer(r"freeze_start: ([\d.]+)", fr):
        issues.append(f"{float(m.group(1)):5.1f}s  FROZEN PICTURE")
    sc = ff(["-i", str(video), "-vf", "select='gt(scene,0.25)',showinfo", "-an", "-f", "null", "-"])
    cuts = [float(x) for x in re.findall(r"pts_time:([\d.]+)", sc)]
    if cuts:
        lens = np.diff([0] + cuts + [dur])
        out.append(f"CUTS {len(cuts)}  avg shot {lens.mean():.1f}s  longest {lens.max():.1f}s  shortest {lens.min():.2f}s")
        for c, l in zip([0] + cuts, lens):
            if l < 0.35:
                issues.append(f"{c:5.1f}s  FLASH CUT {l:.2f}s (too short, looks like a glitch)")

    # --- picture of the sound + frames, to look at ---
    png = folder / "qa.png"
    subprocess.run([FF, "-y", "-v", "error", "-i", str(video), "-filter_complex",
                    f"[0:a]showwavespic=s=2400x260:split_channels=0:colors=0x33ccff,"
                    f"drawgrid=w=iw/{max(int(dur), 1)}:h=0:color=white@0.25[w];"
                    f"[0:v]fps=1,scale=110:-2,tile={max(int(dur), 1)}x1,scale=2400:-2[f];[f][w]vstack[o]",
                    "-map", "[o]", "-frames:v", "1", str(png)])
    out.append(f"PICTURE {png}")
    out.append(f"ISSUES ({len(issues)}):")
    out += sorted(issues, key=lambda s: float(s.split("s")[0])) or ["  none found"]
    txt = "\n".join(out)
    (folder / "qa.txt").write_text(txt, encoding="utf-8")
    print(txt)
    return 2 if blocked else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
