#!/usr/bin/env python3
"""Numbat skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The first screen is split 50 / 50, as on Ghostz, MoodRing and DownBad: the pedal on the left half, its HIDDEN OPTIONS on
the right half.

The face follows the real analog phaser (the maker's straight-on product photo, briefs/Numbat-ref/photo_front.jpg):
a satin oxblood box, six glossy cherry-red knobs (a darker skirt, a lighter bevel, a translucent dome, a cream bar
pointer), cream silkscreen in a small grotesque, the thin tan outline box round DEPTH / FORM and the two wave-shape
toggles with its script-ish title, the tap-division toggle with its three-line legend, three LEDs in chrome bezels, the
preset toggle between two chrome footswitches, jacks on the sides, the red dip banks peeking over the top edge, and a
60s psychedelic poster wordmark in flat tan (one bean-shaped block, the letters cut out of it by slits and curls),
"analog phaser" in rounded lowercase under it. Our spin is the name: the wombat's cousin, the numbat. NUMBAT is
cut from one tan bean in the same poster style (tools/numbat_word.py), centred as the maker's is. "Stripe Shape" is
ours.

Five tabs (function keys):
  PEDAL   the face. Q-Links in columns, one per strip of the pedal: A FEED / RATE / 1 2 4, B VOLUME / DEPTH / SHAPE A,
          C MIX / FORM / SHAPE B, then the footswitch strip TAP / PRESET / BYPASS.
  HIDDEN  the same screen; Q-Links D RAMP / TONE / STAGES, E EXPRESSION / CENTRE / EXP, F SPREAD / CLOCK DIV / SYNC.
  DIPS    the back edge as on the pedal: two red banks (ON / OFF and RISE / FALL), labels in cream.
  MIDI    expression, clock division, MIDI channel, MPC tempo, preset save and the pedal's CC chart.
  BENT    the circuit-bent phaser board (tools/bent_board.py, shared by the family; tools/bent_spec.py).

Since the 3D face the PEDAL / HIDDEN screen is a real Blender scene: tools/face3d.py + tools/stomp3d draw and bake it into
tools/chassis/ (python tools/stomp3d/bake.py); this script places the live parts on it. The normal build needs no Blender.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws value labels in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, menu_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402  (registers Numbat's honey mask and numbat mascot)
import face3d      # noqa: E402  the PEDAL / HIDDEN page as a 3D scene (tools/stomp3d)
import stomp3d     # noqa: E402
import skin        # noqa: E402  (tools/stomp3d/skin.py)
import gc_mark     # noqa: E402

CHASSIS = os.path.join(HERE, "chassis")
CH = None           # stomp3d.Chassis, loaded in main()

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_MONT = os.path.join(HERE, "fonts", "Montserrat-VF.ttf")

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/ (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Volume", "Feed", "Mix", "Rate", "Depth", "Form", "Tap Div", "Shape A", "Shape B", "Tap", "Preset",
          "Engage", "Ramp", "Spread", "Tone", "Centre", "Expression", "Exp Active", "Stages", "MIDI Clock", "Clock Div",
          "Ramp Volume", "Ramp Mix", "Ramp Rate", "Ramp Depth", "Ramp Form", "Bounce", "Stages Dip", "MoToByp",
          "Dir Volume", "Dir Mix", "Dir Rate", "Dir Depth", "Dir Form", "Tap Ctl", "Tap Div 3", "Sweep",
          "MIDI Ch", "Save Left", "Save Right",
          "Bias", "Drift", "Whine", "Step", "Sag", "Crackle", "Brain Clk", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
RF = ["Rise", "Fall"]
CHOICES = {"Tap Div": ["1 / 3", "2 / 6", "4 / 8"], "Shape A": ["Sine", "Tri", "Square"],
           "Shape B": ["Square", "Tri", "Sine"], "Preset": ["Left", "Live", "Right"], "Stages": ["2", "4", "6"],
           "MIDI Clock": ["Ignore", "Follow"],
           "Dir Volume": RF, "Dir Mix": RF, "Dir Rate": RF, "Dir Depth": RF, "Dir Form": RF,
           "Tap Ctl": ["Rate", "Ramp"], "Tap Div 3": ["1 2 4", "3 6 8"], "Sweep": ["Bottom", "Top"],
           "Clock Div": ["Whole", "Half", "Q Trip", "Quarter", "Eighth", "16th"],
           "Brain Clk": ["Stock", "Slow", "Audio"]}
BOOLS = ["Tap", "Engage", "Exp Active", "Ramp Volume", "Ramp Mix", "Ramp Rate", "Ramp Depth", "Ramp Form", "Bounce",
         "Stages Dip", "MoToByp", "Save Left", "Save Right", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette, sampled from the reference drawing: near-black enclosure, white print, sky-blue for the shape box
# ------------------------------------------------------------------------------------------------------------------
BODY_HI = (112, 22, 30)        # the satin oxblood enclosure (the photo's wine red, muted a shade: the user finds loud faces hard on the eyes)
BODY_LO = (76, 12, 20)
INK = (236, 220, 202)          # the cream silkscreen
INK_SOFT = (196, 176, 160)
LIME = (208, 154, 98)          # the tan accent (name kept from the family's code): shape box, titles, mark
DARK = (36, 10, 12)
OUT_TOP, OUT_BOT = (74, 16, 24), (50, 8, 14)      # the MIDI page's side panel: the same wine, a shade deeper
NOTE = (222, 188, 156)         # the small range words round the hidden knobs: the accent, quieter
BG_TOP, BG_BOT = (22, 13, 14), (8, 5, 6)
DIP_RED = (198, 40, 46)
DIP_RED_HI = (222, 70, 72)
DIP_RED_LO = (138, 22, 28)
RED_LED = (255, 72, 60)
W, HT = 1280, 628
SS = 4

# The PEDAL / HIDDEN geometry lives in tools/face3d.py; these are the MIDI page's knobs
KNOB, NAME_DY, PILL_DY, VAL_H, PILL_W, CELL_W = 78, 10, 21, 18, 92, 110


def font(path, size):
    return ImageFont.truetype(path, size)


def mont(size, weight="Medium"):
    f = ImageFont.truetype(FONT_MONT, size)
    f.set_variation_by_name(weight)
    return f


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def rotated_text(text, fnt, fill, track=1.5, pad=4, ccw=True):
    """Text rotated 90 degrees (ccw: reads bottom to top), as an RGBA image."""
    tmp = ImageDraw.Draw(Image.new("RGBA", (4, 4)))
    widths = [tmp.textlength(ch, font=fnt) for ch in text]
    total = int(sum(widths) + track * (len(text) - 1)) + 2 * pad
    asc, desc = fnt.getmetrics()
    im = Image.new("RGBA", (total, asc + desc + 2 * pad), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    tracked(d, (pad, pad), text, fnt, fill, track, anchor="lt")
    return im.rotate(90 if ccw else -90, expand=True, resample=Image.BICUBIC)


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2, angle_deg=90):
    """Linear gradient; angle 90 = top to bottom, 0 = left to right."""
    a = math.radians(angle_deg)
    dx, dy = math.cos(a), math.sin(a)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    p = xx * dx + yy * dy
    t = (p - p.min()) / max(1e-6, p.max() - p.min())
    c1, c2 = np.array(c1, np.float32), np.array(c2, np.float32)
    arr = c1[None, None, :] + (c2 - c1)[None, None, :] * t[..., None]
    return Image.fromarray(np.clip(arr + 0.5, 0, 255).astype(np.uint8), "RGB")


# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0):
    """The pedal's knob from above: a glossy cherry-red cap. A darker red skirt with a fine knurl, a lighter bevel ring
    (lit from the upper left), a translucent-looking dome with a soft sheen, and a cream bar pointer from the rim to the
    centre. The pointer is exact over every frame."""
    big = size * SS
    c = big / 2
    base = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    sh = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sh).ellipse([big * 0.07, big * 0.11, big * 0.97, big * 1.0], fill=(0, 0, 0, 190))
    base = Image.alpha_composite(base, sh.filter(ImageFilter.GaussianBlur(big * 0.035)))
    rim_r = big * 0.465
    yy, xx = np.mgrid[0:big, 0:big].astype(np.float32)
    dx, dy = xx - c, yy - c
    rr = np.sqrt(dx * dx + dy * dy)
    ang = np.arctan2(dy, dx)
    # the skirt: dark red, a touch lighter to the upper left
    t = 0.5 + 0.5 * np.cos(ang - math.radians(-135))
    col_a = np.array((150, 20, 34), np.float32)
    col_b = np.array((78, 6, 16), np.float32)
    ring = col_b[None, None, :] + (col_a - col_b)[None, None, :] * t[..., None]
    a = np.clip((rim_r - rr) * 1.5, 0, 1) * 255
    base = Image.alpha_composite(base, Image.fromarray(np.concatenate([np.clip(ring, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(base)
    for k in range(96):                                           # the fine knurl on the skirt
        an = 2 * math.pi * k / 96
        lit = math.cos(an + math.radians(135))
        col = (255, 150, 150, int(40 + 70 * max(0.0, lit))) if k % 2 == 0 else (20, 0, 4, int(100 + 50 * max(0.0, -lit)))
        d.line([(c + math.cos(an) * rim_r * 0.90, c + math.sin(an) * rim_r * 0.90),
                (c + math.cos(an) * rim_r * 0.995, c + math.sin(an) * rim_r * 0.995)], fill=col, width=max(1, int(SS * 0.8)))
    d.ellipse([c - rim_r, c - rim_r, c + rim_r, c + rim_r], outline=(30, 2, 8, 235), width=int(SS * 0.9))
    # the bevel: the cap's lighter ring
    bev_r = rim_r * 0.86
    t2 = np.clip(0.5 + 0.5 * np.cos(ang - math.radians(-135)), 0, 1)
    b_hi = np.array((240, 72, 84), np.float32)
    b_lo = np.array((146, 14, 32), np.float32)
    bev = b_lo[None, None, :] + (b_hi - b_lo)[None, None, :] * (t2 ** 1.3)[..., None]
    a = np.clip((bev_r - rr) * 1.5, 0, 1) * 255
    base = Image.alpha_composite(base, Image.fromarray(np.concatenate([np.clip(bev, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(base)
    d.ellipse([c - bev_r, c - bev_r, c + bev_r, c + bev_r], outline=(70, 4, 14, 200), width=int(SS * 0.8))
    # the dome: translucent cherry, deeper at the lower right, a bright pool at the upper left
    dome_r = rim_r * 0.70
    u = np.clip(0.5 + (dx * -0.55 + dy * -0.55) / (2 * dome_r), 0, 1)       # 1 at the upper left
    lo = np.array((152, 10, 28), np.float32)
    hi = np.array((236, 58, 72), np.float32)
    dome = lo[None, None, :] + (hi - lo)[None, None, :] * (u ** 1.4)[..., None]
    a = np.clip((dome_r - rr) * 1.5, 0, 1) * 255
    base = Image.alpha_composite(base, Image.fromarray(np.concatenate([np.clip(dome, 0, 255), a[..., None]], -1).astype(np.uint8), "RGBA"))
    d = ImageDraw.Draw(base)
    d.ellipse([c - dome_r, c - dome_r, c + dome_r, c + dome_r], outline=(80, 4, 16, 220), width=int(SS * 0.9))
    sheen = Image.new("RGBA", (big, big), (0, 0, 0, 0))
    ImageDraw.Draw(sheen).ellipse([c - dome_r * 0.62, c - dome_r * 0.80, c + dome_r * 0.05, c - dome_r * 0.16], fill=(255, 200, 200, 110))
    base = Image.alpha_composite(base, sheen.filter(ImageFilter.GaussianBlur(dome_r * 0.16)))
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        v = fi / (frames - 1)
        an = math.radians(-90 - sweep / 2 + sweep * v)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        ux, uy = math.cos(an), math.sin(an)
        px, py = -uy, ux
        w_ = big * 0.085
        r0, r1 = -dome_r * 0.06, rim_r * 0.93

        def quad(rad0, rad1, half):
            return [(c + ux * rad0 + px * half, c + uy * rad0 + py * half), (c + ux * rad1 + px * half, c + uy * rad1 + py * half),
                    (c + ux * rad1 - px * half, c + uy * rad1 - py * half), (c + ux * rad0 - px * half, c + uy * rad0 - py * half)]
        dd.polygon(quad(r0, r1 + SS * 0.6, w_ / 2 + SS * 1.2), fill=(52, 2, 10, 200))      # the slot / contact shadow
        dd.polygon(quad(r0 + SS * 0.4, r1, w_ / 2), fill=(244, 232, 206, 255))              # the cream pointer
        for ex, ey in ((c + ux * r1, c + uy * r1), (c + ux * r0, c + uy * r0)):             # rounded ends
            dd.ellipse([ex - w_ / 2, ey - w_ / 2, ex + w_ / 2, ey + w_ / 2], fill=(244, 232, 206, 255))
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def pill_button(text, on, w, h, colour, text_on=DARK, sub=None):
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS, h * SS - SS], radius=min(h, 22) * SS / 2,
                        fill=rgba(colour) if on else (0, 0, 0, 80), outline=rgba(colour), width=int(SS * 1.6))
    tc = rgba(text_on) if on else rgba(colour)
    if sub:
        tracked(d, (w * SS / 2, h * SS * 0.40), text, mont(int(h * SS * 0.42), "Bold"), tc, track=SS)
        tracked(d, (w * SS / 2, h * SS * 0.76), sub, font(FONT_SEMI, 15 * SS), tc, track=SS * 1.2)
    else:
        tracked(d, (w * SS / 2, h * SS / 2), text, font(FONT_SEMI, int(min(h * 0.46, 19) * SS)), tc, track=SS * 1.2)
    return downsample(big, w, h)


def dip_switch(down, w, h):
    """One slot of a red dip bank, as on the back edge: a dark recess with a white slider (up or down)."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    bw, bh = w * SS, h * SS
    d.rounded_rectangle([0, 0, bw - 1, bh - 1], radius=SS * 4, fill=rgba(DIP_RED_LO))
    d.rounded_rectangle([SS * 2, SS * 2, bw - SS * 2, bh - SS * 2], radius=SS * 3, fill=(96, 14, 18, 255))
    sh = int(bh * 0.46)
    y0 = bh - SS * 3 - sh if down else SS * 3
    d.rounded_rectangle([SS * 4, y0 + SS * 2, bw - SS * 4, y0 + sh + SS * 2], radius=SS * 3, fill=(50, 6, 8, 160))
    d.rounded_rectangle([SS * 4, y0, bw - SS * 4, y0 + sh], radius=SS * 3, fill=(246, 244, 242, 255))
    for k in range(3):
        yy = y0 + sh * (0.35 + 0.15 * k)
        d.line([(SS * 8, yy), (bw - SS * 8, yy)], fill=(196, 192, 192, 255), width=SS)
    return downsample(big, w, h)


def enclosure(im, x0, y0, w, h, top, bot, radius=24, grain=True, seed=1, mottle=0.0):
    """Rounded die-cast box: soft drop shadow, matte powder coat (fine grain), a faint top-left edge light."""
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 4, y0 + h + 7], radius=radius, fill=(0, 0, 0, 170))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(8)))
    body = np.array(linear(w, h, top, bot, 100), np.float32)
    if grain:
        rng = np.random.default_rng(seed)
        n = rng.normal(0, 2.2, (h, w)).astype(np.float32)
        body += n[..., None]
    if mottle:                                    # satin: broad soft blotches, a little brighter near the top
        rng = np.random.default_rng(seed + 100)
        small = rng.normal(0, 1, (max(2, h // 18), max(2, w // 18))).astype(np.float32)
        blot = np.array(Image.fromarray(small).resize((w, h), Image.BICUBIC), np.float32)
        body += (mottle * blot)[..., None] * np.array([1.0, 0.25, 0.3], np.float32)[None, None, :]
    body_im = Image.fromarray(np.clip(body + 0.5, 0, 255).astype(np.uint8), "RGB").convert("RGBA")
    m = Image.new("L", (w, h), 0)
    ImageDraw.Draw(m).rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=255)
    im.paste(body_im, (x0, y0), m)
    d = ImageDraw.Draw(im, "RGBA")
    d.rounded_rectangle([x0, y0, x0 + w - 1, y0 + h - 1], radius=radius, outline=(20, 19, 18, 230), width=2)
    hl = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(hl).rounded_rectangle([x0 + 2, y0 + 2, x0 + w - 3, y0 + h - 3], radius=radius - 2, outline=(255, 255, 255, 34), width=2)
    hm = Image.new("L", im.size, 0)
    ImageDraw.Draw(hm).polygon([(x0, y0), (x0 + w * 0.8, y0), (x0, y0 + h * 0.6)], fill=255)
    hl.putalpha(ImageChops.multiply(hl.getchannel("A"), hm.filter(ImageFilter.GaussianBlur(40))))
    im.alpha_composite(hl)
    return m


# --- DIPS: the back edge, as in the photo ---------------------------------------------------------------------------
DIP_W, DIP_H, DIP_PITCH = 46, 96, 56
DIP_Y = 268
# (bank title, params left to right, labels). The left bank is ON / OFF (as on the pedal's back edge), the right RISE / FALL
DIP_BANKS = [
    ("ON / OFF", ["Ramp Volume", "Ramp Mix", "Ramp Rate", "Ramp Depth", "Ramp Form", "Bounce", "Stages Dip", "MoToByp"],
     ["Volume", "Mix", "Rate", "Depth", "Form", "Bounce", "Stages", "MoToByp"]),
    ("RISE / FALL", ["Dir Volume", "Dir Mix", "Dir Rate", "Dir Depth", "Dir Form", "Tap Ctl", "Tap Div 3", "Sweep"],
     ["Volume", "Mix", "Rate", "Depth", "Form", "Control", "Division", "Sweep"]),
]
# The slider is UP for "on" / "rise" / R / 3 / T. The Dir switches are 0 = Rise, so their "on" (1 = Fall) image is DOWN.
UP_WHEN_ON = {p for _, ps, _ in DIP_BANKS for p in ps if not p.startswith("Dir ")}
BLOCK_W = 8 * DIP_PITCH + 18
BLOCK_X = [168, 168 + BLOCK_W + 60]


def dip_x(bank, k):
    return BLOCK_X[bank] + 9 + k * DIP_PITCH + (DIP_PITCH - DIP_W) // 2


DIP_NOTES = [
    ("VOLUME ... FORM", "left bank: on = the knob ramps or follows expression.  Right bank: rise or fall"),
    ("BOUNCE", "On: ramps back and forth.  Off: one ramp, then holds"),
    ("STAGES", "On: the 1 2 4 toggle picks 2 / 4 / 6 stages.  Off: 4 (or the hidden STAGES switch)"),
    ("MOTOBYP", "Momentary bypass on the pedal; the touch screen latches"),
    ("CONTROL", "Up (R): taps set the ramp time.  Down (P): taps set RATE"),
    ("DIVISION", "Up (3): 3 / 6 / 8 notes per wave.  Down (1): 1 / 2 / 4"),
    ("SWEEP", "Up (T): knob .. full.  Down (B): 0 .. knob"),
]


def draw_dips_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, (24, 23, 26), (9, 9, 11), 90).convert("RGBA"))
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (W / 2, 24), "THE BACK EDGE", mont(18, "ExtraBold"), rgba(LIME), track=2)
    tracked(d, (W / 2, 46), "dip switches as on the pedal (seen from behind)  -  saved with each preset", font(FONT_MED, 15),
            rgba(INK_SOFT), track=0.6)
    lab = font(FONT_SEMI, 18)
    for b, (bank, _, legends) in enumerate(DIP_BANKS):
        bx = BLOCK_X[b]
        sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
        ImageDraw.Draw(sh).rounded_rectangle([bx + 4, DIP_Y - 16 + 8, bx + BLOCK_W + 4, DIP_Y + DIP_H + 18 + 8], radius=6, fill=(0, 0, 0, 160))
        im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(6)))
        body = linear(BLOCK_W, DIP_H + 34, DIP_RED_HI, DIP_RED, 90).convert("RGBA")
        m = Image.new("L", body.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([0, 0, body.size[0] - 1, body.size[1] - 1], radius=6, fill=255)
        im.paste(body, (bx, DIP_Y - 16), m)
        d = ImageDraw.Draw(im, "RGBA")
        d.rounded_rectangle([bx, DIP_Y - 16, bx + BLOCK_W - 1, DIP_Y + DIP_H + 17], radius=6, outline=rgba(DIP_RED_LO), width=2)
        for k in range(8):
            x = dip_x(b, k)
            tracked(d, (x + DIP_W / 2, DIP_Y - 7), str(8 - k), font(FONT_SEMI, 13), (255, 220, 214, 220), track=0)
            t = rotated_text(legends[k], lab, rgba(INK), track=1.0)
            im.alpha_composite(t, (int(x + DIP_W / 2 - t.width / 2), DIP_Y - 36 - t.height))
        d = ImageDraw.Draw(im, "RGBA")
        # the bracket over the first five switches (the ones expression or ramp can move), as printed on the back
        p0 = dip_x(b, 0) + DIP_W / 2
        p1 = dip_x(b, 4) + DIP_W / 2
        ytop = DIP_Y - 36 - 76
        d.line([(p0 - 8, ytop), (p1 + 8, ytop)], fill=rgba(INK, 220), width=2)
        for k in range(0, 5):
            xx = dip_x(b, k) + DIP_W / 2
            d.line([(xx, ytop), (xx, ytop + 10)], fill=rgba(INK, 220), width=2)
        # the printed box over the bracket
        ey = ytop - 34
        xm = (p0 + p1) / 2
        d.rounded_rectangle([xm - 138, ey - 15, xm + 138, ey + 15], radius=6, outline=rgba(INK, 220), width=2)
        tracked(d, (xm, ey), "Expression or Ramp Parameters", font(FONT_SEMI, 17), rgba(INK), track=0.8)
        d.line([(xm, ey + 15), (xm, ytop)], fill=rgba(INK, 200), width=2)
        # side box: on / off (left bank, at its left) and rise / fall (right bank, at its right); the first word is the top
        if b == 0:
            sx = bx - 70
            words = ("on", "off")
        else:
            sx = bx + BLOCK_W + 14
            words = ("rise", "fall")
        d.rounded_rectangle([sx, DIP_Y + 2, sx + 56, DIP_Y + DIP_H - 2], radius=6, outline=rgba(INK, 220), width=2)
        tracked(d, (sx + 28, DIP_Y + 26), words[0], font(FONT_SEMI, 18), rgba(INK), track=1)
        tracked(d, (sx + 28, DIP_Y + DIP_H - 26), words[1], font(FONT_SEMI, 18), rgba(INK), track=1)
        tracked(d, (bx + BLOCK_W / 2, DIP_Y + DIP_H + 40), bank, mont(16, "ExtraBold"), rgba(LIME), track=2)
    # the tap legend under the right bank's last three switches: up / down
    for k, (a, b_) in zip((5, 6, 7), (("R", "P"), ("3", "1"), ("T", "B"))):
        xx = dip_x(1, k) + DIP_W / 2
        tracked(d, (xx, DIP_Y + DIP_H + 62), "%s / %s" % (a, b_), font(FONT_SEMI, 15), rgba(INK, 235), track=0.8)
    tracked(d, (dip_x(1, 5) - 38, DIP_Y + DIP_H + 62), "up / down", font(FONT_MED, 15), rgba(INK_SOFT), track=0.5, anchor="rm")
    nf, bf = font(FONT_MED, 15), font(FONT_SEMI, 15)
    y0 = DIP_Y + DIP_H + 92
    for i, (k, txt) in enumerate(DIP_NOTES):
        col, row = i // 4, i % 4
        x = 24 + col * 628
        y = y0 + row * 22
        d.text((x, y), k, font=bf, fill=rgba(LIME))
        d.text((x + 126, y), txt, font=nf, fill=rgba(INK, 235))
    return im


# --- MIDI -----------------------------------------------------------------------------------------------------------
MIDI_ROW_Y = 150
MIDI_X = [150, 380, 610]


def draw_midi_tab():
    im = Image.new("RGBA", (W, HT), (0, 0, 0, 255))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT, 90).convert("RGBA"))
    enclosure(im, 10, 6, 740, HT - 12, BODY_HI, BODY_LO, radius=22, seed=5)
    enclosure(im, 768, 6, 502, HT - 12, OUT_TOP, OUT_BOT, radius=18, seed=6)
    d = ImageDraw.Draw(im, "RGBA")
    tracked(d, (380, 32), "MIDI  &  TEMPO", mont(19, "ExtraBold"), rgba(LIME), track=2)
    lab = font(FONT_SEMI, 17)
    for x, n in zip(MIDI_X, ("EXPRESSION", "CLOCK DIV", "MIDI CH")):
        tracked(d, (x, MIDI_ROW_Y + KNOB // 2 + NAME_DY), n, lab, rgba(INK), track=1.4)
    d.rounded_rectangle([40, 76, 720, 268], radius=10, outline=rgba(LIME, 200), width=2)
    cap = font(FONT_SEMI, 17)
    for (x, y, t) in ((150, 300, "MPC TEMPO (SYNC)"), (150, 400, "EXPRESSION PEDAL"), (520, 300, "SAVE PRESET SLOT")):
        tracked(d, (x, y), t, cap, rgba(INK), track=1.6)
    gc_mark.stamp(im, 520, 400, 140, LIME)
    tiny = font(FONT_MED, 15)
    notes = ["Follow: RATE locks to the MPC's tempo at CLOCK DIV while the song plays.",
             "Exp On: EXPRESSION moves the knobs whose left-bank dip is on;",
             "with none on, it moves the sweep itself (DEPTH sets how far).",
             "Save stores the current settings in the preset toggle's L or R slot (the toggle recalls them)."]
    for i, t in enumerate(notes):
        d.text((24, 518 + i * 22), t, font=tiny, fill=rgba(INK, 220))
    tracked(d, (1019, 30), "PEDAL CC MAP", mont(18, "ExtraBold"), rgba(LIME), track=2)
    tracked(d, (1019, 52), "the pedal's own MIDI chart (channel 6 by default)", font(FONT_MED, 14), rgba(INK_SOFT), track=0.6)
    rows = [("14", "FEED"), ("15", "VOLUME"), ("16", "MIX"), ("17", "RATE"), ("18", "DEPTH"), ("19", "FORM"), ("20", "RAMP"),
            ("21", "NOTE DIV 0-5"), ("51", "MIDI CLOCK 0 / 127"), ("93", "TAP (any value)"), ("100", "EXPRESSION"),
            ("102", "BYPASS 0 / 127"),
            ("--", "no CCs for the toggles"), ("--", "or the dip switches")]
    cf, nf = font(FONT_SEMI, 15), font(FONT_MED, 15)
    for i, (c, n) in enumerate(rows):
        col, row = i // 9, i % 9
        x = 786 + col * 244
        y = 78 + row * 56
        d.rounded_rectangle([x, y, x + 54, y + 26], radius=6, fill=rgba(LIME))
        tracked(d, (x + 27, y + 13), c, cf, rgba(DARK), track=0.5)
        d.text((x + 62, y + 4), n, font=nf, fill=rgba(INK, 230))
    d.text((786, 580), "Toggles count 0 / 1 / 2 here; the pedal's chart counts 1 / 2 / 3.", font=nf, fill=rgba(INK, 230))
    return im


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
def face_widgets():
    """PEDAL / HIDDEN tabs (the same screen), in FLAT page positions: tools/face3d.py builds the 3D scene from this table
    and skin.place() moves every control to where it landed on the baked page."""
    F, wg = face3d, []

    def knob(p, x, y):
        wg.append(dict(kind="knob", param=p, cx=x, cy=y, wy=y + F.WIN_DY, size=F.KNOB, style="cherry", ww=F.WIN_W, wh=F.WIN_H))

    for x, ps in zip(F.COLS, (("Feed", "Rate"), ("Volume", "Depth"), ("Mix", "Form"))):
        for p, ky in zip(ps, (F.K1Y, F.K2Y)):
            knob(p, x, ky)
    for x, p in zip(F.COLS, ("Tap Div", "Shape A", "Shape B")):
        wg.append(dict(kind="lever", param=p, cx=x, cy=F.TOG_Y, pos=(-1, 0, 1), frames=3, s=.95))
    # preset toggle (small, no legend: the middle LED shows a recalled slot)
    wg.append(dict(kind="lever", param="Preset", cx=F.COLS[1], cy=F.PRE_Y, pos=(-1, 0, 1), frames=3, s=.8))
    # LEDs and footswitches (the skin draws the LEDs straight from the parameters)
    for x, p in zip(F.COLS, ("Tap", "Preset", "Engage")):
        wg.append(dict(kind="led", param=p, cx=x, cy=F.LED_Y, colors=[RED_LED], strip="led_%s.png" % p.lower(), frames=2, r=7.8, top=F.LED_TOP))
    wg[-2].update(order=[1, 0, 1], frames=3)                 # lit for the Left and Right slots, dark for Live
    for x, p in ((F.COLS[0], "Tap"), (F.COLS[2], "Engage")):
        wg.append(dict(kind="stomp", param=p, cx=x, cy=F.FS_Y, size=F.FS))
    # hidden options: three columns of two knobs and a toggle
    for x, ps in zip(F.HCOLS, (("Ramp", "Tone"), ("Expression", "Centre"), ("Spread", "Clock Div"))):
        for p, ky in zip(ps, (F.K1Y, F.K2Y)):
            knob(p, x, ky)
    for x, p in zip(F.HCOLS, ("Stages", "Exp Active", "MIDI Clock")):
        pos = (-1, 0, 1) if p == "Stages" else (-1, 1)
        wg.append(dict(kind="lever", param=p, cx=x, cy=F.HTOG_Y, pos=pos, frames=len(pos), s=.95))
    # what each hidden toggle chooses: the current choice is lit (touch a word to pick it)
    for x, p, words in zip(F.HCOLS, ("Stages", "Exp Active", "MIDI Clock"), (("2", "4", "6"), ("OFF", "ON"), ("FREE", "MPC"))):
        for k, t in enumerate(words):
            w, dx = (40, 42) if len(words) == 3 else (60, 64)
            wg.append(dict(kind="legend", param=p, idx=k, n=len(words), x=x + (k - (len(words) - 1) / 2) * dx - w / 2, y=F.HLEG_Y - 14, w=w, h=28,
                           img="lg_%s_%d" % (p.lower().replace(" ", "_"), k), text=t, size=18, track=1.0, fg=F.INK, hi=F.LIT, on_fg=F.LIT_INK))
    for x, side in ((F.HCOLS[0], "Left"), (F.HCOLS[2], "Right")):
        f = "btn_save%s" % side[0].lower()
        wg.append(dict(kind="button", param="Save " + side, cx=x, cy=F.SAVE_Y, size=F.SAVE, text="SAVE " + side[0], lit=(255, 176, 96), ink=F.TAN, ink_on=DARK, on=f + "_on.png", off=f + "_off.png"))
    return wg


def dips_widgets():
    wg = []
    for b, (_, params, _) in enumerate(DIP_BANKS):
        for k, p in enumerate(params):
            wg.append(dict(kind="dip", param=p, x=dip_x(b, k), y=DIP_Y, w=DIP_W, h=DIP_H, up_on=p in UP_WHEN_ON))
    return wg


def midi_widgets():
    wg = []
    for x, p in zip(MIDI_X, ("Expression", "Clock Div", "MIDI Ch")):
        wg.append(dict(kind="knob", param=p, cx=x, cy=MIDI_ROW_Y, size=KNOB, strip="knob_face.png"))
    for k, t in enumerate(("IGNORE", "FOLLOW")):
        wg.append(dict(kind="pill", param="MIDI Clock", idx=k, n=2, x=40 + k * 122, y=322, w=114, h=40, img="pill_mc_%d" % k, text=t))
    wg.append(dict(kind="pill", param="Exp Active", idx=1, n=1, x=96, y=422, w=104, h=40, img="pill_exp", text="EXP ON"))
    wg.append(dict(kind="pill", param="Save Left", idx=1, n=1, x=420, y=322, w=96, h=44, img="pill_savel", text="SAVE L"))
    wg.append(dict(kind="pill", param="Save Right", idx=1, n=1, x=526, y=322, w=96, h=44, img="pill_saver", text="SAVE R"))
    return wg


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size):
    """Knob + value readout. The cell is the knob plus a value strip below it (the printed name is in the background)."""
    w, h = CELL_W, size + PILL_DY + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(INK), 17.0), "%d %d %d %d" % ((w - PILL_W) // 2, size + PILL_DY, PILL_W, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000")


def widget_box(wd):
    k = wd["kind"]
    if k == "knob":
        return wd["cx"] - CELL_W // 2, wd["cy"] - wd["size"] // 2, CELL_W, wd["size"] + PILL_DY + VAL_H
    if k == "lever":
        return wd["cx"] - wd["w"] // 2, wd["top"], wd["w"], wd["h"]
    if k in ("stomp", "button", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s
    if k == "strip":
        return wd["x"], wd["y"], wd["w"], wd["h"] + 24
    return wd["x"], wd["y"], wd["w"], wd["h"]


VALUE_COL = (250, 238, 222)


def build_tui(widgets_by_tab, cell_defs):
    defs = list(cell_defs.items())
    bgc = "ff141312"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    defs.append(("menu overlay", overlay_component("MenuOverlay", menu_overlay_data(), bgc)))

    def children_for(widgets):
        ch = []
        for wd in widgets:
            p = wd["param"]
            remap = [("Data", H(p))]
            k = wd["kind"]
            if skin.baked(wd):
                ch.append(skin.entry_for(wd, H, remap))
                continue
            x, y, w, h = widget_box(wd)
            if k == "knob":
                ch.append(entry(p, "knob_%s_%d" % (wd["strip"].split(".")[0], wd["size"]), obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "lever":
                ch.append(entry(p + " lever", "lever_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k == "strip":
                ch.append(entry(p + " strip", "strip_%s" % wd["strip"].split(".")[0], obj(("version", 1), ("handleName", "Data")),
                                "%d %d %d %d" % (x, y, w, h), "Yes", "Hide", "Always", remap=remap))
            elif k in ("pill", "legend"):
                bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
                ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                                "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k in ("stomp", "button"):
                on, off = (("stomp_on.png", "stomp_off.png") if k == "stomp" else (wd["on"], wd["off"]))
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "led":
                strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                            ("numFrames", wd["frames"]), ("handleName", "Data"))
                ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
            elif k == "dip":
                on, off = ("dip_up.png", "dip_down.png") if wd["up_on"] else ("dip_down.png", "dip_up.png")
                ch.append(entry(p, "Button", button_data(on, off, 1, 1), "%d %d %d %d" % (x, y, w, h), "No", "Hide", "Always", remap=remap))
        return ch

    tabs = []
    specs = [("PEDAL", 0, "bg_pedal.png", widgets_by_tab["face"], pedal_qrects(widgets_by_tab["face"])),
             ("HIDDEN", 1, "bg_pedal.png", widgets_by_tab["face"], hidden_qrects(widgets_by_tab["face"])),
             ("DIPS", 2, "bg_dips.png", widgets_by_tab["dips"], [dip_qrect(g) for g in range(4)]),
             ("MIDI", 3, "bg_midi.png", widgets_by_tab["midi"], [midi_qrect()])]
    for name, fk, bg, widgets, rects in specs:
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], children_for(widgets), bgc, bg_image=bg)),
                        ("qlinkBoundsData", rects)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 4), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")),
                    ("qlinkBoundsData", brects)))
    replacements = []
    for n, ch in CHOICES.items():
        replacements.append(obj(("key", H(n)), ("value", list(ch))))
    for n in BOOLS:
        replacements.append(obj(("key", H(n)), ("value", ["Off", "On"])))
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


# Q-Link columns (one bank per column, Bank Direction "Column": each column read top to bottom)
FACE_COLS = [["Feed", "Rate", "Tap Div"], ["Volume", "Depth", "Shape A"], ["Mix", "Form", "Shape B"],
             ["Tap", "Preset", "Engage"]]
HID_COLS = [["Ramp", "Tone", "Stages"], ["Expression", "Centre", "Exp Active"], ["Spread", "Clock Div", "MIDI Clock"]]


def flat_frame(face, params, x0, x1, bottom, top=None):
    """A Q-Link frame from flat page positions: x0..x1, from just over the first knob (or flat `top`) down to `bottom`."""
    c = [CH.at(x, y) for x in (x0, x1) for y in (top or face3d.K1Y, bottom)]
    y0 = CH.at(x0, top)[1] if top else min(w["cell"][1] for w in face if w["kind"] == "knob" and w["param"] in params) - 5
    a, b = min(p[0] for p in c), max(p[0] for p in c)
    return "%d %d %d %d" % (round(a), max(2, round(y0)), round(b) - round(a), round(max(p[1] for p in c)) - max(2, round(y0)))


def pedal_qrects(face):
    """One frame per strip of the pedal. B and C share the edge between them (the shape title is split round it); the
    jack labels stay outside A and C. The fourth frame is the footswitch strip."""
    F = face3d
    bot, mid = F.TOG_Y + 73, F.SPLIT                         # the first frame goes lower: three printed lines
    rects = [list(map(int, flat_frame(face, c, a, b, bot if a > F.COLS[0] else bot + 6).split())) for c, a, b in
             zip(FACE_COLS, (F.COLS[0] - 62, F.BOX[0] + 5, mid), (F.COLS[0] + 62, mid, F.BOX[2] - 5))]
    edge = round(CH.at(mid, F.TITLE_Y)[0])                   # one shared edge, exactly between the two words
    rects[1][2] = edge - rects[1][0]
    rects[2][2] += rects[2][0] - edge
    rects[2][0] = edge
    return ["%d %d %d %d" % tuple(r) for r in rects] + [flat_frame(face, (), F.COLS[0] - 46, F.COLS[2] + 46, F.FS_Y + F.FS / 2 + 5, F.LED_TOP - 3)]


def hidden_qrects(face):
    F = face3d
    return [flat_frame(face, c, x - 93, x + 93, F.HLEG_Y + 20) for x, c in zip(F.HCOLS, HID_COLS)]


def dip_qrect(g):
    b, k0 = g // 2, (g % 2) * 4
    x0 = dip_x(b, k0) - 6
    x1 = dip_x(b, k0 + 3) + DIP_W + 6
    return "%d %d %d %d" % (x0, DIP_Y - 6, x1 - x0, DIP_H + 12)


def midi_qrect():
    x0 = MIDI_X[0] - CELL_W // 2 - 6
    x1 = MIDI_X[2] + CELL_W // 2 + 6
    y0 = MIDI_ROW_Y - KNOB // 2 - 6
    return "%d %d %d %d" % (x0, y0, x1 - x0, KNOB + PILL_DY + VAL_H + 12)


def build_qlinks():
    def qmap_rows(rows):
        m = {}
        for r, params in enumerate(rows):
            for c, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    def qmap_cols(cols):
        """Column c of the 4 x 4 grid, read top to bottom (Q-Links 13, 9, 5, 1 for the first)."""
        m = {}
        for c, params in enumerate(cols):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    dips = [DIP_BANKS[0][1][0:4], DIP_BANKS[0][1][4:8], DIP_BANKS[1][1][0:4], DIP_BANKS[1][1][4:8]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(FACE_COLS))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(HID_COLS))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap_cols(dips))),
               obj(("Tab", 4), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols([["Expression", "Clock Div", "MIDI Ch"]]))),
               obj(("Tab", 5), ("SubTab", 1), ("Bank Direction", "Column"),
                   ("Q-Links", qmap_cols(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap_cols([["Volume", "Feed", "Mix", "Rate"], ["Depth", "Form", "Spread", "Tone"],
                      ["Centre", "Ramp", "Expression", "Clock Div"], ["Tap Div", "Shape A", "Shape B", "Engage"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))),
               ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Volume": 58, "Feed": 56, "Mix": 64, "Rate": 48, "Depth": 72, "Form": 64, "Tap Div": 2, "Shape A": 0,
        "Shape B": 2, "Tap": 0, "Preset": 1, "Engage": 1, "Ramp": 64, "Spread": 0, "Tone": 0, "Centre": 64, "Expression": 0,
        "Exp Active": 0, "Stages": 1, "MIDI Clock": 0, "Ramp Mix": 1, "Ramp Depth": 1, "Bounce": 1, "Dir Form": 1,
        "Clock Div": 3, "MIDI Ch": 6}
KNOB_RANGE = {"MIDI Ch": (1, 16)}
DEMO_TEXT = {"Volume": "+0.0 dB", "Feed": "44 %", "Mix": "50 %", "Rate": "0.3 Hz", "Depth": "3.3 oct", "Form": "Even",
             "Ramp": "1.4 s", "Spread": "Off", "Tone": "Off", "Centre": "566 Hz", "Clock Div": "Quarter", "Expression": "0",
             "MIDI Ch": "6"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if skin.baked(wd):
            skin.preview(im, wd, assets, norm_of, DEMO_TEXT.get(p, str(DEMO.get(p, ""))), font(FONT_SEMI, 21), VALUE_COL)
            continue
        x, y, w, h = widget_box(wd)
        if k == "knob":
            s = wd["size"]
            fi = int(round(norm_of(p) * 126))
            im.alpha_composite(frame(assets[wd["strip"]], fi, 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], y + s + PILL_DY + VAL_H / 2), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(INK), track=0.5)
        elif k in ("lever", "strip"):
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
        elif k in ("pill", "legend"):
            on = int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"] if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (x, y))
        elif k in ("stomp", "button"):
            on = norm_of(p) >= 0.5
            img = assets["stomp_on.png" if on else "stomp_off.png"] if k == "stomp" else assets[wd["on"] if on else wd["off"]]
            im.alpha_composite(img, (x, y))
        elif k == "led":
            n = wd["frames"]
            fi = int(round(norm_of(p) * (n - 1)))
            im.alpha_composite(frame(assets[wd["strip"]], fi, n), (x, y))
        elif k == "dip":
            on = DEMO.get(p, 0)
            up = (on and wd["up_on"]) or (not on and not wd["up_on"])
            im.alpha_composite(assets["dip_up.png" if up else "dip_down.png"], (x, y))
    for qr in qrects:
        x, y, w, h = map(int, qr.split())
        d.rounded_rectangle([x, y, x + w, y + h], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        # Tap Div's label follows the MODE dip (S B H or tap divisions), so only the count must agree there
        n = p["name"]
        if n in CHOICES and p.get("choices"):
            if (p["choices"] != CHOICES[n]) if n != "Tap Div" else (len(p["choices"]) != len(CHOICES[n])):
                sys.exit("make_skin: choices of %s differ: %s" % (n, p["choices"]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--scene", help="only write the 3D scene for tools/stomp3d/bake.py into this folder")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if a.scene:
        face3d.build(face_widgets()).export(a.scene)
        return
    global CH
    CH = stomp3d.Chassis(CHASSIS)
    face = skin.place(CH, face_widgets())
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    save("knob_face.png", knob_strip(KNOB))
    skin.save_parts(CH, face, save, {"cherry": dict(color=(250, 238, 214), width=5.2, edge=(56, 2, 10, 210))}, FONT_SEMI)
    for wd in midi_widgets():
        if wd["kind"] == "pill":
            momentary = wd["param"] in ("Save Left", "Save Right")
            save(wd["img"] + "_on.png", pill_button(wd["text"], not momentary, wd["w"], wd["h"], LIME, sub=wd.get("sub")))
            save(wd["img"] + "_off.png", pill_button(wd["text"], False, wd["w"], wd["h"], LIME, sub=wd.get("sub")))
    save("dip_down.png", dip_switch(True, DIP_W, DIP_H))
    save("dip_up.png", dip_switch(False, DIP_W, DIP_H))

    def pill_img(pw, rgba_):
        big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
        ImageDraw.Draw(big).rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=VAL_H * SS // 2, fill=rgba_)
        return downsample(big, pw, VAL_H)

    bg_pedal = CH.background()
    bg_dips, bg_midi = draw_dips_tab(), draw_midi_tab()
    # Value slots are printed into the backgrounds (an Image widget under the value label was not drawn on the MPC):
    # a small engraved window in the paint
    for bg, widgets in ((bg_midi, midi_widgets()),):
        for wd in widgets:
            if wd["kind"] == "knob":
                x = wd["cx"] - PILL_W // 2
                y = wd["cy"] - wd["size"] // 2 + wd["size"] + PILL_DY
                bg.alpha_composite(pill_img(PILL_W, (0, 0, 0, 120)), (x, y))
                ImageDraw.Draw(bg, "RGBA").line([(x + 8, y + VAL_H), (x + PILL_W - 8, y + VAL_H)], fill=(255, 255, 255, 26), width=1)
    for n, im in (("bg_pedal.png", bg_pedal), ("bg_dips.png", bg_dips), ("bg_midi.png", bg_midi)):
        im.convert("RGB").save(os.path.join(a.out, n), optimize=True)

    # BENT page: the circuit-bent board (tools/bent_board.py + tools/bent_spec.py)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in midi_widgets():
        if wd["kind"] == "knob":
            name = "knob_%s_%d" % (wd["strip"].split(".")[0], wd["size"])
            cell_defs.setdefault(name, knob_cell_def(wd["strip"], wd["size"]))
    cell_defs.update(skin.defs(face, VALUE_COL))
    tui = build_tui({"face": face, "dips": dips_widgets(), "midi": midi_widgets()}, cell_defs)
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        for name, bg, wg, qr in (("PEDAL", bg_pedal, face, pedal_qrects(face)),
                                 ("HIDDEN", bg_pedal, face, hidden_qrects(face)),
                                 ("DIPS", bg_dips, dips_widgets(), [dip_qrect(0)]),
                                 ("MIDI", bg_midi, midi_widgets(), [midi_qrect()])):
            render_preview(bg, wg, assets, qr).convert("RGB").save(os.path.join(a.preview, "Numbat - %s.png" % name))
            render_preview(bg, wg, assets).convert("RGB").save(os.path.join(a.preview, "Numbat - %s (clean).png" % name))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Numbat - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
