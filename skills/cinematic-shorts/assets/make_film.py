"""Film template. Copy it into your film folder, fill it in, then:   python make_film.py   -> writes film.json beside it"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
A, B = "one.mp4", "two.mp4"                                                 # in this folder, in assets/, or a full path

# at = source second, len = seconds on screen, path = [[source second, x, optional y]] of the subject (0..1)
shots = [
    dict(src=A, at=0.0, len=2.0, speed=.8, smooth=True, path=[[0, .5]]),
    dict(src=A, at=5.0, len=2.2, path=[[5, .5], [7, .55]]),                                                  # plain cut: movement carries it
    dict(src=B, at=10.0, len=2.4, speed=.65, smooth=True, path=[[10, .5]], join="dissolve", d=.4),           # same shape, same place
    dict(src=B, at=20.0, len=3.5, speed=.6, smooth=True, path=[[20, .5]], zoom=[1.0, 1.05], join="dissolve", d=.5),  # the quiet end
]
T = [0]
for s in shots:
    T.append(round(T[-1] + s["len"], 3))
END = T[-1]


def voice(src, a, b, at, gain=0, **k): return dict(src=src, at=round(at, 2), gain=gain, **{"from": a, "to": b}, **k)
def cap(text, a, b): return dict(text=text, at=round(a, 2), to=round(b, 2), style="cap")
def text(t, a, b, style, y, **k): return dict(text=t, at=round(a, 2), to=round(b, 2), style=style, y=y, **k)


film = dict(
    music=dict(file="music.mp3", gain=3, fade_in=.3, fade_out=2.2, points=[[0, 0], [T[2], 3], [END, 2]], **{"from": 0}),
    voices=[voice(A, 0.0, 1.5, .3)],                                       # last voice must end before END - .5
    bed=[dict(file="wind.wav", gain=3)],                                   # wind, room tone or street: runs under everything
    hits=[dict(sfx="whoosh.wav", at=T[1] - .1, gain=-7)],
    titles=[
        cap("The words of the voice", .3, 1.8),
        text("PLACE, YEAR", T[1] + .2, T[2] - .1, "title", 1240, size=96),
        text("ONE SMALL LINE", T[3] + .4, END, "sub", 1270),
        text("ONE QUIET QUESTION?", T[3] + .9, END, "ask", 1350),
    ],
    shots=shots,
)
for v in film["voices"]:
    if v["at"] + v["to"] - v["from"] > END - .3: print("!! voice runs past the end:", v)
(HERE / "film.json").write_text(json.dumps(film, indent=1, ensure_ascii=False), encoding="utf8")
print("film.json written, shot starts:", T)
