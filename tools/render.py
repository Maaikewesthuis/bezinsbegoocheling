#!/usr/bin/env python3
"""Zet een gedicht in de (be)Zinsbegoocheling-huisstijl en schrijft JPEG-pagina's (1080x1350).

Gebruik:
  python3 render.py gedicht.json uitvoermap/

gedicht.json:
  {
    "slug": "precies-wat-je-nodig-hebt",
    "titel": "Precies wat je nodig hebt",
    "gedicht": "regel\nregel\n\nvolgende strofe",
    "titelpagina": false
  }

- titelpagina=false: titel + gedicht op pagina 1; past het niet, dan loopt het door op pagina 2.
- Past het op twee pagina's, dan valt de paginabreuk op de witregel die de tekst het gelijkmatigst verdeelt.
- Bij een carrousel staat op elke pagina behalve de laatste rechtsonder een kleine pijl (swipe-aanwijzing).
- titelpagina=true: pagina 1 = alleen de titel, pagina 2 (en verder) = het gedicht zonder titel.
Drukt de bestandsnamen af, één per regel.
"""
import json
import os
import sys

from PIL import Image, ImageDraw, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FONT_REG = os.path.join(HERE, "fonts", "LibreCaslonText.ttf")
FONT_ITA = os.path.join(HERE, "fonts", "LibreCaslonText-Italic.ttf")

W, H = 1080, 1350
PAPER = (0xF5, 0xF1, 0xE8)
INK = (0x1C, 0x1B, 0x19)
SIGN = (0x6B, 0x65, 0x5C)

LEFT, RIGHT = 110, 80
TOP = 260
TEXT_W = W - LEFT - RIGHT
BODY_SIZE, BODY_LH = 38, 58
TITLE_SIZE, TITLE_GAP = 42, 56
SIGN_SIZE, SIGN_BOTTOM = 27, 90
BOTTOM_LIMIT = H - 200  # tekst mag niet lager dan dit
SIGNATURE = "(be)Zinsbegoocheling"
ARROW, ARROW_SIZE = "→", 44


def font(path, size):
    return ImageFont.truetype(path, size)


def new_page():
    img = Image.new("RGB", (W, H), PAPER)
    return img, ImageDraw.Draw(img)


def draw_signature(d):
    f = font(FONT_ITA, SIGN_SIZE)
    tw = d.textlength(SIGNATURE, font=f)
    asc, desc = f.getmetrics()
    y = H - SIGN_BOTTOM - (asc + desc)
    d.text(((W - tw) / 2, y), SIGNATURE, font=f, fill=SIGN)


def draw_arrow(d):
    """Swipe-aanwijzing: pijl rechtsonder, verticaal in lijn met de handtekening."""
    f = font(FONT_REG, ARROW_SIZE)
    x0, y0, x1, y1 = d.textbbox((0, 0), ARROW, font=f)
    asc, desc = font(FONT_ITA, SIGN_SIZE).getmetrics()
    cy = H - SIGN_BOTTOM - (asc + desc) / 2
    d.text((W - RIGHT - x1, cy - (y0 + y1) / 2), ARROW, font=f, fill=SIGN)


def wrap(d, line, f):
    """Breek een te lange regel af; vervolgregels springen in."""
    if d.textlength(line, font=f) <= TEXT_W:
        return [line]
    words, out, cur = line.split(" "), [], ""
    indent = "    "
    for w in words:
        trial = (cur + " " + w).strip() if cur else w
        limit = TEXT_W if not out else TEXT_W - d.textlength(indent, font=f)
        if d.textlength(trial, font=f) <= limit or not cur:
            cur = trial
        else:
            out.append(cur)
            cur = w
    out.append(cur)
    return [out[0]] + [indent + x for x in out[1:]]


def layout_body(d, text):
    """Geeft een lijst van regels; None = witregel tussen strofen."""
    f = font(FONT_REG, BODY_SIZE)
    rows = []
    for raw in text.replace("\r\n", "\n").split("\n"):
        raw = raw.rstrip()
        if not raw:
            if rows and rows[-1] is not None:
                rows.append(None)
            continue
        rows.extend(wrap(d, raw, f))
    while rows and rows[-1] is None:
        rows.pop()
    return rows


def paginate(rows, first_top):
    """Verdeelt regels over pagina's; breekt bij voorkeur op een witregel."""
    pages, cur, y, top = [], [], first_top, first_top
    for i, r in enumerate(rows):
        if y + BODY_LH > BOTTOM_LIMIT and cur:
            # zoek laatste witregel om netjes te breken
            cut = max((j for j, x in enumerate(cur) if x is None), default=None)
            if cut is not None and cut > 0:
                rest = cur[cut + 1:]
                pages.append((top, cur[:cut]))
                cur = rest
            else:
                pages.append((top, cur))
                cur = []
            top = TOP
            y = top + len(cur) * BODY_LH
        if r is None and not cur:
            continue
        cur.append(r)
        y += BODY_LH
    if cur:
        pages.append((top, cur))
    return pages


def balance(rows, first_top):
    """Verdeelt over twee pagina's op de witregel met de gelijkste verdeling; None als dat niet past."""
    best = None
    for cut in (j for j, x in enumerate(rows) if x is None):
        a, b = rows[:cut], rows[cut + 1:]
        end_a, end_b = first_top + len(a) * BODY_LH, TOP + len(b) * BODY_LH
        if max(end_a, end_b) > BOTTOM_LIMIT:
            continue
        diff = abs(end_a - end_b)
        if best is None or diff < best[0]:
            best = (diff, [(first_top, a), (TOP, b)])
    return best[1] if best else None


def draw_rows(d, top, rows):
    f = font(FONT_REG, BODY_SIZE)
    asc, desc = f.getmetrics()
    y = top
    for r in rows:
        if r is not None:
            # centreer de glyphs verticaal in de regelhoogte (zoals CSS line-height)
            d.text((LEFT, y + (BODY_LH - (asc + desc)) / 2), r, font=f, fill=INK)
        y += BODY_LH


def render(poem, outdir):
    os.makedirs(outdir, exist_ok=True)
    slug = poem["slug"]
    title = poem.get("titel", "").strip()
    titlepage = bool(poem.get("titelpagina"))
    files = []

    probe = ImageDraw.Draw(Image.new("RGB", (10, 10)))
    rows = layout_body(probe, poem["gedicht"])

    pages_imgs = []
    if titlepage:
        img, d = new_page()
        f = font(FONT_ITA, 76)
        tw = d.textlength(title, font=f)
        d.text(((W - tw) / 2, 560), title, font=f, fill=INK)
        draw_signature(d)
        pages_imgs.append(img)
        for top, chunk in paginate(rows, TOP):
            img, d = new_page()
            draw_rows(d, top, chunk)
            draw_signature(d)
            pages_imgs.append(img)
    else:
        tf = font(FONT_ITA, TITLE_SIZE)
        title_h = int(TITLE_SIZE * 1.3)
        body_top = TOP + (title_h + TITLE_GAP if title else 0)
        pages = paginate(rows, body_top)
        if len(pages) == 2:
            pages = balance(rows, body_top) or pages
        for n, (top, chunk) in enumerate(pages):
            img, d = new_page()
            if n == 0 and title:
                asc, desc = tf.getmetrics()
                d.text((LEFT, TOP + (title_h - (asc + desc)) / 2), title, font=tf, fill=INK)
            draw_rows(d, top, chunk)
            draw_signature(d)
            pages_imgs.append(img)

    for img in pages_imgs[:-1]:
        draw_arrow(ImageDraw.Draw(img))
    for i, img in enumerate(pages_imgs, 1):
        name = f"{slug}-{i}.jpg"
        path = os.path.join(outdir, name)
        img.save(path, "JPEG", quality=92, optimize=True, progressive=False)
        files.append(path)
    return files


if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(__doc__)
        sys.exit(1)
    with open(sys.argv[1], encoding="utf-8") as fh:
        data = json.load(fh)
    for p in render(data, sys.argv[2]):
        print(p)
