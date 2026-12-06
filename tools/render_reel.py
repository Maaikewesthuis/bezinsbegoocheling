#!/usr/bin/env python3
"""Maakt een Reel (MP4, 1080x1920, 9:16) van een gedicht in de (be)Zinsbegoocheling-huisstijl.

De titel verschijnt eerst, daarna komt het gedicht regel voor regel tevoorschijn.
Geen muziek: een stille audiotrack, zodat Instagram de video zeker accepteert.

Gebruik:
  python3 render_reel.py gedicht.json uitvoermap/
(zelfde JSON als render.py; 'titelpagina' wordt hier genegeerd)
Drukt het pad van de MP4 af.
"""
import json
import os
import subprocess
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_REG = os.path.join(HERE, "fonts", "LibreCaslonText.ttf")
FONT_ITA = os.path.join(HERE, "fonts", "LibreCaslonText-Italic.ttf")

W, H, FPS = 1080, 1920, 30
PAPER = (0xF5, 0xF1, 0xE8)
INK = (0x1C, 0x1B, 0x19)
SIGN = (0x6B, 0x65, 0x5C)
LEFT, RIGHT = 120, 120
TEXT_W = W - LEFT - RIGHT
BODY, BODY_LH = 46, 70
TITLE, TITLE_GAP = 54, 70
SAFE_TOP, SAFE_BOTTOM = 330, 1420  # buiten de knoppen en het onderschrift van Instagram
SIGN_Y = 1480
SIGNATURE = "(be)Zinsbegoocheling"

T_TITLE_IN, T_TITLE_HOLD = 0.8, 1.0
T_LINE_IN, T_LINE_HOLD, T_STANZA = 0.6, 1.1, 0.5
T_END = 3.5


def ease(x):
    x = max(0.0, min(1.0, x))
    return x * x * (3 - 2 * x)


def blend(c, a):
    return tuple(int(PAPER[i] + (c[i] - PAPER[i]) * a) for i in range(3))


def wrap(d, line, f):
    if d.textlength(line, font=f) <= TEXT_W:
        return [line]
    out, cur = [], ""
    for w in line.split(" "):
        t = (cur + " " + w).strip()
        if d.textlength(t, font=f) <= TEXT_W - (0 if not out else 60) or not cur:
            cur = t
        else:
            out.append(cur)
            cur = w
    out.append(cur)
    return [out[0]] + ["    " + x for x in out[1:]]


def build(poem):
    fb, ft, fs = (ImageFont.truetype(FONT_REG, BODY), ImageFont.truetype(FONT_ITA, TITLE),
                  ImageFont.truetype(FONT_ITA, 32))
    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = []
    for raw in poem["gedicht"].replace("\r\n", "\n").split("\n"):
        raw = raw.rstrip()
        if not raw:
            if rows and rows[-1] is not None:
                rows.append(None)
            continue
        rows.extend(wrap(probe, raw, fb))
    while rows and rows[-1] is None:
        rows.pop()

    title = poem.get("titel", "").strip()
    block_h = (int(TITLE * 1.3) + TITLE_GAP if title else 0) + len(rows) * BODY_LH
    if block_h > SAFE_BOTTOM - SAFE_TOP:
        raise SystemExit("Gedicht te lang voor één Reel; kort in of gebruik een carrousel.")
    top = SAFE_TOP + (SAFE_BOTTOM - SAFE_TOP - block_h) // 2

    items, t = [], 0.0  # (tekst, font, x, y, kleur, starttijd, duur)
    y = top
    if title:
        # titel staat er vanaf het eerste beeld: dat beeld is ook de omslag van de Reel
        items.append((title, ft, LEFT, y, INK, -1.0, 0.01))
        t += T_TITLE_HOLD
        y += int(TITLE * 1.3) + TITLE_GAP
    asc, desc = fb.getmetrics()
    for r in rows:
        if r is None:
            t += T_STANZA
        else:
            items.append((r, fb, LEFT, y + (BODY_LH - asc - desc) / 2, INK, t, T_LINE_IN))
            t += T_LINE_IN + T_LINE_HOLD
        y += BODY_LH
    sw = probe.textlength(SIGNATURE, font=fs)
    items.append((SIGNATURE, fs, (W - sw) / 2, SIGN_Y, SIGN, -1.0, 0.01))
    return items, t + T_END


def render(poem, outdir):
    os.makedirs(outdir, exist_ok=True)
    items, total = build(poem)
    out = os.path.join(outdir, f"{poem['slug']}-reel.mp4")
    cmd = ["ffmpeg", "-y", "-loglevel", "error",
           "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
           "-f", "lavfi", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
           "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
           "-maxrate", "4M", "-bufsize", "8M", "-pix_fmt", "yuv420p", "-profile:v", "high",
           "-c:a", "aac", "-b:a", "128k", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for n in range(int(total * FPS)):
        now = n / FPS
        img = Image.new("RGB", (W, H), PAPER)
        d = ImageDraw.Draw(img)
        for text, f, x, y, col, start, dur in items:
            a = ease((now - start) / dur)
            if a > 0:
                d.text((x, y), text, font=f, fill=blend(col, a))
        p.stdin.write(img.tobytes())
    p.stdin.close()
    if p.wait() != 0:
        raise SystemExit("ffmpeg faalde")
    return out


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as fh:
        print(render(json.load(fh), sys.argv[2]))
