"""python check.py <film folder> [...]   All checks on upload.mp4 at the same time: score, loudness, issues, heard words, cut sheet. Exit 1 if a score is under 80."""
import re, subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

SH = Path(__file__).resolve().parent
dirs = [Path(a).resolve() for a in sys.argv[1:]] or sys.exit(__doc__)
vids = {d: d / "upload.mp4" for d in dirs}
for v in vids.values():
    if not v.exists(): sys.exit(f"missing {v}: render first with python film.py {v.parent}")


def run(*a):
    r = subprocess.run([sys.executable, "-X", "utf8", *map(str, a)], capture_output=True, text=True, encoding="utf8", errors="replace")
    return r.stdout + (f"\nFAILED ({r.returncode}): " + r.stderr[-500:] if r.returncode else "")


with ThreadPoolExecutor(5) as ex:
    sc = ex.submit(run, SH / "score.py", *vids.values(), "--cuts"); he = ex.submit(run, SH / "hear.py", *vids.values())
    qa = {d: ex.submit(run, SH / "qa.py", v) for d, v in vids.items()}; cs = {d: ex.submit(run, SH / "cutsheet.py", d, "upload.mp4") for d in dirs}
print(sc.result().strip()); print("\nWHAT A LISTENER HEARS \n" + he.result().strip())
for d in dirs:
    t = qa[d].result(); print(f"\n== {d.name}"); print("\n".join(l for l in t.splitlines() if l.strip() and not l.startswith(("VIDEO", "PICTURE", "AUDIO"))))
    c = cs[d].result(); print("LOOK AT", d / "cuts.jpg", c.strip() if "FAILED" in c else "")
s = [float(x) for x in re.findall(r"([\d.]+)/100", sc.result())]
ok = len(s) == len(dirs) and min(s) >= 80
print("\nSCORE 80 OR MORE:", "passed" if ok else "NOT passed", s); sys.exit(0 if ok else 1)
