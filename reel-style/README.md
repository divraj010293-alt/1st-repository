# Reel style template

A headline / video window / phrase-caption layout with warm flash transitions,
whoosh sounds, optional full-window B-roll and a Follow end card.

```sh
python3 render.py probiotics-sample.json sample.mp4
```

Needs ffmpeg, Python with numpy and Pillow, and the Inter fonts
(`/usr/share/fonts/opentype/inter`).

## Config

| key | meaning |
|---|---|
| `source`, `words` | video, and JSON list of `{text, start, end}` word timings |
| `start`, `end` | part of the source to use, in seconds |
| `headline` | list of `[text, "white" or "red"]` parts |
| `zoom`, `crop_x`, `crop_y` | framing of the speaker (source scaled to 1080 px wide) |
| `flashes` | transition times, in seconds from `start` |
| `broll` | list of `{file, start, end}` still images shown in the window |
| `handle`, `avatar` | end card name and picture |

Captions alternate between yellow italic and white. B-roll takes still images only.
