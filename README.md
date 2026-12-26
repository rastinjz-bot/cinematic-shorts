# Cinematic Shorts

**A skill for Claude that edits your footage into smooth, cinematic vertical videos.**
Matched cuts, one film look, sound that fits the picture, soft titles. It runs on your own computer with free tools, and your footage is edited locally.

![Every join of the demo film: sun, moon and lamp stay at the same place, so the pictures melt into each other](docs/demo-cuts.jpg)

*The demo film, join by join. The round shape stays where your eye already is, so you never notice the cut.*

## What it does
- Plans a short story and picks shots with you
- Keeps the subject at the same place on screen across cuts
- Matches light and colour, then adds one film look
- Blends voices, music and natural sound, and lowers the music before someone speaks
- Checks the result: a craft score, loudness, cut-off words, black or frozen frames

## Install
**You need** [Python 3.10+](https://www.python.org/downloads/) and [ffmpeg](https://ffmpeg.org/download.html).

**In Claude Code**
```
/plugin marketplace add rastinjz-bot/cinematic-shorts
/plugin install cinematic-shorts@cinematic-shorts
```
**Or by hand:** copy the folder `skills/cinematic-shorts` into `~/.claude/skills/`.

Then install the Python parts (`faster-whisper` is only for the speech checks):
```
pip install numpy scipy pillow faster-whisper
```

## Use it
Just ask Claude, for example:
- "Make a 20-second film from the clips in this folder. It's about my dad's last race."
- "These cuts feel too sudden. Make them smoother."
- "Check this video and tell me what to fix."

## Try it without any footage
The demo draws its own pictures and makes its own sound. Ask Claude to "make the cinematic-shorts demo film", or download this project and run:
```
cd skills/cinematic-shorts/scripts
python demo.py demo-film
python film.py demo-film
```
Open `demo-film/final.mp4`.

## The tools
| Script | Job |
|---|---|
| `film.py` | turns `film.json` into the finished video |
| `strip.py` | shows exact frames with times and a ruler |
| `srccuts.py` | finds cuts already inside a clip |
| `cutsheet.py` | shows every join of your film in one picture |
| `check.py` | runs all checks at once (`score.py`, `qa.py`, `hear.py`) |
| `small.py` | makes a copy under 10 MB |
| `demo.py` | makes the demo film |

## Good to know
- The score is a yardstick for one smooth style, not an official standard. Professional trailers scored 69-76 on it, because they cut hard on purpose.
- Rendering needs memory. If it stops, set `FILM_WORKERS=2`.
- The built-in fonts cover Latin letters only.
- **Only use footage, music and sounds you made or are allowed to use.** This project contains none.

## Licence
Code and text: [MIT](LICENSE). Fonts: Barlow Condensed and Titillium Web, [SIL Open Font License](skills/cinematic-shorts/scripts/fonts/OFL.txt).

This is a community project. It is not made or endorsed by Anthropic.
