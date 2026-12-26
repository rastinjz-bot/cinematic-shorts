# film.json, all options

Files can be full paths, or relative to the film folder, its `assets/` folder, or the folder you run from. Output is always 1080x1920 at 24 fps.

## shots (in order)
| Key | Meaning |
|---|---|
| `src` | video file |
| `at` | second in the source where the shot starts |
| `len` | seconds on screen, cut to cut |
| `speed` | 1 = real time. Without it, clips play at a film-exact speed: 25 and 50 fps look normal (.96), 30 and 60 fps play a little slow (.8). Set `1` when a 30 fps phone clip should keep its real speed. Under .9 add `"smooth": true` for in-between frames |
| `path` | `[[source second, x, y], ...]`: where the subject is in the source, 0..1 (`y` optional). The crop follows it and keeps it in the middle |
| `zoom` | `[1.0, 1.06]` = slow push in. Fixed `[1.3, 1.3]` with `y` crops away an edge |
| `join` | how the shot comes in: `cut` (default), `melt` (very short blend), `dissolve`, `whip`, `push`, `smoke` (next shot appears through the bright parts) |
| `d` | length of the join in seconds. The shot needs that much spare source on each side |
| `dir` | 1 or -1, direction of a whip |
| `ramp` | `{"peak": s, "top": x, "width": s}`: one speed ramp, fast on the approach |
| `nat` | dB for the shot's own sound (try 0, louder 3, quieter -8). Leave out when the source has speech or music |
| `natat`, `lead`, `tail` | take the sound from another second; start it before and end it after the picture (default .35 and .8 s) |
| `bright`, `warm`, `sat` | fix one shot by hand: brightness 0-100 (default 43), warmth (try 3), colour (1 = normal) |

## Sound
| Key | Meaning |
|---|---|
| `music` | `{file, from, gain, fade_in, fade_out, points: [[second, dB], ...]}` |
| `bed` | list of `{file, gain, from, at, to, fade}`: looped background. Keep one running from start to end |
| `voices` | list of `{src, from, to, at, gain, lp}`. Everything else gets softer before a voice starts. `lp` cuts harsh highs, for example 4200 |
| `hits` | list of `{sfx, at, gain, len}`. The loudest moment of the sound lands exactly on `at` |
| `duck_music`, `duck_nat` | how many dB music and natural sound go down under voices (6 and 14) |

The mix is set to -14 LUFS with safe peaks.

## titles
`{text, at, to, style, y, size, fade}`. Styles: `cap` (captions, default), `title`, `sub`, `name`, `ask`. `\n` starts a new line. Good heights: title 1240, sub 1270 or 1355, ask 1350, captions default. The built-in fonts cover Latin letters only: for other scripts, put another font in `scripts/fonts/` and change `STY` in `film.py`.

## Other
`brand`: a small text mark at the top, for example `"MY CHANNEL"` (default none). `end_fade`: sound fade at the end. `snap`: move cuts to the nearest beat within this many seconds, using `music.beats` (a list of beat times).
