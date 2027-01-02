"""Original two-ended playing-card artwork and a stitched felt playmat."""

from functools import lru_cache

import numpy as np
from PIL import Image, ImageDraw, ImageFont

PAPER = (255, 252, 238)
RED = (194, 16, 44)
BLACK = (12, 22, 40)
GOLD = (195, 152, 83)
NAVY = (32, 62, 106)
W, H = 500, 700
FELT_H = 1350


def suit(draw, name, x, y, size, ink, flip=False):
    """Map a unit pip onto the printed face, with its point or stem towards the centre."""

    def point(a, b):
        return x + a * size, y + (-b if flip else b) * size

    def disc(a, b, r):
        u, v = point(a, b)
        radius = size * r
        draw.ellipse((u - radius, v - radius, u + radius, v + radius), fill=ink)

    def polygon(points):
        draw.polygon([point(u, v) for u, v in points], fill=ink)

    if name == "diamonds":
        polygon([(0, -1), (0.74, 0), (0, 1), (-0.74, 0)])
        return
    if name != "hearts":
        polygon([(0, -0.35), (-0.13, 0.62), (-0.39, 0.94), (0.39, 0.94), (0.13, 0.62)])
    if name == "clubs":
        disc(0, -0.52, 0.47)
        disc(-0.48, 0.1, 0.46)
        disc(0.48, 0.1, 0.46)
    else:
        t = np.linspace(0, 2 * np.pi, 120)
        u = 0.95 * np.sin(t) ** 3
        v = -(13 * np.cos(t) - 5 * np.cos(2 * t) - 2 * np.cos(3 * t) - np.cos(4 * t)) / 15 - 0.14
        polygon(zip(u, v if name == "hearts" else -0.83 * v - 0.15, strict=True))


@lru_cache(None)
def face(rank, name):
    im = Image.new("RGB", (W, H), PAPER)
    draw = ImageDraw.Draw(im)
    ink = RED if name in ("hearts", "diamonds") else BLACK
    draw.rounded_rectangle((6, 6, W - 7, H - 7), 23, outline=(204, 184, 146), width=3)
    # Four indices keep the inward faces readable behind a neighbouring A-frame.
    index = Image.new("RGB", (86, 166), PAPER)
    letter = ImageDraw.Draw(index)
    letter.text((43, 47), rank, font=ImageFont.load_default(size=102), fill=ink, anchor="mm", stroke_width=1)
    suit(letter, name, 43, 127, 32, ink)
    for x in (15, W - 101):
        im.paste(index, (x, 20))
        im.paste(index.transpose(Image.Transpose.ROTATE_180), (x, H - 186))

    n = int(rank)
    if n < 4:
        rows = [(250, y) for y in (110, 590)]
    else:
        ys = (110, 590) if n < 6 else (110, 350, 590) if n < 9 else (90, 260, 440, 610)
        rows = [(x, y) for y in ys for x in (154, 346)]
    if n in (3, 5, 9):
        rows.append((250, 350))
    if n in (7, 8):
        rows.append((250, 230))
    if n == 8:
        rows.append((250, 470))
    assert len(rows) == n
    for x, y in rows:
        suit(draw, name, x, y, 54 if n < 4 else 49, ink, y > H / 2)
    return im


def rosette(draw, x, y, radius, petals, ink):
    t = np.linspace(0, 2 * np.pi, 501)
    for delta in np.linspace(0, 2 * np.pi, 8, endpoint=False):
        r = radius * (0.78 + 0.22 * np.cos(petals * t + delta))
        draw.line(list(zip(x + r * np.cos(t), y + r * np.sin(t), strict=True)), fill=ink, width=2)


@lru_cache(None)
def back():
    im = Image.new("RGB", (W, H), PAPER)
    draw = ImageDraw.Draw(im)
    draw.rounded_rectangle((18, 18, 481, 681), 18, fill=NAVY, outline=GOLD, width=4)
    draw.rounded_rectangle((30, 30, 469, 669), 12, outline=PAPER, width=3)
    for y in range(54, 650, 28):
        for x in range(54, 460, 28):
            draw.polygon(
                [(x, y - 12), (x + 12, y), (x, y + 12), (x - 12, y)], outline=(144, 175, 202), width=2
            )
    for y in (203, 497):
        draw.ellipse((115, y - 135, 385, y + 135), fill=NAVY, outline=GOLD, width=4)
        rosette(draw, 250, y, 124, 12, PAPER)
        suit(draw, "spades", 250, y, 49, GOLD, flip=y > 350)
    return im


@lru_cache(None)
def card_texture(rank, name):
    atlas = Image.new("RGB", (W * 2, H + 64), PAPER)
    atlas.paste(face(rank, name))
    atlas.paste(back(), (W, 0))
    return atlas


@lru_cache(None)
def chip_texture(ink):
    """Print the disc face and carry the contrasting edge spots around the rim."""
    im = Image.new("RGB", (384, 384), ink)
    d = ImageDraw.Draw(im)
    for a in range(0, 360, 45):
        d.pieslice((-8, -8, 392, 392), a - 8, a + 8, fill=PAPER)
        d.pieslice((-8, -8, 392, 392), a - 1, a + 1, fill=GOLD)
    for margin, color in ((35, ink), (53, PAPER), (58, ink), (75, GOLD), (82, PAPER)):
        d.ellipse((margin, margin, 384 - margin, 384 - margin), fill=color)
    rosette(d, 192, 192, 88, 10, ink)
    d.ellipse((157, 157, 227, 227), outline=GOLD, width=9)
    return im


@lru_cache(None)
def felt():
    rng = np.random.default_rng(147)
    w, h = 1920, FELT_H
    y, x = np.ogrid[:h, :w]
    dist = ((x - w / 2) / w) ** 2 + ((y - h / 2) / h) ** 2
    thread = 1.8 * np.sin((x + 2 * y) * 2.1)
    noise = rng.normal(0, 5.5, (h, w)) + thread
    color = np.array([28, 101, 88]) * (1.03 - 0.53 * dist[..., None]) + noise[..., None]
    im = Image.fromarray(np.uint8(np.clip(color, 0, 255)))
    d = ImageDraw.Draw(im)
    for margin, line, ink in [(9, 9, (9, 57, 53)), (15, 3, (79, 128, 106)), (55, 4, GOLD), (66, 2, GOLD)]:
        d.rounded_rectangle((margin, margin, w - margin - 1, h - margin - 1), 70, outline=ink, width=line)
    for i in range(65, w - 65, 13):
        for yy in (25, h - 26):
            d.line((i, yy, i + 7, yy), fill=(114, 148, 119), width=2)
    for i in range(65, h - 65, 13):
        for xx in (25, w - 26):
            d.line((xx, i, xx, i + 7), fill=(114, 148, 119), width=2)
    for xx in (w // 3, 2 * w // 3):
        rosette(d, xx, 126, 37, 10, GOLD)
        suit(d, "diamonds", xx, 126, 16, GOLD)
        for sign in (-1, 1):
            d.line((xx + sign * 50, 126, xx + sign * 166, 126), fill=GOLD, width=3)
    for xx, yy, name in (
        (123, 123, "hearts"),
        (w - 123, 123, "clubs"),
        (123, h - 123, "spades"),
        (w - 123, h - 123, "diamonds"),
    ):
        rosette(d, xx, yy, 48, 8, (154, 146, 91))
        suit(d, name, xx, yy, 21, GOLD, flip=yy < h / 2)
    atlas = Image.new("RGB", (w, h + 32), (14, 45, 43))
    atlas.paste(im)
    rim = ImageDraw.Draw(atlas)
    rim.rectangle((0, h, w, h + 6), fill=(21, 74, 65))
    rim.line((0, h + 7, w, h + 7), fill=GOLD, width=2)
    rim.rectangle((0, h + 26, w, h + 31), fill=(11, 25, 27))
    for x in range(0, w, 13):
        rim.line((x, h + 17, x + 7, h + 17), fill=(89, 125, 104), width=2)
    return atlas
