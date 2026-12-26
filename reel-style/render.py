"""Render a talking-head video in the headline / window / phrase-caption reel style.

usage: python3 render.py config.json out.mp4
Paths inside the config are relative to the config file.
"""
import json, pathlib, subprocess, sys, tempfile, wave
import numpy as np
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, SR = 1080, 1920, 30, 48000
WIN_Y, WIN_H = 330, 1125          # video window
HEAD_Y, CAP_Y = 262, 1345         # text centres
FLASH = 0.34                      # seconds, warm light-leak transition
END = 2.4                         # follow card
FONTS = pathlib.Path("/usr/share/fonts/opentype/inter")
YELLOW, RED, WHITE = (255, 232, 20), (255, 22, 22), (255, 255, 255)


def font(name, size):
    return ImageFont.truetype(str(FONTS / f"InterDisplay-{name}.otf"), size)


def fitted(text, name, size, max_w=1000):
    f = font(name, size)
    while f.getlength(text) > max_w:
        size -= 2
        f = font(name, size)
    return f


def phrases(words, max_words=4, max_chars=22, max_gap=0.45):
    out, cur = [], []
    for w in words:
        if cur and (len(cur) >= max_words
                    or len(" ".join(x["text"] for x in cur + [w])) > max_chars
                    or w["start"] - cur[-1]["end"] > max_gap
                    or cur[-1]["text"][-1] in ".?!,"):
            out.append(cur)
            cur = []
        cur.append(w)
    if cur:
        out.append(cur)
    res = [{"s": p[0]["start"], "e": p[-1]["end"] + 0.25,
            "t": " ".join(x["text"] for x in p)} for p in out]
    for a, b in zip(res, res[1:]):
        a["e"] = min(a["e"], b["s"])
    return res


def headline(parts):
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    text = "".join(p[0] for p in parts)
    f = fitted(text, "Bold", 68)
    x = (W - f.getlength(text)) / 2
    for t, colour in parts:
        d.text((x, HEAD_Y), t, font=f, fill=RED if colour == "red" else WHITE, anchor="lm")
        x += f.getlength(t)
    return img


def caption(img, text, yellow):
    f = fitted(text, "BoldItalic" if yellow else "Bold", 82 if yellow else 70)
    d = ImageDraw.Draw(img)
    d.text((W / 2 + 4, CAP_Y + 6), text, font=f, fill=(0, 0, 0), anchor="mm",
           stroke_width=4, stroke_fill=(0, 0, 0))
    d.text((W / 2, CAP_Y), text, font=f, fill=YELLOW if yellow else WHITE, anchor="mm",
           stroke_width=2, stroke_fill=(20, 20, 20))


def cover(img, w, h, zoom=1.0):
    k = max(w / img.width, h / img.height) * zoom
    img = img.resize((round(img.width * k), round(img.height * k)), Image.BICUBIC)
    x, y = (img.width - w) // 2, (img.height - h) // 2
    return img.crop((x, y, x + w, y + h))


def flash(frame, p):
    """p runs 0..1 across the transition; peak in the middle."""
    a = float(np.sin(np.pi * p)) * 0.82
    ramp = np.linspace(0, 1, W)[None, :, None]
    leak = np.array([255, 196, 140]) * (1 - ramp) + np.array([255, 150, 90]) * ramp
    out = np.asarray(frame, np.float32)
    out = 255 - (255 - out) * (1 - a * leak / 255)     # screen blend
    return Image.fromarray(out.astype(np.uint8))


def end_card(cfg, base, p):
    y, x = np.mgrid[0:H, 0:W]
    glow = np.clip(1 - np.hypot(x - W / 2, y - H / 2) / 1000, 0, 1)[..., None]
    img = Image.fromarray((glow * np.array([70, 0, 75])).astype(np.uint8))
    d = ImageDraw.Draw(img)
    d.rounded_rectangle((250, 690, 830, 1230), 30, fill=WHITE)
    if cfg.get("avatar"):
        av = cover(Image.open(base / cfg["avatar"]).convert("RGB"), 230, 230)
        mask = Image.new("L", (230, 230), 0)
        ImageDraw.Draw(mask).ellipse((0, 0, 229, 229), fill=255)
        img.paste(av, (425, 740), mask)
    d.text((540, 1040), cfg["handle"], font=fitted(cfg["handle"], "Bold", 54, 520),
           fill=(20, 20, 20), anchor="mm")
    done = p > 0.55
    d.rounded_rectangle((420, 1105, 660, 1180), 38, fill=(230, 25, 80) if done else (236, 236, 236))
    d.text((540, 1143), "Following" if done else "Follow", font=font("Bold", 36),
           fill=WHITE if done else (20, 20, 20), anchor="mm")
    # pointer slides onto the button
    q = min(p / 0.5, 1)
    cx, cy = 700 - 140 * q, 1320 - 165 * q
    d.polygon([(cx, cy), (cx, cy + 58), (cx + 15, cy + 44), (cx + 27, cy + 70),
               (cx + 39, cy + 64), (cx + 27, cy + 40), (cx + 46, cy + 40)],
              fill=WHITE, outline=(0, 0, 0))
    return img


def whooshes(times, total, path):
    """Synthesised transition sound, so no third-party audio is needed."""
    out = np.zeros(int(total * SR) + SR, np.float32)
    n = int(0.45 * SR)
    noise = np.random.default_rng(1).standard_normal(n + 200)
    noise = np.convolve(noise, np.ones(24) / 24, "same")[:n]
    sound = (noise * np.sin(np.linspace(0, np.pi, n)) ** 3 * 0.45).astype(np.float32)
    for t in times:
        i = max(0, int((t - 0.22) * SR))
        out[i:i + n] += sound[: len(out) - i]
    with wave.open(str(path), "wb") as f:
        f.setnchannels(1); f.setsampwidth(2); f.setframerate(SR)
        f.writeframes((np.clip(out, -1, 1) * 32767).astype(np.int16).tobytes())


def main(cfg_path, out_path):
    base = pathlib.Path(cfg_path).resolve().parent
    cfg = json.loads(pathlib.Path(cfg_path).read_text())
    src, t0, t1 = str(base / cfg["source"]), cfg.get("start", 0), cfg["end"]
    body, total = t1 - t0, t1 - t0 + END
    voice = cfg.get("voice_filter", "anull")
    if "captions" in cfg:       # ready-made phrases: {"captions": [{start, end, words: [{w}]}]}
        caps = [{"s": c["start"] - t0, "e": c["end"] - t0, "t": " ".join(w["w"] for w in c["words"])}
                for c in json.loads((base / cfg["captions"]).read_text())["captions"]]
    else:
        words = json.loads((base / cfg["words"]).read_text())
        words = [dict(w, start=w["start"] - t0, end=w["end"] - t0)
                 for w in words if t0 <= w["start"] and w["end"] <= t1 + 0.05]
        caps = phrases(words)
    broll = [dict(b, img=Image.open(base / b["file"]).convert("RGB")) if "file" in b else b
             for b in cfg.get("broll", [])]
    cuts = sorted({c for b in broll for c in (b["start"], b["end"])} | set(cfg.get("flashes", [])))
    cuts = [c for c in cuts if 0 < c < body] + [body]
    head = headline(cfg["headline"])
    # soft shade at the bottom of the window keeps captions readable
    shade = Image.new("RGBA", (W, 300), (0, 0, 0, 0))
    shade.putalpha(Image.linear_gradient("L").resize((W, 300)).point(lambda v: int(v * 0.6)))

    with tempfile.TemporaryDirectory() as tmp:
        sfx = pathlib.Path(tmp) / "sfx.wav"
        whooshes(cuts, total, sfx)
        dec = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-ss", str(t0), "-t", str(body), "-i", src,
             "-vf", f"fps={FPS},scale={W}:-2", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
            stdout=subprocess.PIPE)
        probe = subprocess.check_output(
            ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
             "stream=width,height:stream_side_data=rotation", "-of", "json", src])
        s = json.loads(probe)["streams"][0]
        sw, sh = s["width"], s["height"]
        if abs(int((s.get("side_data_list") or [{}])[0].get("rotation", 0))) == 90:
            sw, sh = sh, sw
        fh = 2 * round(sh * W / sw / 2)
        enc = subprocess.Popen(
            ["ffmpeg", "-v", "error", "-y", "-f", "rawvideo", "-pix_fmt", "rgb24",
             "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
             "-ss", str(t0), "-t", str(body), "-i", src, "-i", str(sfx),
             "-filter_complex",
             f"[1:a]{voice},apad,atrim=0:{total}[v];[v][2:a]amix=inputs=2:duration=first:normalize=0,"
             f"loudnorm=I=-14:TP=-1.5[a]",
             "-map", "0:v", "-map", "[a]", "-c:v", "libx264", "-crf", "20", "-pix_fmt", "yuv420p",
             "-c:a", "aac", "-b:a", "160k", "-ar", str(SR), "-t", str(total),
             "-movflags", "+faststart", out_path],
            stdin=subprocess.PIPE)
        last = None
        for n in range(round(total * FPS)):
            t = n / FPS
            if t < body:
                raw = dec.stdout.read(W * fh * 3)
                if len(raw) == W * fh * 3:
                    last = Image.frombytes("RGB", (W, fh), raw)
                frame = head.convert("RGB")
                b = next((b for b in broll if b["start"] <= t < b["end"]), None)
                if b and "frames" in b:
                    # transparent PNG sequence, one per source frame (f_00000.png ...), laid on white
                    seq = base / b["frames"]
                    path = seq / f"f_{round((t0 + t) * FPS):05d}.png"
                    if not path.exists():     # hold the last frame if the sequence is a frame short
                        path = max(seq.glob("f_*.png"))
                    ov = Image.open(path).convert("RGBA")
                    x, y = b.get("crop", [0, 0])
                    win = Image.new("RGBA", (W, WIN_H), "white")
                    win.alpha_composite(ov.crop((x, y, x + W, y + WIN_H)))
                elif b:
                    p = (t - b["start"]) / (b["end"] - b["start"])
                    win = cover(b["img"], W, WIN_H, 1 + 0.12 * p)
                else:
                    # zoom > 1 punches in; crop_x / crop_y = top-left of the window in the
                    # source after scaling it to 1080 px wide
                    z = cfg.get("zoom", 1.0)
                    cw, ch = round(W / z), round(WIN_H / z)
                    x = max(0, min(cfg.get("crop_x", (W - cw) // 2), W - cw))
                    y = max(0, min(cfg.get("crop_y", (fh - ch) // 2), fh - ch))
                    win = last.crop((x, y, x + cw, y + ch)).resize((W, WIN_H), Image.BICUBIC)
                win = win.convert("RGBA")
                win.alpha_composite(shade, (0, WIN_H - 300))
                frame.paste(win.convert("RGB"), (0, WIN_Y))
                for i, c in enumerate(caps):
                    if c["s"] <= t < c["e"]:
                        caption(frame, c["t"], i % 2 == 0)
                        break
            else:
                frame = end_card(cfg, base, (t - body) / END)
            for c in cuts:
                if abs(t - c) < FLASH / 2:
                    frame = flash(frame, (t - c) / FLASH + 0.5)
                    break
            enc.stdin.write(frame.tobytes())
        enc.stdin.close()
        dec.kill()
        if enc.wait():
            sys.exit("ffmpeg encode failed")


if __name__ == "__main__":
    main(*sys.argv[1:3])
