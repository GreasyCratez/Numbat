"""Numbat's PEDAL / HIDDEN page as a stomp3d scene (0.3.0): the artwork and the hardware, in the flat page's own order.
The oxblood pedal and its hidden-options panel lie side by side on the desk. make_skin.py --scene exports it,
tools/stomp3d/bake.py bakes it into tools/chassis/. MIT, (c) 2026 GreasyCratez.
"""
import math
import os
import sys

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
sys.path.insert(0, os.path.join(HERE, "stomp3d"))
import stomp3d  # noqa: E402
import gc_mark  # noqa: E402
import numbat_word  # noqa: E402
import skin  # noqa: E402

SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")
K = stomp3d.K

FACE = (12, 6, 612, 616)
HID = (658, 6, 612, 616)
COLS = [128, 318, 508]
HCOLS = [762, 965, 1168]
KNOB = 74
K1Y, K2Y = 58, 194
NAME_DY, WIN_DY = 46, 69                 # printed name / value window centres below a knob's centre
WIN_W, WIN_H = 98, 24
TOG_Y, HTOG_Y = 308, 326                 # face / hidden toggles
BOX = (227, 145.5, 588, 371)             # the shape box
TITLE_Y = 325                            # between the two nuts, clear of the bats and the DEPTH window
SPLIT = COLS[1] + 95                     # the gap between "Stripe" and "Shape": Q-Link columns B and C meet here
WORD_Y, WORD_W, WORD_H = 429, 500, 90
SUB_DX, SUB_Y = 78, 478
LED_Y, CAP_Y, FS_Y, FS = 509, 531, 581, 66
LED_TOP = 491                            # the LEDs' glow stays under this line (the Q-Link frame's top)
PRE_Y = 554
HLEG_Y = 367                             # the lit words under the hidden toggles
SAVE_Y, SAVE = 512, 88
SCOPE = (848, 426, 1082, 562)

OX, OX_LO = (100, 5, 11), (64, 2, 6)
INK = (240, 226, 208)                    # the cream silkscreen
TAN = (214, 158, 100)                    # the tan accent: shape box, titles, mark
NOTE = (226, 192, 160)                   # range words round the hidden knobs
HID_C, HID_LO = (62, 27, 34), (38, 15, 21)
DARK = (36, 10, 12)
LIT, LIT_INK = (236, 172, 106), (44, 14, 16)   # a chosen word
RED = (206, 44, 50)

HID_NAMES = (("RAMP", "TONE", "STAGES"), ("EXPRESSION", "CENTRE", "EXP PEDAL"), ("SPREAD", "CLOCK DIV", "MPC SYNC"))
HID_ENDS = {"RAMP": ("SLOW", "FAST"), "TONE": ("OPEN", "DARK"), "EXPRESSION": ("HEEL", "TOE"), "CENTRE": ("LOW", "HIGH"),
            "SPREAD": ("MONO", "WIDE"), "CLOCK DIV": ("WHOLE", "16TH")}


def wave_icon(pr, cx, cy, w, h, kind, rising, col, width=1.9):
    """Half a wave cycle: a sine S-curve, a ramp or a step, rising (shape A) or falling (shape B)."""
    pts = []
    for k in range(41):
        u = k / 40
        v = u if kind == "tri" else (1 - math.cos(math.pi * u)) / 2
        pts.append((cx - w / 2 + w * u, cy + h / 2 - h * (v if rising else 1 - v)))
    if kind == "square":
        y0, y1 = (cy + h / 2, cy - h / 2) if rising else (cy - h / 2, cy + h / 2)
        pts = [(cx - w / 2, y0), (cx, y0), (cx, y1), (cx + w / 2, y1)]
    pr.d.line(pts, fill=col, width=width)
    pr.note("%s icon" % kind, (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), None, col)


def slanted(pr, x, y, s, size, col, right=False, shear=.22, track=.4):
    """Script-ish italic: Montserrat ExtraBold, sheared. x = its right end or its left end."""
    f = ImageFont.truetype(MONT, int(size * K))
    f.set_variation_by_name("ExtraBold")
    ws = [f.getlength(c) / K for c in s]
    w, h = sum(ws) + track * (len(s) - 1), size * 1.6
    im = Image.new("RGBA", (int((w + 24) * K), int(h * K)), tuple(col[:3]) + (0,))
    d, u = ImageDraw.Draw(im), 12.0
    for c, cw in zip(s, ws):
        d.text((u * K, h * K / 2 + size * K * .35), c, font=f, fill=tuple(col[:3]) + (255,), anchor="ls")
        u += cw + track
    im = im.transform(im.size, Image.AFFINE, (1, shear, -shear * im.height / 2, 0, 1, 0), resample=Image.BICUBIC)
    x0 = x - w if right else x
    pr.paste(im, x0 - 12, y - h / 2)
    pr.note(s, (x0, y - size * .36, x0 + w, y + size * .36), size, col)


def wordmark(pr):
    """NUMBAT cut from one tan bean (numbat_word.py), laid on thick: a dark bed under it, metal-warm ink, raised edges."""
    wm = numbat_word.render(WORD_W * K, WORD_H * K)
    wm = Image.merge("RGBA", [c.point(lambda v, k=k: int(v * k)) for c, k in zip(wm.split(), (.90, .86, .84, 1))])   # the studio light lifts it back
    x, y = (COLS[1] - 3) - wm.width / K / 2, WORD_Y - WORD_H / 2
    m = Image.new("L", pr.im.size, 0)
    m.paste(wm.getchannel("A"), (int(x * K), int(y * K)))
    with pr.layer(opacity=.55, blur=1.6) as d:
        d.im.paste((34, 3, 8, 255), (int(1.0 * K), int(2.2 * K)), m)
    pr.paste(wm, x, y)
    # a lighter upper edge and a deeper lower edge inside every letter: the ink's own thickness
    soft = m.filter(ImageFilter.GaussianBlur(1.1 * K))
    up = ImageChops.multiply(ImageChops.subtract(m, ImageChops.offset(soft, 0, int(1.3 * K))), m)
    dn = ImageChops.multiply(ImageChops.subtract(m, ImageChops.offset(soft, 0, -int(1.3 * K))), m)
    with pr.layer(opacity=.75, mask=up) as d:
        d.rectangle([x, y, x + wm.width / K, y + WORD_H], fill=(255, 214, 160, 255))
    with pr.layer(opacity=.60, mask=dn) as d:
        d.rectangle([x, y, x + wm.width / K, y + WORD_H], fill=(120, 58, 26, 255))
    pr.raise_mask(m, 90, 1.6)
    pr.note("NUM(bat)", (x + 2, y + 18, 306, y + WORD_H - 2), None, TAN)          # the bean's lower edge rises to the right
    pr.note("(num)BAT", (306, y + 18, x + wm.width / K - 2, y + WORD_H - 5), None, TAN)


def scope(pr, sc):
    """The one-cycle picture: the rise and fall of the sweep for typical toggle settings, on a sunk glass screen."""
    x0, y0, x1, y1 = SCOPE
    d = pr.d
    d.rounded_rectangle([x0 - 3, y0 - 3, x1 + 3, y1 + 3], radius=10, fill=(15, 6, 9))
    with pr.layer(opacity=.5, blur=14) as g:
        g.ellipse([x0 + 40, y0 + 34, x1 - 40, y1 + 6], fill=(84, 22, 26, 255))
    with pr.layer(opacity=.17) as g:
        for k in range(1, 6):
            gx = x0 + (x1 - x0) * k / 6
            g.line([(gx, y0 + 5), (gx, y1 - 5)], fill=TAN + (255,), width=.8)
        for k in range(1, 4):
            gy = y0 + (y1 - y0) * k / 4
            g.line([(x0 + 5, gy), (x1 - 5, gy)], fill=TAN + (255,), width=.8)
    gx0, gx1, ytop, ybot, split = x0 + 16, x1 - 14, y0 + 30, y1 - 27, .38

    def curve(a, b, n=160):
        f = lambda s, q: 1.0 if s == "square" else (q if s == "tri" else (1 - math.cos(math.pi * q)) / 2)  # noqa: E731
        return [(gx0 + (gx1 - gx0) * k / n, ybot - (ybot - ytop) * (f(a, k / n / split) if k / n < split else 1 - f(b, (k / n - split) / (1 - split))))
                for k in range(n + 1)]
    with pr.layer(opacity=.5) as g:
        g.line(curve("tri", "tri"), fill=NOTE + (255,), width=1.6)
        g.line(curve("square", "sine"), fill=TAN + (255,), width=1.6)
    pts = curve("sine", "sine")
    with pr.layer(opacity=.9, blur=2.6) as g:                            # the trace's glow
        g.line(pts, fill=(236, 60, 56, 255), width=6)
    d.line([(x + 2.4, y + 1.8) for x, y in pts], fill=(214, 46, 50), width=2.4)
    d.line(pts, fill=(255, 244, 228), width=2.8)
    fx = gx0 + (gx1 - gx0) * split
    for yy in range(int(ytop - 6), int(ybot + 6), 8):
        d.line([(fx, yy), (fx, yy + 3.5)], fill=(190, 170, 156), width=1, caps=False)
    d.ellipse([fx - 6, ytop - 6, fx + 6, ytop + 6], outline=TAN, width=2)
    pr.text((fx + 15, ytop - 13), "FORM", SEMI, 17.5, TAN, track=1.0, anchor="lm")
    pr.text((x0 + 11, y1 - 13), "RISE", SEMI, 17.5, NOTE, track=.8, anchor="lm")
    pr.text((x1 - 11, y1 - 13), "FALL", SEMI, 17.5, NOTE, track=.8, anchor="rm")
    glass = Image.new("L", pr.im.size, 0)
    ImageDraw.Draw(glass).rounded_rectangle([v * K for v in SCOPE], radius=9 * K, fill=255)
    with pr.layer(opacity=.055, mask=glass) as g:                        # the room in the glass
        g.polygon([(x0, y0), (x0 + 96, y0), (x0 + 34, y1), (x0, y1)], fill=(255, 255, 255, 255))
        g.polygon([(x0 + 112, y0), (x0 + 132, y0), (x0 + 70, y1), (x0 + 50, y1)], fill=(255, 255, 255, 255))
    sc.screen((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, (120, 84, 58), metal=.6, bezel=6, height=.075)


def build(widgets):
    """widgets = make_skin.face_widgets(): every live control in flat positions."""
    sc = stomp3d.Scene(
        slabs=[dict(id="face", rect=list(FACE), height=.95, radius=28, color=OX, color2=OX_LO, finish="flake",
                    flake_color=(176, 44, 50), finish_opts=dict(flake_amount=.22),
                    jacks=[[-1, 304], [-1, 430], [1, 304], [1, 430]], dips=[[140, 300], [336, 496]]),
               dict(id="hidden", rect=list(HID), height=.42, radius=24, color=HID_C, color2=HID_LO, finish="satin", bevel=.07)],
        styles={"cherry": dict(shape="dome", height=.27, skirt=(92, 5, 16), cap_color=(172, 14, 30), cap=.76, coat=1.0, rough=.16)})
    pr = sc.print
    d = pr.d
    # ---- the pedal
    x0, y0, x1, y1 = BOX
    d.rounded_rectangle([x0, y0, x1, y1], radius=13, outline=TAN, width=2)
    for col, names in enumerate((("FEED", "RATE"), ("VOLUME", "DEPTH"), ("MIX", "FORM"))):
        for n, ky in zip(names, (K1Y, K2Y)):
            if n == "FEED":                                              # one line, as before: FEED (RAMP)
                pr.text((COLS[0] - 9, ky + NAME_DY), n, SEMI, 19, INK, track=1.6, anchor="rm")
                pr.text((COLS[0] - 2, ky + NAME_DY), "(RAMP)", SEMI, 17.5, INK, track=.6, anchor="lm")
            else:
                pr.text((COLS[col], ky + NAME_DY), n, SEMI, 19, INK, track=1.8)
    slanted(pr, SPLIT - 5, TITLE_Y, "Stripe", 19, TAN, right=True)
    slanted(pr, SPLIT + 5, TITLE_Y, "Shape", 19, TAN)
    for t, dy in (("1  2  4", 34.5), ("(3  6  8)", 52), ("STG: (2 4 6)", 69.5)):
        pr.text((COLS[0], TOG_Y + dy), t, SEMI, 17.5, INK, track=.6 if dy < 65 else .2)
    for col, rising, kinds in ((1, True, ("sine", "tri", "square")), (2, False, ("square", "tri", "sine"))):
        for k, kind in enumerate(kinds):
            x = COLS[col] + (k - 1) * 34
            wave_icon(pr, x, TOG_Y + 43, 16, 15, kind, rising, INK)
            if k < 2:
                d.line([(x + 12.5, TOG_Y + 43), (x + 21.5, TOG_Y + 43)], fill=INK, width=1.6)
    for t, x, y, a in (("TAP/MIDI", FACE[0] + 22, 304, 90), ("OUT", FACE[0] + 22, 430, 90),
                       ("EXP/CV", FACE[0] + FACE[2] - 20, 304, -90), ("IN", FACE[0] + FACE[2] - 20, 430, -90)):
        pr.text((x, y), t, SEMI, 20, INK, track=.6, angle=a)
    wordmark(pr)
    pr.text((COLS[1] - 3 + SUB_DX, SUB_Y), "analog phaser", MONT, 21, INK, track=1.2, variation="SemiBold")
    pr.text((COLS[0], CAP_Y), "TAP", SEMI, 18, INK, track=2)
    pr.text((COLS[2], CAP_Y), "BYPASS", SEMI, 18, INK, track=2)
    my, half = 594, 116
    for s in (-1, 1):                                                    # our mark on the line between the footswitches
        d.line([(COLS[1] + s * 42, my), (COLS[1] + s * half, my)], fill=TAN, width=2)
        d.ellipse([COLS[1] + s * half - 3, my - 3, COLS[1] + s * half + 3, my + 3], fill=TAN)
    pr.mark(gc_mark, COLS[1], my, 68, TAN)
    # ---- the hidden panel: same rows as the face
    d.rounded_rectangle([HID[0] + 9, HID[1] + 9, HID[0] + HID[2] - 9, HID[1] + HID[3] - 9], radius=17, outline=(150, 116, 108), width=1.2)
    for x in ((HCOLS[0] + HCOLS[1]) / 2, (HCOLS[1] + HCOLS[2]) / 2):
        for y in range(28, 384, 9):
            d.ellipse([x - 1.2, y, x + 1.2, y + 2.4], fill=(150, 116, 108))
    for x in range(HID[0] + 28, HID[0] + HID[2] - 24, 9):
        d.ellipse([x, 391, x + 2.4, 393.4], fill=(150, 116, 108))
    for c, names in enumerate(HID_NAMES):
        for n, ky in zip(names, (K1Y, K2Y)):
            pr.text((HCOLS[c], ky + NAME_DY), n, SEMI, 19, INK, track=1.5)
            for s, w in zip((-1, 1), HID_ENDS[n]):
                pr.text((HCOLS[c] + s * (KNOB / 2 + 3), ky + 27), w, SEMI, 17.5, NOTE, track=.4, anchor="rm" if s < 0 else "lm")
        pr.text((HCOLS[c], HTOG_Y - 36), names[2], SEMI, 19, INK, track=1.6)
    pr.text((HID[0] + 24, 492), "HIDDEN OPTIONS", SEMI, 17.5, TAN, track=3.2, angle=90)
    for c, t in ((0, "LEFT SLOT"), (2, "RIGHT SLOT")):
        pr.text((HCOLS[c], SAVE_Y - 64), t, SEMI, 19, INK, track=1.6)
        d.ellipse([HCOLS[c] - SAVE / 2 - 5, SAVE_Y - SAVE / 2 - 5, HCOLS[c] + SAVE / 2 + 5, SAVE_Y + SAVE / 2 + 5], outline=TAN, width=1.8)
    pr.text(((SCOPE[0] + SCOPE[2]) / 2, SCOPE[1] - 20), "ONE CYCLE", MONT, 17, TAN, track=2.4, variation="ExtraBold")
    scope(pr, sc)
    pr.text((965, 582), "RAMP    TONE    CENTRE    SPREAD    STAGES    MPC SYNC", SEMI, 17.5, NOTE, track=.5)
    pr.text((965, 600), "are ours, not on the pedal's face", SEMI, 17.5, (196, 168, 156), track=.4)
    # ---- hardware from the live table
    on_face = lambda w: w["cx"] < 640  # noqa: E731
    skin.scene(sc, widgets, SEMI, window=lambda w: (38, 6, 12) if on_face(w) else (20, 9, 12),
               rim=lambda w: (150, 58, 58) if on_face(w) else (118, 78, 76), key=(34, 20, 22))
    return sc
