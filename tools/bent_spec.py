"""bent_spec.py - Numbat's BENT page: the analog phaser's board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Numbat's board).

The board is an all-analog JFET phaser with a digital brain: a quad of JFET stages and a dual (the six allpass stages),
the 18 V boost (a voltage doubler) that gives the VOLUME its headroom, the FEED pot, the brain (an 8-bit MCU that reads
every knob and writes the sweep) and the DAC that turns its sweep into a voltage. The bends:
  BIAS     a trimpot on the JFET gate bias                 -> a starved stage: lopsided, grainy
  CRACKLE  the FEED pot's wiper, dirty                     -> bursts of scratch and a feed that jumps
  SAG      a bodge across the boost's reservoir            -> the rail droops under a loud signal: it pumps and squashes
  DRIFT    a trimpot between the stage chips               -> the stages' corners wander off each other
  WHINE    a lead from the brain's clock to the output     -> clock bleed: a whine that follows the sweep
  STEP     the DAC's low bits cut with a knife             -> a few-bit sweep: it stair-steps
  CLK      three crystals taped above the switch           -> the brain's clock: Stock, Slow (x 1/8), Audio (a sweep you hear)
  BEND     the toggle that switches all of it in (down = the stock pedal)
Honey-amber solder mask, a numbat in the copper (bands knocked out, gold eye stripe), REV GC-61.

Q-Links in COLUMNS (the house direction): left column (bank 1) Bias, Crackle, Sag, Drift; right column (bank 2) Whine,
Step, Brain Clk, BEND. The two-column layout is registered here at import (the Lost Hertz / Quackz / Ghostz way), so
bent_board.py stays identical to the master. The honey mask and the numbat are registered here too.
"""

import math

import bent_board as bb

# ---- Numbat's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("honey", dict(sub=(54, 34, 6), pour=(118, 74, 14), hi=(140, 90, 20), hi2=(178, 124, 44), hatch=(172, 118, 40),
                                  panel=(32, 20, 4), line=(246, 230, 196), dim=(234, 212, 170), edge=(36, 22, 2),
                                  bevel=(160, 108, 32)))

_mascot_mask = bb.mascot_mask


def _numbat_mask(kind, x, y, s=1.0):
    """A numbat, as on the face: rump high, plume tail raised, head down, the white bands knocked out of the copper."""
    if kind != "numbat":
        return _mascot_mask(kind, x, y, s)
    import random
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []
    rng = random.Random(61)

    def T(px, py):
        return (x + px * s, y + py * s)

    def poly(points, fill=255):
        d.polygon(bb.pts([T(*q) for q in points]), fill=fill)

    def line(points, w, fill=255):
        d.line(bb.pts([T(*q) for q in points]), fill=fill, width=max(1, int(bb.P(w * s))), joint="curve")

    top = [(28, 82), (32, 66), (42, 55), (58, 48), (76, 46), (96, 50), (114, 58), (130, 68), (144, 76),
           (156, 80), (167, 85), (178, 91), (188, 97), (198, 102)]
    bot = [(198, 105), (188, 104), (180, 103), (168, 103), (156, 103), (144, 101), (130, 100), (112, 96), (92, 94),
           (72, 95), (52, 97), (38, 94), (30, 88)]
    poly(top + bot)
    poly([(145, 78), (144, 67), (148, 64), (154, 70), (156, 79)])                       # the ear
    for (ax, ay, bx, by) in ((42, 90, 36, 114), (60, 93, 66, 114), (130, 97, 126, 114), (142, 98, 152, 113)):
        line([(ax, ay), (bx, by)], 10)
        bb._ell(d, *T(bx + 1.5, by + 1.5), 6.5 * s, 3.2 * s)
    path = [(34 - 22 * math.sin(u / 20 * 1.9) + 4 * u / 20, 64 - 54 * u / 20) for u in range(21)]
    line(path, 12)                                                                      # the tail, a bushy plume
    for i in range(len(path) - 1):
        (x0, y0), (x1, y1) = path[i], path[i + 1]
        ang = math.atan2(y1 - y0, x1 - x0)
        rad = 6 + 10 * math.sin(math.pi * min(1.0, 0.15 + i / 20)) ** 0.6
        for _ in range(8):
            a = ang + math.pi / 2 * rng.choice((-1, 1)) + rng.uniform(-0.8, 0.8)
            ln = rad * rng.uniform(0.65, 1.15)
            line([(x0, y0), (x0 + ln * math.cos(a), y0 + ln * math.sin(a))], 3.4)
    for xc in (40, 52, 64, 76, 88, 100):                                                # the white bands, knocked out
        line([(xc + 6, 52), (xc - 2, 88)], 3.6, 0)
    bb._ell(d, *T(161.5, 86), 3.4 * s, 3.4 * s, 0)                                      # the eye
    dots.append((*T(161.5, 86), 1.6 * s))
    extras.append(([T(150, 83), T(161, 86), T(174, 92)], 2.0))                         # the eye stripe, in gold
    return m, extras, dots


bb.mascot_mask = _numbat_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14
RPAD = -14


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
BBD1 = (500, 96)         # BBD 1024, the reference line
BBD2 = (500, 196)        # BBD 1024, the swept line
CLK = (700, 96)          # the clock driver
RT = (620, 150)          # the timing trimpot (CLOCK)
BC = (418, 330)          # THUMB: the body contacts by the clock cap
LFO = (620, 330)         # the LFO's timing cap
MCU = (700, 250)         # the brain
DAC = (700, 380)         # the DAC
DRIFTP = (580, 262)      # DRIFT: trimpot between the clocks
OUTP = (440, 500)        # the output pad


def parts(d, lyr):
    _ = lyr
    bb.dip(d, BBD1[0], BBD1[1], 8, 132, 44, ["JFET QUAD", "STG 1-4"], print_size=14)
    bb.silk_text(d, (BBD1[0] - 90, BBD1[1] - 14), "U1", 14)
    bb.dip(d, BBD2[0], BBD2[1], 8, 132, 44, ["BOOST 18V", "DOUBLER"], print_size=14)
    bb.silk_text(d, (BBD2[0] - 90, BBD2[1] - 14), "U2", 14)
    bb.dip(d, CLK[0], CLK[1], 8, 120, 44, ["BRAIN", "CLK OUT"], print_size=14)
    bb.silk_text(d, (CLK[0] + 70, CLK[1] - 14), "U3", 14)
    bb.trimpot(d, RT[0], RT[1], 26, 150)
    bb.silk_text(d, (RT[0] - 20, RT[1] + 22), "BIAS", 12)
    bb.trimpot(d, DRIFTP[0], DRIFTP[1], 24, 30)
    bb.silk_text(d, (DRIFTP[0] - 18, DRIFTP[1] + 20), "STG", 12)
    bb.film_box(d, LFO[0], LFO[1], 44, 22, "CLK 2M")
    bb.silk_text(d, (LFO[0] - 14, LFO[1] - 34), "C5", 13)
    bb.pot(d, BC[0] + 20, BC[1] - 6, 24, "FEED")
    bb.body_contact(d, BC[0], BC[1] + 38)
    bb.body_contact(d, BC[0] + 50, BC[1] + 38)
    bb.dip(d, MCU[0], MCU[1], 20, 110, 40, ["MCU", "8-BIT"], print_size=13)
    bb.silk_text(d, (MCU[0] + 62, MCU[1] - 6), "U4", 14)
    bb.dip(d, DAC[0], DAC[1], 8, 96, 40, ["DAC", "8-BIT"], print_size=13)
    bb.silk_text(d, (DAC[0] + 54, DAC[1] - 6), "U5", 14)
    bb.solder_joint(d, OUTP[0], OUTP[1], 8)
    bb.silk_text(d, (OUTP[0] - 16, OUTP[1] + 14), "OUT", 12)


def on_tape(d, lyr):
    _ = lyr
    # BRAIN CLK: three crystals taped above the switch (Stock, Slow, Audio)
    for x, label, col in ((640, "16M", (196, 120, 40)), (724, "2M", (40, 60, 150)), (808, "AUD", (200, 60, 50))):
        bb.film_box(d, x, 540, 46, 24, label, col)
        bb.leads(d, (x - 12, 552), (x - 16, 564), 2)
        bb.leads(d, (x + 12, 552), (x + 16, 564), 2)


PRODUCT = "Numbat"
TABS = ["PEDAL", "HIDDEN", "DIPS", "MIDI", "BENT"]
ACTIVE = 4
DEMO = {"Bias": (0.4, "40 %"), "Crackle": (0.0, "Off"), "Sag": (0.25, "25 %"), "Drift": (0.35, "35 %"),
        "Whine": (0.5, "50 %"), "Step": (0.15, "15 %"), "Brain Clk": (1, ""), "Bend": (1, "")}

SPEC = dict(
    mask="honey",
    title="NUMBAT",
    rev="REV GC-61",
    mascot=("numbat", 790, 192, 0.80),
    seed=61,
    top=[
        dict(kind="knob", param="Bias", name="Bias", pad_dx=LPAD, to=(RT[0] - 16, RT[1] + 8),
             path=bb.route_hv(lpad(0), (RT[0] - 16, RT[1] + 8))),
        dict(kind="knob", param="Crackle", name="Crackle", pad_dx=LPAD, to=(BC[0] + 14, BC[1] + 52),
             path=bb.route_hv(lpad(1), (BC[0] + 14, BC[1] + 52))),
        dict(kind="knob", param="Sag", name="Sag", pad_dx=LPAD, to=(BBD2[0] - 66, BBD2[1] + 20),
             path=bb.route_hv(lpad(2), (BBD2[0] - 66, BBD2[1] + 20))),
        dict(kind="knob", param="Drift", name="Drift", pad_dx=LPAD, to=(DRIFTP[0] - 16, DRIFTP[1] + 6),
             path=bb.route_hv(lpad(3), (DRIFTP[0] - 16, DRIFTP[1] + 6))),
    ],
    bottom=[
        dict(kind="knob", param="Whine", name="Whine", pad_dx=RPAD, to=(CLK[0] + 66, CLK[1] + 10),
             path=bb.route_hv(rpad(0), (CLK[0] + 66, CLK[1] + 10))),
        dict(kind="knob", param="Step", name="Step", pad_dx=RPAD, to=(DAC[0] + 50, DAC[1] + 10),
             path=bb.route_hv(rpad(1), (DAC[0] + 50, DAC[1] + 10))),
        dict(kind="seg", param="Brain Clk", name="Brain Clk", options=["Stock", "Slow", "Audio"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(BBD1[0] + 68, BBD1[1]), (CLK[0] - 62, CLK[1])],                              # brain -> first stage chip
        [(BBD2[0] + 68, BBD2[1]), (560, BBD2[1]), (560, CLK[1] + 14), (CLK[0] - 62, CLK[1] + 14)],         # brain -> boost
        [(LFO[0] + 24, LFO[1]), (MCU[0] - 58, MCU[1] + 14)],                           # clock crystal -> brain
        [(MCU[0], MCU[1] + 22), (DAC[0], DAC[1] - 22)],                                # brain -> DAC
        [(DAC[0] - 50, DAC[1] - 8), (630, DAC[1] - 8), (630, 140), (CLK[0] - 40, CLK[1] + 24)],   # DAC -> brain out
        [(BBD1[0] - 68, BBD1[1] + 8), (420, BBD1[1] + 8), (420, BBD2[1] - 8), (BBD2[0] - 68, BBD2[1] - 8)],   # chain
    ],
    parts=parts,
    tape=[(724, 544, 262, 46, 0.8, 61), (BC[0] + 24, BC[1] + 44, 90, 26, -4.0, 17)],
    on_tape=on_tape,
    wires=[
        ((BBD2[0] + 40, BBD2[1] + 24), (560, 280), (400, 280), (BBD1[0] - 50, BBD1[1] + 22), (240, 200, 40)),   # SAG: a bodge across the boost
        ((CLK[0] + 40, CLK[1] + 24), (776, 150), (776, 470), (OUTP[0] + 8, OUTP[1] + 4), (226, 60, 60)),         # WHINE: clock -> out
        ((DAC[0] - 40, DAC[1] + 24), (640, 440), (560, 430), (LFO[0] + 20, LFO[1] + 12), (236, 236, 236)),      # DAC low bits
    ],
    leads=[],
    glue=[(DRIFTP[0], DRIFTP[1] + 2, 30, 24)],
    kapton=[(MCU[0] - 30, MCU[1] + 40, 56, 14, 6, 21)],
    notes=[
        (440, 22, "starved bias", 19, -2),
        (392, 408, "dirty feed pot", 19, -3),
        (346, 262, "rail sag", 19, 3),
        (462, 298, "stages drift", 18, -2),
        (790, 478, "clock bleed", 19, 3),
        (760, 408, "8-bit sweep", 19, -3),
        (640, 500, "slow / audio clock", 19, -3, bb.PAINT_RED),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(350, 170), (944, 440)],
    tag=(560, 420),
    legend=(360, 570),
)
