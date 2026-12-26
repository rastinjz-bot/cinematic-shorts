---
name: cinematic-shorts
description: Edits real footage into smooth, cinematic vertical videos (YouTube Shorts, Reels, TikTok) with matched cuts, one film look, natural sound and soft titles, using ffmpeg and Python on the user's own computer. Use it whenever someone wants to cut clips into a short film, make a trailer, tribute, recap or story Short, make an edit feel smoother or "more cinematic", fix sudden cuts, jumping colours or sound that does not fit, or wants their edit checked or scored, even if they never say "skill" or "cinematic". Not for AI-generated video, long timelines or live streams.
---

# Cinematic Shorts

The goal is a short film that flows: a real voice or a clear idea tells the story, each picture hands the viewer's eye to the next one, the sound never stops, and it ends quietly.

Below, `SK` is this skill's folder. Needs Python 3.10+, `ffmpeg` and `ffprobe` on PATH, and `pip install -r SK/requirements.txt`. To see it work without any footage: `python SK/scripts/demo.py demo-film`, then `python SK/scripts/film.py demo-film --draft`.

## 1. Story first
Ask only what you can't find out: what is the one feeling, who are the people, how long, which clips. Then write the story in one line: *start → turning point → quiet end*. A story someone can retell beats a pile of beautiful shots.

Use footage, music and sounds the user made or is allowed to use. If it belongs to others, say so before building. Being short or adding credit does not make it free to use.

## 2. Find the shots
```
python SK/scripts/srccuts.py clip.mp4                 # finds cuts already inside the clip, once per clip
python SK/scripts/strip.py strip.jpg clip.mp4 .5 40-48  # frames with times, a 0..1 ruler, red bar = cut in the source
```
Open `strip.jpg` and read off, for each shot: the start second, and where the subject is on the ruler. Those become `at` and `path`. Use .15-.3 s steps for fast action. The cut finder misses some cuts, so trust your eyes.

For voices, get exact word times (faster-whisper with `word_timestamps=True`). Start .05 s before the first word and stop after the last sound of the last word.

## 3. Write the film
Copy `SK/assets/make_film.py` into a new film folder, fill it in and run it: it writes `film.json`. Titles, voices and sounds hang on `T[i]`, the start of shot i, so changing one shot moves everything after it. All options: `references/film-json.md`.

What makes it feel smooth (the reasons are in `references/editing-craft.md`; read it when choosing joins or when a cut feels wrong):
- **Every join has a reason.** Same shape at the same place: `dissolve` of .35-.5 s. Clear movement in the same direction: plain cut. If neither is true, pick another shot instead of adding an effect.
- **18-30 s, 8-11 shots of about 2-3 s.** Start on movement, with the voice or main sound in the first half second.
- **Slow the emotion, not the action:** speed .55-.8 with `"smooth": true` on faces; near normal speed on fast things.
- **One background sound runs under everything.** Add an effect only for something the viewer can see.
- **End on a face or a still moment** for 3-4 s, with one small line and at most one quiet question.
- Caption every voice, and keep titles off faces.

## 4. Draft, look, fix
```
python SK/scripts/film.py my-film --draft
python SK/scripts/cutsheet.py my-film draft.mp4       # open cuts.jpg and look at every join
```
Look for a subject half out of frame, blocky smears at a join, one wrong frame, or a title over eyes. `!!` means a shot, with its dissolve overlap, crosses a cut in the source: move `at`, shorten `len` or lower `speed` until it is gone. Looking is the step that makes the film good, so do it after every change.

## 5. Render and check
```
python SK/scripts/film.py my-film                     # one film at a time: rendering needs memory
python SK/scripts/check.py my-film                    # score, loudness, heard words, issues, cut sheet
```
Aim for a score of 80 or more, about -14 LUFS, and every voice line understood to its last word. `film.py my-film --sound` redoes only the sound in seconds.
- Last word missing: the voice runs past the end of the film.
- "Click" inside a radio or phone voice: sharp consonants, add `"lp": 4200` to that voice.
- "Speech pause" is fine when picture and music carry it.
- Out of memory: set `FILM_WORKERS=2`.

The score measures one style. Trailers that cut hard on purpose score 69-76, and blends are not counted as cuts, so never add a dissolve just to win points. Tell the user what was measured and what only they can judge: you did not hear the sound, and taste and story are theirs.

## 6. Hand over
Give the user `upload.mp4` (or `final.mp4` for best quality), with one honest weakness. For places with a 10 MB limit: `python SK/scripts/small.py my-film`. Publish only when the user asks for it.
