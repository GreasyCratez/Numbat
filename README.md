# Numbat (GreasyCratez, uid `Ccnz`, BENT rev GC-61)

![Numbat](docs/screenshots/numbat.png)

An analog-style phaser effect for the Akai MPC, modelled on a 2 / 4 / 6 stage analog phaser pedal. It has a honey-amber BENT page and a numbat mascot.

It had an earlier name until 0.2.0 (2026-12-10) and was redrawn. The uid `Ccnz` is unchanged, so remove any older folder of this plugin (its earlier name) from the MPC before installing this one.

**Status:** 0.3.0 (2026-12-22): 3D face, skin only; tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-22. 0.2.3 (2026-12-20): BENT page only: the Greasy.wtf mark replaces the old crate logo; sound, parameters and Q-Links unchanged. Tested on the MPC Key 61 (MPC OS 3.11.0.12), 2026-12-20, while still numbered 0.2.2 (only the version number changed after that test). 0.2.2 (2026-12-12): preset-pick fix only (the knobs follow a preset picked in the PRESET menu). 0.2.1 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged. Tested on the MPC Key 61 (MPC OS 3.10.1.12), 2026-12-10.

## What it is
- 2/4/6 first-order allpass stages, feedback (Feed), dry/wet Mix, Volume, Rate, Depth (octaves of sweep), Form (the rise/fall split).
- Two-half wave ("Stripe Shape" toggles pick the rise and fall shape), tap tempo, ramp (Feed knob is the ramp target), expression pedal, preset toggle with Save L/R slots, dip-switch back edge, MPC tempo sync.
- Pages: PEDAL and HIDDEN OPTIONS (50/50 on the first screen), DIPS, MIDI, BENT. Q-Link columns on the PEDAL face: Feed/Rate/Tap Div, Volume/Depth/Shape A, Mix/Form/Shape B, Tap/Preset/Engage.
- 48 parameters, 23 programs (Init, 15 musical, 6 "Bent: ..." plus one).
- BENT (circuit-bent, off by default): Bias, Crackle, Sag, Drift, Whine, Step, Brain Clk (Stock/Slow/Audio), Bend switch.

## Knob FX (MPC Sample)
Knobs: Rate, Feed, Mix. Shift: Depth, Form, Stages. Init plays as a normal phaser with those six.

## Numbers
- Desktop host_sim: about 0.27% of a block per instance; the MPC ARM figure is not measured.
- Memory: no delay lines, only per-stage state; a few KB per instance.
- Level: defaults -1.6 dB pluck / -1.3 dB pad against bypass; programs span -3.9..+0.6 dB, peaks <= 0.99. No programs are exempt.

## Not done / differs
See `docs/DESIGN.md`. Mono-in is summed per channel; the pedal's analog character is approximated, not measured.
No licensed code; DSP is original.

## Changes

* **0.3.0** (2026-12-22): 3D face. The pedal and its hidden panel are two real boxes on the wooden desk: deep oxblood enamel, cherry knobs, raised NUMBAT lettering, a sunk ONE CYCLE screen, larger print and value windows. Same controls, order, pages and Q-Links; sound and parameters unchanged.
* **0.2.3** (2026-12-20): BENT page: the Greasy.wtf mark replaces the old crate logo. Sound, parameters, Q-Links unchanged.
* **0.2.2** (2026-12-12): picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.2.1** (2026-12-10): first public release. The status LEDs glow when on and stay dark when off. Skin only.

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT. See `LICENSE`.
