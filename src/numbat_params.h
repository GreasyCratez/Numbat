// numbat_params.h - Numbat parameter list and its map onto the analog phaser pedal's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, the Q-Links and the MPC Sample Knob FX mapping
// depend on it). Only ever append.
//
// Every knob parameter holds the pedal's own value range (0..127). The CC numbers are the pedal's MIDI chart
// (FEED 14, VOLUME 15, MIX 16, RATE 17, DEPTH 18, FORM 19, RAMP 20, note division 21, MIDI clock 51, tap 93,
// expression 100, bypass 102). Three-way toggles count 0 / 1 / 2 here where the pedal counts 1 / 2 / 3.

#pragma once

namespace cop {

enum P
{
    // --- param 0: VOLUME (the pedal's own output knob; the host nudges parameter 0 on every load: harmless) --------
    kVolume,
    // --- the pedal face, row by row (the CC chart order) -----------------------------------------------------------
    kFeed, kMix,                               // FEED (RAMP), MIX            (VOLUME is parameter 0, same row)
    kRate, kDepth, kForm,                      // second row: RATE, DEPTH, FORM
    kTapDiv, kShapeA, kShapeB,                 // toggles: 1 2 4 (3 6 8) / STG (2 4 6), the two wave halves
    kTap, kPreset, kEngage,                    // bottom: TAP footswitch, preset toggle, BYPASS footswitch
    // --- the hidden layer and our own outboard controls --------------------------------------------------------------
    kRamp,                                     // FEED's other job: ramp / bounce time (CC 20)
    kSpread,                                   // stereo: the right channel's wave runs up to half a cycle behind
    kTone,                                     // ours: the wet path's low-pass (open .. dark)
    kCentre,                                   // ours: where the sweep is centred (the pedal fixes it)
    kExpression, kExpActive,                   // the virtual expression pedal (CC 100); plugged in or not
    kStages,                                   // ours: 2 / 4 / 6 stages while the STAGES dip is off (the pedal: 4)
    kMidiClock,                                // follow the MPC's tempo (CC 51)
    kClockDiv,                                 // note per wave period (CC 21): 0 whole .. 5 sixteenth
    // --- dip switches: left bank (ramp / expression targets + modes), right bank (rise / fall + tap + sweep) --------
    kDipVolume, kDipMix, kDipRate, kDipDepth, kDipForm, kDipBounce, kDipStages, kDipMoToByp,
    kDirVolume, kDirMix, kDirRate, kDirDepth, kDirForm, kDipTapCtl, kDipTapDiv3, kDipSweep,
    // --- MIDI / misc --------------------------------------------------------------------------------------------
    kMidiCh, kSaveL, kSaveR,
    // --- BENT page: circuit bends, all inert while Bend is down -----------------------------------------------------
    kBBias, kBDrift, kBWhine, kBStep, kBSag, kBCrackle, kBClk, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    15,                 // Volume
    14, 16,             // Feed, Mix
    17, 18, 19,         // Rate, Depth, Form
    -1, -1, -1,
    93, -1, 102,
    20,                 // Ramp
    -1, -1, -1,         // Spread, Tone, Centre
    100, -1,            // Expression, Exp Active
    -1,                 // Stages
    51,                 // MIDI Clock
    21,                 // Clock Div
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
    -1, -1, -1,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace cop
