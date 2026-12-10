"""numbat_word.py - the NUMBAT wordmark, drawn from code.

60s poster lettering, as the maker's is: one solid bean of flat silkscreen tan, tall and round at the left, lower
toward the right, and the letters are cut out of it: thin bowed slits between the letters, and each letter's counters
as slits, notches and teardrops ending in little curls, all mapped through the bean so the letters swell and shrink
with it. Drawn at 4x, so every build draws the same word.

History (2026-12-10): 0.2.0 had melted bubble letters with drips and a drawing of the numbat digging in a record crate
beside the word. The user asked for "not dripping font but more psychedelic like the original", then to remove the
animal, so the word now stands alone, centred, as the maker's does.
"""
import math

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

S = 4

TAN_HI = (220, 148, 88)       # the silkscreen tan, a breath lighter at the top
TAN_LO = (198, 120, 68)

# ------------------------------------------------------------------------------------------------------------------
# The wordmark: 60s poster lettering (the maker's style), no drips
# ------------------------------------------------------------------------------------------------------------------
# One solid tan shape, a bean: tall and round at the left, lower toward the right, the top edge arched. The letters
# are not drawn, they are cut out of it: thin curved slits part the letters, and each letter's counters are slits,
# notches and teardrops that end in little curls. Every feature is given in the letter's own cell (u across, v down,
# both 0..1) and mapped through the bean, so the letters swell and shrink with it.
LETTERS = [("N", 1.00), ("U", 0.92), ("M", 1.22), ("B", 0.92), ("A", 1.02), ("T", 0.94)]
UNIT_W = 0.78                 # a cell of weight 1, in letter heights
GAP = 0.040                   # the slits between letters, in letter heights
SLIT = 0.058                  # a letter's own slits


def _top(t):
    """The bean's top edge at t (0..1 across the word), in letter heights from the top of the canvas."""
    if t < 0.30:
        return 0.20 * (1 - t / 0.30) ** 2
    return 0.26 * ((t - 0.30) / 0.70) ** 1.5


def _bottom(t):
    return 1.00 - 0.20 * t ** 1.8


def _seps(total):
    """The x positions (letter heights) of each cell's left edge at v, as functions; the last entry is the right end."""
    xs, x = [], 0.0
    for _, w in LETTERS:
        xs.append(x)
        x += w * UNIT_W
    xs.append(x)
    return xs


def render(width, height, seed=61):
    """The finished wordmark as an RGBA image of about (width, height) px."""
    _ = seed
    total = sum(w for _, w in LETTERS) * UNIT_W
    k = height * S / 1.10                                   # px per letter height, at S x
    pad = 0.05
    cw, ch = int((total + 2 * pad) * k), int((1.0 + 2 * pad) * k)
    xs = _seps(total)

    def X(t):
        return (pad + t * total) * k

    def map_uv(cell, u, v):
        """A point of cell `cell` at (u, v) -> canvas px. The separators bow a little, like the maker's."""
        x0, x1 = xs[cell], xs[cell + 1]
        bow0 = 0.0 if cell == 0 else 0.035 * math.sin(math.pi * v) * (1 if cell % 2 else -1)
        bow1 = 0.0 if cell == len(LETTERS) - 1 else 0.035 * math.sin(math.pi * v) * (1 if (cell + 1) % 2 else -1)
        xa, xb = x0 + bow0, x1 + bow1
        x = xa + u * (xb - xa)
        t = x / total
        y = _top(t) + v * (_bottom(t) - _top(t))
        return ((pad + x) * k, (pad + y) * k)

    # the bean
    m = Image.new("L", (cw, ch), 0)
    d = ImageDraw.Draw(m)
    n = 200
    poly = [(X(i / n), (pad + _top(i / n)) * k) for i in range(n + 1)] + \
           [(X(i / n), (pad + _bottom(i / n)) * k) for i in range(n, -1, -1)]
    d.polygon(poly, fill=255)
    # round the ends: the left end a big round, the right end a smaller one
    m = m.filter(ImageFilter.GaussianBlur(k * 0.10)).point(lambda v: 255 if v > 150 else 0)

    def cut(cell, pts, w, curl=None, end_dot=1.0):
        """A slit along pts (u, v), width w (letter heights). curl=(+1/-1, r): at the end the slit turns into a
        little curl of radius r (letter heights) and ends in a dot."""
        P = [map_uv(cell, u, v) for u, v in pts]
        if curl:
            sgn, r = curl
            (ax, ay), (bx, by) = P[-2], P[-1]
            ang = math.atan2(by - ay, bx - ax)
            rr = r * k
            cx_, cy_ = bx + rr * math.cos(ang + sgn * math.pi / 2), by + rr * math.sin(ang + sgn * math.pi / 2)
            a0 = ang - sgn * math.pi / 2
            for j in range(1, 25):
                a = a0 + sgn * j / 24 * math.radians(250)
                rj = rr * (1 - 0.25 * j / 24)
                P.append((cx_ + rj * math.cos(a), cy_ + rj * math.sin(a)))
        d.line(P, fill=0, width=max(1, int(w * k)), joint="curve")
        for (x, y), f in ((P[0], 1.0), (P[-1], end_dot)):
            r = w * k * 0.5 * f
            d.ellipse([x - r, y - r, x + r, y + r], fill=0)

    def drop(cell, u, v, rx, ry, point_up=True):
        """A teardrop counter at (u, v): a round belly and a point (letter heights)."""
        cx_, cy_ = map_uv(cell, u, v)
        pts = []
        for j in range(61):
            a = 2 * math.pi * j / 60
            s_ = math.sin(a)
            yy = -math.cos(a)                               # -1 at the top
            sharp = (1 - yy) / 2 if point_up else (1 + yy) / 2
            pts.append((cx_ + rx * k * s_ * (0.25 + 0.75 * sharp ** 0.6), cy_ + ry * k * yy))
        d.polygon(pts, fill=0)

    d = ImageDraw.Draw(m)
    # the slits between the letters
    for c in range(1, len(LETTERS)):
        pts = [map_uv(c, 0.0, v / 20) for v in range(-2, 23)]
        d.line(pts, fill=0, width=max(1, int(GAP * k)), joint="curve")
    # N: a slit up from the bottom left of the diagonal, a slit down from the top right of it, both curling
    cut(0, [(0.30, 1.10), (0.33, 0.70), (0.38, 0.30)], SLIT, curl=(1, 0.05))
    cut(0, [(0.70, -0.10), (0.67, 0.30), (0.62, 0.70)], SLIT, curl=(1, 0.05))
    # U: one deep slot down from the top, rounded at the bottom
    cut(1, [(0.50, -0.10), (0.50, 0.40), (0.50, 0.66)], SLIT * 2.2, end_dot=1.0)
    # M: a notch down from the top (the V) and two slits up from the bottom
    cut(2, [(0.50, -0.10), (0.50, 0.30), (0.50, 0.52)], SLIT, curl=(1, 0.045))
    cut(2, [(0.29, 1.10), (0.29, 0.70), (0.30, 0.36)], SLIT, curl=(-1, 0.04))
    cut(2, [(0.71, 1.10), (0.71, 0.70), (0.70, 0.36)], SLIT, curl=(1, 0.04))
    # B: two counters, a waist notch in from the right
    drop(2 + 1, 0.47, 0.30, 0.07, 0.12, point_up=False)
    drop(3, 0.47, 0.70, 0.075, 0.13, point_up=True)
    cut(3, [(1.10, 0.50), (0.90, 0.50), (0.78, 0.50)], SLIT * 0.9, curl=(-1, 0.03))
    # A: a pointed counter high up, a slot up from the bottom, the top corners cut away to a point
    drop(4, 0.50, 0.33, 0.075, 0.13, point_up=True)
    cut(4, [(0.50, 1.10), (0.50, 0.85), (0.50, 0.66)], SLIT * 2.0)
    for sgn in (-1, 1):
        u0 = 0.5 + sgn * 0.62
        d.polygon([map_uv(4, u0, -0.15), map_uv(4, 0.5 + sgn * 0.20, -0.15), map_uv(4, 0.5 + sgn * 0.34, 0.0),
                   map_uv(4, 0.5 + sgn * 0.60, 0.42), map_uv(4, u0, 0.55)], fill=0)
    # T: the bar on top, a straight stem under it; under each end of the bar the cell is cut away, the inner
    # corner rounded
    for sgn in (-1, 1):
        ue = 0.5 + sgn * 0.70
        pts = [map_uv(5, ue, 0.50)]
        for j in range(9):                                       # the rounded inner corner
            a_ = j / 8 * math.pi / 2
            pts.append(map_uv(5, 0.5 + sgn * (0.17 + 0.10 * (1 - math.sin(a_))), 0.50 + 0.12 * (1 - math.cos(a_))))
        pts += [map_uv(5, 0.5 + sgn * 0.17, 1.20), map_uv(5, ue, 1.20)]
        d.polygon(pts, fill=0)
    m = m.filter(ImageFilter.GaussianBlur(k * 0.006)).point(lambda v: 255 if v > 127 else 0)

    # flat silkscreen tan, a breath lighter at the top
    yy = np.linspace(0.0, 1.0, ch, dtype=np.float32)[:, None, None]
    hi, lo = np.array(TAN_HI, np.float32), np.array(TAN_LO, np.float32)
    col = np.broadcast_to(hi + (lo - hi) * yy, (ch, cw, 3))
    out = Image.fromarray(np.clip(col, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    out.putalpha(m)
    bb = out.getbbox()
    out = out.crop(bb)
    fw = min(width, int(round(out.size[0] * height / out.size[1])))
    return out.resize((fw, height), Image.LANCZOS)


if __name__ == "__main__":
    import sys
    im = render(470, 96)
    bg = Image.new("RGBA", (im.width + 40, im.height + 40), (100, 18, 28, 255))
    bg.alpha_composite(im, (20, 20))
    bg.save(sys.argv[1] if len(sys.argv) > 1 else "word_test.png")
    print(im.size)
