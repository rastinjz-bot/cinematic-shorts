"""python hear.py <video> [<video> ...] [--lang en]   writes down the words a listener can hear in the finished mix, with times (needs faster-whisper)"""
import subprocess, sys
import numpy as np

a = sys.argv[1:]; lang = None
if "--lang" in a:
    i = a.index("--lang"); lang = a[i + 1]; del a[i:i + 2]
try:
    from faster_whisper import WhisperModel
except ImportError:
    sys.exit("hear.py needs faster-whisper:  pip install faster-whisper")
m = WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=6)
for p in a:
    x = np.frombuffer(subprocess.run(["ffmpeg", "-v", "error", "-i", p, "-ac", "1", "-ar", "16000", "-f", "f32le", "-"], capture_output=True).stdout, np.float32)
    print(p)
    for s in m.transcribe(x, language=lang, condition_on_previous_text=False)[0]:
        print("   %5.1f-%5.1f %s" % (s.start, s.end, s.text.strip()))
