// Numbat.cpp - Numbat: an analog-style phaser for standalone MPCs, modelled on the Chase Bliss Wombtone MKII, with
// every face knob on the pedal's own 0..127 values, plus our own stereo spread, tone, centre and output handling.
//
// SPDX-License-Identifier: MIT
//
// The DSP lives in src/numbat_engine.h, the parameter list and CC map in src/numbat_params.h (both shared with the
// tests). This file feeds the engine and runs what the pedal's microcontroller does: ramping / bounce on the knobs
// whose left-bank dips are on, expression (including direct control of the swept chain), tap tempo with its
// divisions, MPC tempo sync, and the two preset slots of the preset toggle.
//
// Threads: built the MoodRing 0.1.3 / Wobblez / Ghostz way. Numbat never calls the host, never writes its own
// parameters and starts no threads:
//   * LEDs are drawn by the skin straight from the footswitch and preset parameters.
//   * TAP and SAVE L/R act on any change of their parameter (each touch flips it), so nothing has to reset them.
//   * The preset toggle works like the pedal's: recalling a slot changes the sound, not the knobs. Each stored value
//     plays until its control is moved, then the control takes over (updatePresetHold, audio thread only).
//   * prepare()/reset() can arrive on the UI thread while process() runs (host contract), so they only raise a flag
//     and the engine is reset at the start of the next block, on the audio thread.
//
// MIDI: the MPC gives effects no MIDI and drops plugin MIDI output (SDK host contract), so there is no MIDI code. The
// knob values are the pedal's 0..127 positions; docs/CC-MAP.md shows the CC numbers (the pedal's own chart).

#include "mpc_plugin.h"
#include "gc_preset_report.h"   // the MPC's knobs follow a preset pick
#include "numbat_engine.h"
#include "numbat_params.h"

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstdio>
#include <cstring>
#include <string>
#include <thread>   // std::this_thread::yield only: Numbat starts no threads
#include <vector>

using namespace cop;

namespace {
// Beats per wave period. TAP DIV toggle, first bank 1 / 2 / 4 (whole, half, quarter), second bank 3 / 6 / 8
// (quarter-note triplet, eighth, sixteenth); the TAP is a quarter note.
const double kTapBeats[2][3] = { { 4.0, 2.0, 1.0 }, { 2.0 / 3.0, 0.5, 0.25 } };
// CLOCK DIV (CC 21): 0 whole, 1 half, 2 quarter triplet, 3 quarter, 4 eighth, 5 sixteenth
const double kDivBeats[6] = { 4.0, 2.0, 2.0 / 3.0, 1.0, 0.5, 0.25 };
}

class Numbat : public mpc::Plugin
{
public:
    Numbat() : mpc::Plugin(makeInfo())
    {
        using namespace mpc;
        auto knob = [&](const char* id, const char* name, float def) { addParam(floatParam(id, name, 0.0f, 127.0f, def, "", 0)); };
        auto tri = [&](const char* id, const char* name, std::vector<std::string> c, int def) { addParam(choiceParam(id, name, std::move(c), def)); };
        // param 0: VOLUME (the pedal's own output knob; the host nudges parameter 0 on every load: a level knob is harmless)
        knob("volume", "Volume", 58);       // unity at 58 (a little below noon), +12 dB at 127 (CC 15)
        // pedal face
        knob("feed", "Feed", 56);           // feedback round the chain: resonance and intensity, never the dry part (CC 14); also RAMP on the pedal
        knob("mix", "Mix", 64);             // 0 dry .. noon classic phaser .. 127 pure phase vibrato (CC 16)
        knob("rate", "Rate", 48);           // 0.03 .. 10 Hz (CC 17)
        knob("depth", "Depth", 72);         // how wide the sweep is, 0 .. 5.6 octaves (CC 18)
        knob("form", "Form", 64);           // the wave's centre: CCW fast rise / slow fall, CW the reverse (CC 19)
        tri("tapdiv", "Tap Div", { "1 / 3", "2 / 6", "4 / 8" }, 2);   // tap divisions (3 6 8 with the TAP DIV dip); stages 2 / 4 / 6 with the STAGES dip
        tri("shapea", "Shape A", { "Sine", "Tri", "Square" }, 0);      // first half of the wave (the rise)
        tri("shapeb", "Shape B", { "Square", "Tri", "Sine" }, 2);      // second half (the fall), mirrored like the pedal
        { Param p = boolParam("tap", "Tap", false); p.automatable = false; addParam(p); }   // TAP footswitch (CC 93)
        tri("preset", "Preset", { "Left", "Live", "Right" }, 1);
        addParam(boolParam("engage", "Engage", true));                 // BYPASS footswitch (CC 102)
        // the hidden layer and outside the box (ours)
        knob("ramp", "Ramp", 64);           // ramp / bounce time: 20 s .. 0.1 s (FEED's other job on the pedal, CC 20)
        knob("spread", "Spread", 0);        // stereo: 0 = the same sweep both sides .. 127 = half a cycle apart
        knob("tone", "Tone", 0);            // the wet path's low-pass: 0 = open .. 127 = dark (2.5 kHz)
        knob("centre", "Centre", 64);       // where the sweep is centred: 142 Hz .. 2.3 kHz, 64 = the pedal's 566 Hz
        knob("expr", "Expression", 0);      // the virtual expression pedal (CC 100)
        addParam(boolParam("expactive", "Exp Active", false));         // an expression pedal is plugged in
        tri("stages", "Stages", { "2", "4", "6" }, 1);                 // stage count while the STAGES dip is off (the pedal: 4)
        tri("midiclock", "MIDI Clock", { "Ignore", "Follow" }, 0);     // follow the MPC's tempo (CC 51)
        tri("clockdiv", "Clock Div", { "Whole", "Half", "Q Trip", "Quarter", "Eighth", "16th" }, 3);   // CC 21
        // dip switches: left bank (ramp / expression targets + modes), right bank (rise / fall, tap, sweep)
        addParam(boolParam("dip_volume", "Ramp Volume", false));
        addParam(boolParam("dip_mix", "Ramp Mix", false));
        addParam(boolParam("dip_rate", "Ramp Rate", false));
        addParam(boolParam("dip_depth", "Ramp Depth", false));
        addParam(boolParam("dip_form", "Ramp Form", false));
        addParam(boolParam("dip_bounce", "Bounce", false));
        addParam(boolParam("dip_stages", "Stages Dip", false));         // on: the toggle picks 2 / 4 / 6 stages
        addParam(boolParam("dip_motobyp", "MoToByp", false));
        tri("dir_volume", "Dir Volume", { "Rise", "Fall" }, 0);
        tri("dir_mix", "Dir Mix", { "Rise", "Fall" }, 0);
        tri("dir_rate", "Dir Rate", { "Rise", "Fall" }, 0);
        tri("dir_depth", "Dir Depth", { "Rise", "Fall" }, 0);
        tri("dir_form", "Dir Form", { "Rise", "Fall" }, 0);
        tri("dip_tapctl", "Tap Ctl", { "Rate", "Ramp" }, 0);
        tri("dip_tapdiv3", "Tap Div 3", { "1 2 4", "3 6 8" }, 0);
        tri("dip_sweep", "Sweep", { "Bottom", "Top" }, 0);
        // MIDI / misc
        addParam(intParam("midich", "MIDI Ch", 1, 16, 6));
        { Param p = boolParam("savel", "Save Left", false); p.automatable = false; addParam(p); }
        { Param p = boolParam("saver", "Save Right", false); p.automatable = false; addParam(p); }
        // BENT page: circuit bends on the phaser board. Plugin-only (no pedal CC); every one is inert while Bend is
        // down (the stock pedal, bit for bit).
        knob("b_bias", "Bias", 0);          // a JFET stage starved of bias: lopsided and grainy
        knob("b_drift", "Drift", 0);        // the stages' corners wander away from each other
        knob("b_whine", "Whine", 0);        // the brain's clock bleeds into the audio: a whine that follows the sweep
        knob("b_step", "Step", 0);          // the brain's sweep DAC cut down to a few bits: the sweep stair-steps
        knob("b_sag", "Sag", 0);            // the voltage doubler's rail droops under a loud signal: it pumps and squashes
        knob("b_crackle", "Crackle", 0);    // a dirty pot: bursts of scratch
        tri("b_clk", "Brain Clk", { "Stock", "Slow", "Audio" }, 0);   // the brain's clock: x 1/8, or audio rate (PM)
        addParam(boolParam("b_bend", "Bend", false));               // the master toggle: down = stock
        if (numParams() != kNumParams) mpc::log("Numbat: parameter count mismatch");

        addPrograms();
        for (int i = 0; i < kNumParams; ++i) { eff_[i].store(getNormalised(i)); held_[i].store(false); }
        for (auto& sl : slots_) { sl.valid.store(false); for (auto& v : sl.v) v.store(0.0f); }
    }

    void prepare(double sampleRate, int /*maxBlockSize*/) override
    {
        pendingFs_.store(sampleRate > 1000.0 ? sampleRate : 48000.0, std::memory_order_release);
        resetPending_.store(true, std::memory_order_release);
    }

    void reset() override { resetPending_.store(true, std::memory_order_release); }

    void process(mpc::ProcessContext& ctx) override
    {
        const double newFs = pendingFs_.exchange(0.0, std::memory_order_acq_rel);
        if (newFs > 0.0) { fs_ = newFs; engine_.prepare((float)fs_); resetPending_.store(true); }
        if (resetPending_.exchange(false, std::memory_order_acq_rel)) audioReset();
        int ready = kStageReady;
        if (stage_.compare_exchange_strong(ready, kStageReading, std::memory_order_acq_rel))
        {
            applyStaged();
            stage_.store(kStageIdle, std::memory_order_release);
        }
        updatePresetHold();

        const int n = ctx.numFrames;
        const double dt = (double)n / fs_;
        sampleCount_ += n;
        cnz::Settings s;
        static const int kShapeBMap[3] = { cnz::kSquare, cnz::kTri, cnz::kSine };
        s.shapeA = std::clamp(effInt(kShapeA), 0, 2);
        s.shapeB = kShapeBMap[std::clamp(effInt(kShapeB), 0, 2)];
        // stage count: the toggle with the STAGES dip on, else our STAGES switch (the pedal: 4)
        s.stages = 2 * (1 + std::clamp(effBool(kDipStages) ? effInt(kTapDiv) : effInt(kStages), 0, 2));
        s.engage = getBool(kEngage);
        s.spread = eff(kSpread); s.tone = eff(kTone); s.centre = eff(kCentre);
        s.bend = effBool(kBend);
        s.bBias = eff(kBBias); s.bDrift = eff(kBDrift); s.bWhine = eff(kBWhine); s.bStep = eff(kBStep);
        s.bSag = eff(kBSag); s.bCrackle = eff(kBCrackle); s.bClk = effInt(kBClk);

        // --- TAP footswitch: every change of Tap is a stomp ---
        const float tapN = getNormalised(kTap);
        if (tapN != lastTapN_) { lastTapN_ = tapN; onTap(); }

        // --- ramping / expression on the knobs whose left-bank dips are on ---
        // With no dips on, FEED is the feedback knob; with any target on, the pedal's FEED knob is the ramp time,
        // which here is its own RAMP knob (ours), so FEED keeps feeding back.
        float volume = eff(kVolume), mixv = eff(kMix), rate = eff(kRate), depth = eff(kDepth), form = eff(kForm);
        const bool bounce = effBool(kDipBounce);
        if (s.engage && !prevEngage_) ramper_.trigger();               // engaging starts the ramp again
        if (!s.engage && prevEngage_) ramper_.reset();                 // bypass always resets ramping
        prevEngage_ = s.engage;
        const bool targets = effBool(kDipVolume) || effBool(kDipMix) || effBool(kDipRate) || effBool(kDipDepth) || effBool(kDipForm);
        const bool top = effInt(kDipSweep) == 1;
        // tap tempo: the RATE knob, or the ramp time with the TAP CTL dip on R; a knob move takes over again
        if (rateTapSec_ > 0.0 && eff(kRate) != rateAtTap_) rateTapSec_ = 0.0;
        if (rampTapSec_ > 0.0 && eff(kRamp) != rampAtTap_) rampTapSec_ = 0.0;
        if (effBool(kExpActive))
        {
            const float w = eff(kExpression) / 127.0f;
            if (targets) applyTargets(w, top, volume, mixv, rate, depth, form);
            else { s.direct = true; s.directPos = w; }                 // no dips: the pedal moves the chain, DEPTH sets how far
        }
        else if (targets)
        {
            const float rampKnob = rampTapSec_ > 0.0 ? rampKnobFor(rampTapSec_) : eff(kRamp);
            const float w = ramper_.advance(dt, rampKnob, bounce, s.engage);
            applyTargets(w, top, volume, mixv, rate, depth, form);
        }
        s.feed = eff(kFeed);
        s.volume = volume; s.mix = mixv; s.rate = rate; s.depth = depth; s.form = form;

        // --- wave period: MPC tempo (MIDI Clock Follow), else tap tempo, else the RATE knob ---
        const mpc::Transport& tr = ctx.transport;
        if (effInt(kMidiClock) == 1 && tr.valid && tr.tempoValid && tr.bpm > 20.0 && tr.bpm < 1000.0)
        {
            const double beats = kDivBeats[std::clamp(effInt(kClockDiv), 0, 5)];
            s.periodSec = beats * 60.0 / tr.bpm;
            if (tr.playing && tr.ppqValid && tr.ppqPos >= 0.0) s.lockCycles = tr.ppqPos / beats;   // waves land on the grid
        }
        else if (rateTapSec_ > 0.0 && !(targets && effBool(kDipRate)))
            s.periodSec = rateTapSec_;

        engine_.set(s);
        const float* inL = ctx.inputs[0];
        const float* inR = ctx.numInputs > 1 ? ctx.inputs[1] : ctx.inputs[0];
        float* outL = ctx.outputs[0];
        float* outR = ctx.numOutputs > 1 ? ctx.outputs[1] : ctx.outputs[0];
        engine_.process(inL, inR, outL, outR, n);
    }

    bool formatValue(int index, float v, std::string& out) override
    {
        char buf[40];
        const int iv = (int)std::lround(v);
        auto pct = [&](float x) { std::snprintf(buf, sizeof buf, "%d %%", (int)std::lround(x / 127.0f * 100.0f)); return std::string(buf); };
        switch (index)
        {
            case kVolume:
            {
                const float g = cnz::volumeGain(v);
                if (g <= 0.0f) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%+.1f dB", 20.0 * std::log10((double)g));
                out = buf; return true;
            }
            case kFeed: case kSpread: case kTone: out = iv <= 0 ? "Off" : pct(v); return true;
            case kMix:
                if (iv <= 0) out = "Dry"; else if (iv >= 127) out = "Vibrato"; else out = pct(v);
                return true;
            case kRate:
            {
                const float f = cnz::rateHz(v);
                if (f < 1.0f) std::snprintf(buf, sizeof buf, "%.1f s", 1.0 / (double)f);
                else std::snprintf(buf, sizeof buf, "%.1f Hz", (double)f);
                out = buf; return true;
            }
            case kDepth:
            {
                if (iv <= 0) { out = "Off"; return true; }
                std::snprintf(buf, sizeof buf, "%.1f oct", (double)cnz::depthOct(v));
                out = buf; return true;
            }
            case kForm:
            {
                const int r = (int)std::lround(cnz::formSplit(v) * 100.0f);
                if (r == 50) out = "Even";
                else { std::snprintf(buf, sizeof buf, "%d / %d", r, 100 - r); out = buf; }
                return true;
            }
            case kCentre:
            {
                const float f = cnz::centreHz(v);
                std::snprintf(buf, sizeof buf, f < 1000.0f ? "%.0f Hz" : "%.2f kHz", f < 1000.0f ? (double)f : (double)f / 1000.0);
                out = buf; return true;
            }
            case kTapDiv:
            {
                static const char* const kDiv[2][3] = { { "1", "2", "4" }, { "3", "6", "8" } };
                static const char* const kStg[3] = { "2", "4", "6" };
                if (effBool(kDipStages)) std::snprintf(buf, sizeof buf, "%s stages", kStg[std::clamp(iv, 0, 2)]);
                else std::snprintf(buf, sizeof buf, "Tap / %s", kDiv[effInt(kDipTapDiv3) == 1 ? 1 : 0][std::clamp(iv, 0, 2)]);
                out = buf; return true;
            }
            case kRamp:
            {
                const double sec = cnz::rampSec(v);
                std::snprintf(buf, sizeof buf, sec < 1.0 ? "%.2f s" : "%.1f s", sec);
                out = buf; return true;
            }
            case kBBias: case kBDrift: case kBWhine: case kBStep: case kBSag: case kBCrackle:
                out = iv <= 0 ? "Off" : pct(v); return true;
            case kTap: case kSaveL: case kSaveR: out = ""; return true;
            default: break;
        }
        if (index < kNumParams && param(index).kind == mpc::Param::Kind::Float)
        {
            std::snprintf(buf, sizeof buf, "%d", iv);
            out = buf; return true;
        }
        return false;
    }


    // ----- preset slots: saved with the project ---------------------------------------------------------------
    // "CNZ1" | u32 nParams | slot L {u8 valid, f32 x n} | slot R {...} | held {u8 x n} | held values {f32 x n}
    void saveExtraState(std::vector<uint8_t>& out) override
    {
        out.clear();
        auto put = [&](const void* p, size_t n) { const uint8_t* b = (const uint8_t*)p; out.insert(out.end(), b, b + n); };
        const uint32_t magic = kMagic, np = kNumParams;
        put(&magic, 4); put(&np, 4);
        for (const SlotA& sl : slots_)
        {
            const uint8_t valid = sl.valid.load() ? 1 : 0;
            put(&valid, 1);
            for (const auto& v : sl.v) { const float f = v.load(); put(&f, 4); }
        }
        for (const auto& h : held_) { const uint8_t b = h.load() ? 1 : 0; put(&b, 1); }
        for (const auto& e : eff_) { const float f = e.load(); put(&f, 4); }
    }

    void loadExtraState(const uint8_t* data, size_t size) override
    {
        uint32_t magic = 0, np = 0;
        if (data == nullptr || size < 8) return;
        std::memcpy(&magic, data, 4); std::memcpy(&np, data + 4, 4);
        // A state from an older version holds fewer parameters (they are only ever appended): the rest keep theirs.
        if (magic != kMagic || np == 0 || np > (uint32_t)kNumParams) return;
        const size_t slotBytes = 1 + sizeof(float) * np;
        if (size < 8 + 2 * slotBytes + np * (1 + sizeof(float))) return;
        // Take the staging buffer: wait (UI thread, microseconds) while the audio thread is reading a previous one.
        for (;;)
        {
            int st = stage_.load(std::memory_order_acquire);
            if (st != kStageReading && stage_.compare_exchange_weak(st, kStageWriting, std::memory_order_acq_rel)) break;
            std::this_thread::yield();
        }
        size_t pos = 8;
        for (int k = 0; k < 2; ++k)
        {
            staged_.valid[k] = data[pos] != 0; pos += 1;
            for (int i = (int)np; i < kNumParams; ++i) staged_.v[k][i] = getNormalised(i);
            std::memcpy(staged_.v[k], data + pos, sizeof(float) * np); pos += sizeof(float) * np;
        }
        for (int i = 0; i < kNumParams; ++i) staged_.held[i] = i < (int)np && data[pos + i] != 0;
        pos += np;
        for (int i = (int)np; i < kNumParams; ++i) staged_.heldV[i] = getNormalised(i);
        std::memcpy(staged_.heldV, data + pos, sizeof(float) * np);
        stage_.store(kStageReady, std::memory_order_release);   // taken over by the audio thread (applyStaged)
    }

private:
    static constexpr uint32_t kMagic = 0x315A4E43;   // "CNZ1"
    struct SlotA { std::atomic<bool> valid; std::atomic<float> v[kNumParams]; };
    struct Staged { bool valid[2]; float v[2][kNumParams]; bool held[kNumParams]; float heldV[kNumParams]; };

    static mpc::PluginInfo makeInfo()
    {
        mpc::PluginInfo i;
        i.name = "Numbat";
        i.vendor = "GreasyCratez";
        i.uniqueId = MPC_FOURCC('C', 'c', 'n', 'z');   // == "uid" in plugin.json
        i.version = 2020;
        i.isInstrument = false;
        i.numInputs = 2;
        i.numOutputs = 2;
        i.sendsMidi = false;   // the MPC drops plugin MIDI output and gives effects no MIDI (host contract)
        i.wantsMidi = false;
        i.tailSamples = 4800;   // the feed loop rings on after bypass is pressed (the fade is 10 ms)
        return i;
    }

    // RAMP knob value whose ramp time is sec (inverse of cnz::rampSec), for the tapped ramp time.
    static float rampKnobFor(double sec)
    {
        const double v = 127.0 * std::log(std::clamp(sec, 0.1, 20.0) / 20.0) / std::log(0.1 / 20.0);
        return (float)std::clamp(v, 0.0, 127.0);
    }

    // One stomp on TAP: the last two set the time (a quarter note). The toggle's 1 / 2 / 4 (or 3 / 6 / 8 with the TAP
    // DIV dip) picks the note per wave period; with the STAGES dip on the toggle is busy with stages and the wave
    // takes one beat. The ramp time (TAP CTL dip on R) runs at half that speed ("divisions are 2x slower for ramping").
    void onTap()
    {
        const double now = (double)sampleCount_ / fs_;
        const double gap = now - lastTapTime_;
        lastTapTime_ = now;
        if (gap < 0.05 || gap > 4.0) return;                          // the first tap of a new tempo
        const double beats = effBool(kDipStages) ? 1.0 : kTapBeats[effInt(kDipTapDiv3) == 1 ? 1 : 0][std::clamp(effInt(kTapDiv), 0, 2)];
        if (effInt(kDipTapCtl) == 1) { rampTapSec_ = 2.0 * gap * beats; rampAtTap_ = eff(kRamp); }
        else { rateTapSec_ = gap * beats; rateAtTap_ = eff(kRate); }
    }

    void applyTargets(float w, bool top, float& volume, float& mixv, float& rate, float& depth, float& form)
    {
        if (effBool(kDipVolume)) volume = cnz::Ramper::apply(volume, w, top, effInt(kDirVolume) == 0);
        if (effBool(kDipMix)) mixv = cnz::Ramper::apply(mixv, w, top, effInt(kDirMix) == 0);
        if (effBool(kDipRate)) rate = cnz::Ramper::apply(rate, w, top, effInt(kDirRate) == 0);
        if (effBool(kDipDepth)) depth = cnz::Ramper::apply(depth, w, top, effInt(kDirDepth) == 0);
        if (effBool(kDipForm)) form = cnz::Ramper::apply(form, w, top, effInt(kDirForm) == 0);
    }



    // Parameters that a preset slot stores: everything that shapes the sound, not the footswitches, the toggle itself,
    // the save buttons or the MIDI channel.
    static bool inPreset(int i)
    {
        return i != kTap && i != kEngage && i != kPreset && i != kMidiCh && i != kSaveL && i != kSaveR;
    }

    // ----- effective values: the parameters, except where a recalled preset slot still holds them -------------
    float eff(int i) const { return param(i).toPlain(eff_[i].load(std::memory_order_relaxed)); }
    int effInt(int i) const { return (int)std::lround(eff(i)); }
    bool effBool(int i) const { return eff(i) >= 0.5f; }

    // Audio thread only. The preset toggle, the pedal's way: moving it to L or R plays that slot's values without
    // moving any control; each held value is released as soon as its own control is touched. LIVE releases them all.
    void updatePresetHold()
    {
        for (int k = 0; k < 2; ++k)
        {
            const int p = k == 0 ? kSaveL : kSaveR;
            const float sv = getNormalised(p);
            if (sv == lastSave_[k]) continue;
            lastSave_[k] = sv;
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(inPreset(i) ? eff_[i].load() : 0.0f);
            slots_[k].valid.store(true);
        }
        const int pr = getInt(kPreset);
        if (pr != lastPreset_)
        {
            lastPreset_ = pr;
            const bool recall = pr != 1 && slots_[pr == 0 ? 0 : 1].valid.load();
            for (int i = 0; i < kNumParams; ++i)
            {
                const bool hold = recall && inPreset(i);
                held_[i].store(hold);
                if (hold) { eff_[i].store(slots_[pr == 0 ? 0 : 1].v[i].load()); heldAt_[i] = getNormalised(i); }
            }
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const float cur = getNormalised(i);
            if (held_[i].load(std::memory_order_relaxed))
            {
                if (cur == heldAt_[i]) continue;          // control untouched: the slot keeps playing
                held_[i].store(false, std::memory_order_relaxed);
            }
            eff_[i].store(cur, std::memory_order_relaxed);
        }
    }

    void audioReset()
    {
        engine_.reset();
        ramper_.reset();
        prevEngage_ = getBool(kEngage);
        if (prevEngage_) ramper_.trigger();
        lastTapN_ = getNormalised(kTap);
        lastTapTime_ = -10.0;
        rateTapSec_ = rampTapSec_ = 0.0;
        lastSave_[0] = getNormalised(kSaveL); lastSave_[1] = getNormalised(kSaveR);
        lastPreset_ = getInt(kPreset);           // a loaded or restored toggle position recalls nothing by itself
        for (int i = 0; i < kNumParams; ++i) { held_[i].store(false); eff_[i].store(getNormalised(i)); }
    }

    void applyStaged()
    {
        for (int k = 0; k < 2; ++k)
        {
            for (int i = 0; i < kNumParams; ++i) slots_[k].v[i].store(staged_.v[k][i]);
            slots_[k].valid.store(staged_.valid[k]);
        }
        for (int i = 0; i < kNumParams; ++i)
        {
            const bool hold = staged_.held[i] && inPreset(i);
            held_[i].store(hold);
            if (hold) { eff_[i].store(staged_.heldV[i]); heldAt_[i] = getNormalised(i); }
        }
    }

    // ----- factory programs ------------------------------------------------------------------------------------
    // Shape B indices: 0 Square, 1 Tri, 2 Sine. Stages (hidden switch): 0 = 2, 1 = 4, 2 = 6. Sweep dip: 0 bottom, 1 top.
    // Clock Div: 0 whole, 1 half, 2 quarter triplet, 3 quarter, 4 eighth, 5 sixteenth.
    void addPrograms()
    {
        std::vector<float> def((size_t)numParams());
        for (int i = 0; i < numParams(); ++i) def[(size_t)i] = param(i).def;
        struct KV { int p; float v; };
        auto prog = [&](const char* name, std::initializer_list<KV> kv) {
            std::vector<float> v = def;
            for (const KV& x : kv) v[(size_t)x.p] = x.v;
            addProgram(name, v);
        };
        prog("Init", {});                                                       // a slow classic phase: plays with 6 knobs
        prog("Slow Swirl", { { kVolume, 55 }, { kRate, 26 }, { kFeed, 72 }, { kDepth, 92 }, { kMix, 64 } });
        prog("Six-Stage Syrup", { { kStages, 2 }, { kFeed, 104 }, { kRate, 32 }, { kDepth, 78 }, { kMix, 72 }, { kVolume, 56 } });
        prog("Two-Stage Shimmer", { { kVolume, 55 }, { kStages, 0 }, { kFeed, 44 }, { kRate, 68 }, { kDepth, 46 }, { kMix, 64 } });
        prog("Pure Vibrato", { { kVolume, 55 }, { kMix, 127 }, { kFeed, 0 }, { kRate, 78 }, { kDepth, 44 }, { kStages, 2 } });
        prog("Sharktooth", { { kVolume, 55 }, { kForm, 0 }, { kShapeA, 1 }, { kShapeB, 1 }, { kRate, 44 }, { kDepth, 104 }, { kFeed, 62 } });
        prog("Reverse Sharktooth", { { kVolume, 55 }, { kForm, 127 }, { kShapeA, 1 }, { kShapeB, 1 }, { kRate, 44 }, { kDepth, 104 }, { kFeed, 62 } });
        prog("Square Chop", { { kVolume, 55 }, { kShapeA, 2 }, { kShapeB, 0 }, { kRate, 66 }, { kDepth, 74 }, { kFeed, 56 }, { kMix, 70 } });
        prog("Bouncing Tremolo", { { kDipVolume, 1 }, { kDipBounce, 1 }, { kDipSweep, 0 }, { kRamp, 92 }, { kVolume, 78 },
                                   { kMix, 20 }, { kDepth, 40 } });
        prog("Eighth Throb (Sync)", { { kVolume, 55 }, { kMidiClock, 1 }, { kClockDiv, 4 }, { kFeed, 84 }, { kDepth, 100 }, { kShapeA, 1 },
                                      { kShapeB, 1 }, { kForm, 40 } });
        prog("Phase Wah", { { kExpActive, 1 }, { kExpression, 64 }, { kDepth, 127 }, { kFeed, 90 }, { kMix, 90 }, { kStages, 2 } });
        prog("Depth Bloom", { { kVolume, 55 }, { kDipDepth, 1 }, { kDipSweep, 1 }, { kDepth, 14 }, { kRamp, 40 }, { kRate, 36 }, { kFeed, 66 } });
        prog("Vocal Wash", { { kStages, 2 }, { kDepth, 40 }, { kCentre, 70 }, { kFeed, 96 }, { kRate, 30 }, { kMix, 80 } });
        prog("Wide Drift", { { kVolume, 55 }, { kSpread, 127 }, { kRate, 20 }, { kDepth, 100 }, { kTone, 40 }, { kFeed, 60 } });
        prog("Dark Ocean", { { kTone, 92 }, { kCentre, 34 }, { kRate, 14 }, { kFeed, 88 }, { kStages, 2 }, { kDepth, 96 } });
        prog("Lopsided Lift", { { kVolume, 55 }, { kForm, 112 }, { kShapeA, 0 }, { kShapeB, 1 }, { kRate, 36 }, { kDepth, 88 }, { kFeed, 60 } });
        // the BENT page
        prog("Bent: Starved Stage", { { kBend, 1 }, { kBBias, 82 }, { kFeed, 64 }, { kRate, 34 }, { kDepth, 88 }, { kVolume, 54 } });
        prog("Bent: Loose Stages", { { kBend, 1 }, { kBDrift, 112 }, { kStages, 2 }, { kFeed, 78 }, { kRate, 30 }, { kDepth, 84 } });
        prog("Bent: Rail Sag", { { kBend, 1 }, { kBSag, 96 }, { kVolume, 54 }, { kFeed, 70 }, { kRate, 38 } });
        prog("Bent: Stair Sweep", { { kVolume, 55 }, { kBend, 1 }, { kBStep, 100 }, { kDepth, 124 }, { kFeed, 74 }, { kRate, 42 }, { kBWhine, 30 } });
        prog("Bent: Brain Whine", { { kVolume, 55 }, { kBend, 1 }, { kBWhine, 70 }, { kBCrackle, 46 }, { kRate, 26 }, { kDepth, 80 } });
        prog("Bent: Audio Clock", { { kBend, 1 }, { kBClk, 2 }, { kDepth, 40 }, { kFeed, 40 }, { kRate, 30 } });
    }

    cnz::Engine engine_;
    cnz::Ramper ramper_;
    double fs_ = 48000.0;
    bool prevEngage_ = true;
    // tap tempo
    int64_t sampleCount_ = 0;
    float lastTapN_ = 0.0f;
    double lastTapTime_ = -10.0, rateTapSec_ = 0.0, rampTapSec_ = 0.0;
    float rateAtTap_ = 0.0f, rampAtTap_ = 0.0f;
    // deferred prepare / reset (set from any thread, done on the audio thread)
    std::atomic<double> pendingFs_{ 0.0 };
    std::atomic<bool> resetPending_{ true };
    // preset slots: written by the audio thread, read by saveExtraState (UI thread)
    SlotA slots_[2];
    std::atomic<float> eff_[kNumParams];
    std::atomic<bool> held_[kNumParams];
    float heldAt_[kNumParams] = {};
    float lastSave_[2] = { 0.0f, 0.0f };
    int lastPreset_ = 1;
    // a loaded state, handed from loadExtraState (UI thread) to the audio thread
    enum { kStageIdle, kStageWriting, kStageReady, kStageReading };
    Staged staged_{};
    std::atomic<int> stage_{ kStageIdle };
};

GC_PLUGIN_ENTRY(Numbat)
