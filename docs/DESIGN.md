# Numbat design notes

Modelled on the Chase Bliss Wombtone MKII (manuals, MIDI chart and dip diagram in `briefs/Numbat-ref/`). The BENT page is rev GC-61.

## Real vs ours
| Real pedal | Numbat |
|---|---|
| Feed (Ramp), Volume, Mix, Rate, Depth, Form | same six knobs, same CCs (14..19) |
| 3 toggles: stages/tap, 2 wave shapes | same; toggle counts 0/1/2 here, 1/2/3 on the chart |
| 8+8 dip switches, back edge | DIPS page, same banks |
| ModuShape box | "Stripe Shape" box (was "Cocoon Shape") |
| Ramp, Expression, tone | HIDDEN panel (Ramp, Tone, Centre, Spread, Stages, Clock Div, MPC sync are ours) |
| Tap/Bypass footswitches, preset toggle | same, with Save L/R |

## Our readings (guesses)
- Rate, Depth (0-4 octaves) and Centre ranges.
- Sweep is exponential: f = centre * 2^((wave-0.5)*span).
- Form splits the cycle between rise and fall.
- CC 21 note division: the manual says dotted eighth in one place and triplet in another; we use the chart's table.
- Stages is a choice parameter (2/4/6) and a Knob FX knob.
- MoToByp is momentary on the pedal; the touch screen latches.
- The GC-61 tag replaces the real pedal's revision mark.

## Engine
6 first-order allpass stages, coefficient (t-1)/(t+1), updated per 16 samples. Feedback through a saturator, lowpass and DC block. Dry/wet is linear with power compensation.

## BENT
Bias, Crackle, Sag, Drift, Whine, Step, Brain Clk, Bend. Q-Links in columns.

## Face 0.2.0 (2026-12-10): Cocoonz renamed Numbat
The user asked for a redesign under a new name, "Numbat, close to wombat and in the same family" (the real pedal's
name sounds like wombat; the numbat is a fellow Australian marsupial). The spin is the name itself, in the maker's own lettering.
A drawing of the numbat digging in a record crate stood beside the word at first; the user had it removed the same day.

| Part | Real pedal | Numbat 0.2.0 |
|---|---|---|
| Box, knobs, toggles, LEDs, footswitches, jacks, dip banks | oxblood box, cherry knobs | unchanged from 0.1.0 |
| Wordmark | flat tan 60s poster lettering: one bean-shaped block, letters cut out by slits and curls | NUMBAT the same way (tools/numbat_word.py), centred, "analog phaser" under its right end as on the pedal. First drawn as melted bubble letters with drips; the user asked for "not dripping ... more psychedelic like the original" the same day |
| ModuShape box title | maker's trademark | "Stripe Shape" |
| BENT mascot | - | a copper numbat, bands knocked out, gold eye stripe (was a caterpillar) |

## Still differs
No analog component spread; wordmark and mascot are original; the pedal's LED behaviours are simplified.

## 3D face 0.3.0 (2026-12-22)

PEDAL and HIDDEN are one baked Blender picture (`tools/chassis/`), made by `tools/face3d.py` with the family kit
`tools/stomp3d/`. Positions are the old page's, nudged by up to about 16 px so nothing hides behind a knob; print is 17.5 px
or more. The lettering is `numbat_word.py` unchanged, raised off the enamel; still no drips, no animal. The kit's LEDs glow by themselves, so `led_glow.py` is no longer
run by `build_all.py`. To change the face: edit `face3d.py`, then `python tools/stomp3d/bake.py --check`, `bake.py`, `check.py`,
`build_all.py`.
