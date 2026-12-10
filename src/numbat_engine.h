// numbat_engine.h - Numbat DSP: an analog-style phaser (2 / 4 / 6 first-order allpass stages) with a two-half
// "ModuShape"-style wave, modelled on the Chase Bliss Wombtone MKII, plus our own stereo spread, tone and centre.
//
// SPDX-License-Identifier: MIT
//
// Header-only and free of the plugin framework so tests/dsp_test.cpp can drive it directly. Knob values are the
// pedal's MIDI values (0..127 floats). All DSP is original.
//
// Signal path, per channel (the pedal is mono; the MPC hands us stereo, so both channels run the same circuit, the
// right one with its wave shifted by SPREAD):
//
//   in -> + FEED x (the chain's output one sample ago, soft-limited, low-passed, DC-blocked)
//      -> six first-order allpass stages, the chain tapped after stage 2, 4 or 6 (the tap gains glide: no click)
//      -> TONE (ours, the wet path's low-pass; skipped while open)
//      -> out = (1 - MIX) x dry + MIX x wet, power-normalised -> VOLUME -> soft ceiling -> BYPASS (10 ms fade; bypass
//         is the input bit for bit)
//
// MIX 0 is the dry signal alone (bit for bit at unity VOLUME), noon is the classic 50 / 50 phaser (one notch per
// two stages), and full is 100 % wet: a pure phase vibrato (the allpass chain moves the phase and nothing else).
// FEED never touches the dry part. The stages' corner frequencies follow the wave, exponentially:
// f = CENTRE x 2^((wave - 1/2) x span), span = DEPTH's width in octaves (full DEPTH = 80 Hz .. 4.5 kHz at the default
// centre). Each stage sits a few percent off its neighbours, as the JFET stages of an analog phaser do.
//
// The wave ("ModuShape"): each cycle is two halves. The first half rises with SHAPE A (sine, triangle or square), the
// second falls with SHAPE B (square, triangle or sine: the second toggle's order is mirrored on the pedal). FORM moves
// the split between the halves: counter-clockwise rises fast and falls slowly, noon is symmetric, clockwise rises
// slowly and falls fast. RATE sets the speed (0.03 .. 10 Hz), unless tap tempo or the MPC's tempo sets the period.
//
// BENT page: circuit bends (BIAS, DRIFT, WHINE, STEP, SAG, CRACKLE, BRAIN CLOCK). They draw from their own random
// generator and every one of them is skipped while BEND is down (or its knob is at 0), so the stock output never
// changes (tests/dsp_test.cpp checks it bit for bit).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>

namespace cnz {

constexpr float kPi = 3.14159265358979f;
constexpr int kCtl = 16;                            // control-rate block (samples)
constexpr int kStagesMax = 6;
constexpr float kCentreHz = 566.0f;                 // geometric centre of 80 Hz .. 4 kHz
constexpr float kSpanOct = 5.64f;                   // DEPTH at full: 80 Hz .. 4 kHz is 5.64 octaves

enum Shape { kSine = 0, kTri = 1, kSquare = 2 };

// ----------------------------------------------------------------------------------------------------------------
// Value maps (the manual gives no numbers; see docs/DESIGN.md "Ranges")
// ----------------------------------------------------------------------------------------------------------------
inline float clamp127(float v) { return std::clamp(v, 0.0f, 127.0f); }
inline float n127(float v) { return clamp127(v) / 127.0f; }
// RATE: 0.03 Hz .. 10 Hz, exponential (a 33 s drift to a fast warble).
inline float rateHz(float v) { return 0.03f * std::pow(10.0f / 0.03f, n127(v)); }
// DEPTH: the sweep's width in octaves, 0 .. 5.64.
inline float depthOct(float v) { return kSpanOct * std::pow(n127(v), 1.15f); }
// FEED: feedback from the chain's output to its input, 0 .. 0.93 (syrupy at the top, never runaway).
inline float feedFb(float v) { return 0.93f * std::pow(n127(v), 1.3f); }
// FORM: where the rise ends and the fall begins, 0.05 .. 0.95 of the cycle (noon = 0.5, a symmetric wave).
inline float formSplit(float v) { return 0.5f + 0.45f * (clamp127(v) - 64.0f) / (v < 64.0f ? 64.0f : 63.0f); }
// RAMP (FEED's other job): one ramp / bounce half-cycle from 20 s (0) down to 0.1 s (127), the family's way.
inline double rampSec(float v) { return 20.0 * std::pow(0.1 / 20.0, (double)n127(v)); }
// VOLUME: unity at knob 58 (a little below noon), square law below, +12 dB at 127 (the pedal's voltage-doubled boost).
constexpr float kUnityKnob = 58.0f;
inline float volumeGain(float v)
{
    v = clamp127(v);
    if (v == kUnityKnob) return 1.0f;
    if (v < kUnityKnob) { const float s = v / kUnityKnob; return s * s; }
    return std::pow(10.0f, 12.0f * (v - kUnityKnob) / (127.0f - kUnityKnob) / 20.0f);
}
// TONE (ours): the wet path's low-pass, 18 kHz .. 2.5 kHz.
inline float toneHz(float v) { return 18000.0f * std::pow(2500.0f / 18000.0f, n127(v)); }
// CENTRE (ours): 142 Hz .. 2.3 kHz round the pedal's 566 Hz at knob 64.
inline float centreHz(float v) { return kCentreHz * std::pow(4.0f, (clamp127(v) - 64.0f) / 64.0f); }

// ----------------------------------------------------------------------------------------------------------------
// Small helpers
// ----------------------------------------------------------------------------------------------------------------
struct Rng
{
    uint32_t s = 0x9E3779B9u;
    explicit Rng(uint32_t seed = 0x9E3779B9u) : s(seed ? seed : 1u) {}
    float next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return (float)(s >> 8) * (1.0f / 8388608.0f) - 1.0f; }   // -1..1
    float uni() { return 0.5f * next() + 0.5f; }
};

// sin(pi/2 x) for x in 0..1 (polynomial, < 1e-5 error): no transcendental calls in the sample loop.
inline float sinQ(float x)
{
    const float x2 = x * x;
    return x * (1.5707963f - x2 * (0.6459640f - x2 * (0.0796926f - 0.0046817f * x2)));
}

// tanh-like saturation, rational: exact 0, slope 1 at 0, never above 1.
inline float satR(float x)
{
    x = std::clamp(x, -3.0f, 3.0f);
    return x * (27.0f + x * x) / (27.0f + 9.0f * x * x);
}

// Linear below 0.8, then rounds off to a ceiling of 1 (the output's safety and the boost's soft ceiling).
inline float ceilClip(float x)
{
    const float a = std::fabs(x);
    if (a <= 0.8f) return x;
    const float y = 0.8f + 0.2f * satR((a - 0.8f) * 5.0f);
    return x < 0.0f ? -y : y;
}

struct BqC { float b0 = 1.0f, b1 = 0.0f, b2 = 0.0f, a1 = 0.0f, a2 = 0.0f; };
struct Bq
{
    float z1 = 0.0f, z2 = 0.0f;
    float run(float x, const BqC& c)
    {
        const float y = c.b0 * x + z1;
        z1 = c.b1 * x - c.a1 * y + z2;
        z2 = c.b2 * x - c.a2 * y;
        return y;
    }
};

inline BqC bqLowpass(float f, float q, float fs)
{
    f = std::clamp(f, 10.0f, 0.45f * fs);
    const float w = 2.0f * kPi * f / fs, c = std::cos(w), al = std::sin(w) / (2.0f * q), a0 = 1.0f + al;
    BqC r; r.b0 = 0.5f * (1.0f - c) / a0; r.b1 = (1.0f - c) / a0; r.b2 = r.b0; r.a1 = -2.0f * c / a0; r.a2 = (1.0f - al) / a0;
    return r;
}

// Smooth random: smoothstep glides between random points at random intervals. -1..1
struct SmoothRnd
{
    float a = 0.0f, b = 0.0f, ph = 1.0f, inc = 0.0f;
    float step(Rng& r, float lenMin, float lenMax, float rate)
    {
        ph += inc;
        if (ph >= 1.0f)
        {
            ph = std::min(ph - 1.0f, 0.999f);
            a = b; b = r.next();
            inc = 1.0f / (std::max(0.001f, lenMin + (lenMax - lenMin) * r.uni()) * rate);
        }
        const float t = ph;
        return a + (b - a) * t * t * (3.0f - 2.0f * t);
    }
    void reset() { a = b = 0.0f; ph = 1.0f; inc = 0.0f; }
};

// Quadrature sine oscillator (no sin() per sample): the WHINE.
struct QuadOsc
{
    float c = 1.0f, s = 0.0f, k1 = 1.0f, k2 = 0.0f;
    void setHz(float hz, float fs) { const float w = 2.0f * kPi * hz / fs; k1 = std::cos(w); k2 = std::sin(w); }
    float run()
    {
        const float nc = c * k1 - s * k2, ns = c * k2 + s * k1;
        const float g = 1.5f - 0.5f * (nc * nc + ns * ns);   // keep the amplitude at 1
        c = nc * g; s = ns * g;
        return s;
    }
};

// One half of the wave: progress u 0..1 -> 0..1 with the given shape.
inline float halfShape(int shape, float u)
{
    if (shape == kSquare) return 1.0f;                       // straight to the far end (the slew rounds the edge)
    if (shape == kTri) return u;
    const float s = sinQ(u);                                 // sine: (1 - cos(pi u)) / 2 = sin^2(pi u / 2)
    return s * s;
}

// The wave at phase 0..1: 0 .. 1. Rises over [0, split) with shape A, falls over [split, 1) with B.
inline float waveAt(float ph, float split, int shapeA, int shapeB)
{
    if (ph < split) return halfShape(shapeA, ph / split);
    return 1.0f - halfShape(shapeB, (ph - split) / (1.0f - split));
}

// ----------------------------------------------------------------------------------------------------------------
// Settings for one block (host rate). Knobs are 0..127 pedal values, after ramping / expression.
// ----------------------------------------------------------------------------------------------------------------
struct Settings
{
    float volume = kUnityKnob, feed = 56, mix = 64, rate = 48, depth = 72, form = 64;
    int shapeA = kSine, shapeB = kSine;                     // per half: kSine / kTri / kSquare
    int stages = 4;                                         // 2 / 4 / 6
    bool engage = true;
    float spread = 0, tone = 0, centre = 64;
    double periodSec = 0.0;                                 // > 0: tap tempo / MPC tempo sets the cycle length
    double lockCycles = -1.0;                               // >= 0: the MPC's song position, in cycles
    bool direct = false;                                    // expression moves the sweep directly
    float directPos = 0.0f;                                 // 0..1
    // BENT page
    bool bend = false;
    float bBias = 0, bDrift = 0, bWhine = 0, bStep = 0, bSag = 0, bCrackle = 0;
    int bClk = 0;                                           // 0 Stock, 1 Slow (x 1/8), 2 Audio
};

// ----------------------------------------------------------------------------------------------------------------
// Engine
// ----------------------------------------------------------------------------------------------------------------
class Engine
{
public:
    void prepare(float fs)
    {
        fs_ = fs > 1000.0f ? fs : 48000.0f;
        dcA_ = 1.0f - std::exp(-2.0f * kPi * 8.0f / fs_);
        slewA_ = 1.0f - std::exp(-1.0f / (0.0015f * fs_));
        knobA_ = 1.0f - std::exp(-1.0f / (0.040f * fs_));
        tapA_ = 1.0f - std::exp(-1.0f / (0.012f * fs_));
        toneKey_ = -1.0f;
        reset();
    }

    void reset()
    {
        phase_ = 0.0;
        for (Ch& c : ch_) c.resetState();
        lockPending_ = false;
        engageG_ = s_.engage ? 1.0f : 0.0f;
        gS_ = gT_ = n127(s_.mix);
        for (int k = 0; k < 3; ++k) tapG_[k] = tapT_[k] = (s_.stages == 2 * (k + 1)) ? 1.0f : 0.0f;
        directSm_ = s_.directPos;
        brng_ = Rng(0xB0BB1E5u);
        for (auto& r : driftRnd_) for (auto& q : r) q.reset();
        whine_[0] = QuadOsc{}; whine_[1] = QuadOsc{};
        sagEnv_ = 0.0f; crackleLeft_ = 0; crackleWait_ = 0; crackleEnv_ = 0.0f;
    }

    void set(const Settings& s)
    {
        s_ = s;
        lockPending_ = s.lockCycles >= 0.0;
    }

    // For tests and the skin
    double phase() const { return phase_; }
    float rateHzNow() const { return rate_; }
    float stageHz(int c, int k) const { return ch_[c].hz[k]; }
    float sweepHz(int c) const { return ch_[c].hz[0]; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        int i = 0;
        while (i < n)
        {
            const int m = std::min(kCtl, n - i);
            control();
            for (int k = 0; k < m; ++k, ++i)
            {
                const float xl = inL[i], xr = inR[i];
                phase_ += phInc_;
                if (phase_ >= 1.0) phase_ -= std::floor(phase_);
                gS_ += (gT_ - gS_) * knobA_;
                if (gT_ == 0.0f && gS_ < 1e-6f) gS_ = 0.0f;
                for (int q = 0; q < 3; ++q) tapG_[q] += (tapT_[q] - tapG_[q]) * tapA_;
                if (s_.direct) directSm_ += (s_.directPos - directSm_) * 0.002f;
                const float yl = channel(0, xl, (float)phase_);
                const float yr = channel(1, xr, spreadOn_ ? (float)wrap1(phase_ + spreadPh_) : (float)phase_);
                engageG_ += (engageT_ - engageG_) * engageCoef_;
                if (engageT_ == 0.0f && engageG_ < 1e-5f) engageG_ = 0.0f;   // bypass is the input, bit for bit
                if (engageT_ == 1.0f && engageG_ > 0.99999f) engageG_ = 1.0f;
                outL[i] = engageG_ == 0.0f ? xl : xl + engageG_ * (yl - xl);
                outR[i] = engageG_ == 0.0f ? xr : xr + engageG_ * (yr - xr);
            }
        }
    }

private:
    struct Ch
    {
        float z[kStagesMax] = {};          // the allpass stages' states
        float a[kStagesMax] = {};          // coefficient now (glides to aT over a control block)
        float aT[kStagesMax] = {};
        float da[kStagesMax] = {};
        float hz[kStagesMax] = {};         // corner frequencies of the last control block (tests, skin)
        float m1 = 0.0f, m2 = 0.0f;        // the slewed wave (two one-poles)
        float fbSig = 0.0f, fbLp = 0.0f, fbDc = 0.0f;
        Bq tone;
        float hold = 0.0f;
        void resetState()
        {
            for (int k = 0; k < kStagesMax; ++k) { z[k] = 0.0f; a[k] = aT[k] = da[k] = 0.0f; hz[k] = kCentreHz; }
            m1 = m2 = 0.0f; fbSig = fbLp = fbDc = 0.0f; tone = Bq{}; hold = 0.0f;
        }
    };

    static double wrap1(double p) { return p - std::floor(p); }

    // allpass coefficient for a corner at f (first-order: a = (t - 1) / (t + 1), t = tan(pi f / fs))
    float coef(float f) const
    {
        f = std::clamp(f, 8.0f, 0.42f * fs_);
        const float t = std::tan(kPi * f / fs_);
        return (t - 1.0f) / (t + 1.0f);
    }

    // ---- control rate: rate, phase lock, stage frequencies, filters, levels -------------------------------------
    void control()
    {
        const Settings& s = s_;
        const bool b = s.bend;
        double hz = s.periodSec > 0.0 ? 1.0 / s.periodSec : (double)rateHz(s.rate);
        if (b && s.bClk == 1) hz *= 0.125;
        if (b && s.bClk == 2) hz = std::min(1500.0, 30.0 + hz * 200.0);   // the brain's clock swapped: audio-rate PM
        rate_ = (float)hz;
        phInc_ = hz / (double)fs_;
        if (lockPending_)                                          // MPC song position, once per block
        {
            const double c = std::max(0.0, s.lockCycles);
            phase_ = c - std::floor(c);
            lockPending_ = false;
        }
        split_ = formSplit(s.form);
        spreadOn_ = s.spread > 0.0f;
        spreadPh_ = 0.5 * (double)n127(s.spread);
        gT_ = n127(s.mix);
        fb_ = feedFb(s.feed);
        for (int q = 0; q < 3; ++q) tapT_[q] = (s.stages == 2 * (q + 1)) ? 1.0f : 0.0f;
        if (s.stages != 2 && s.stages != 4 && s.stages != 6) tapT_[1] = 1.0f;
        slewNow_ = slewA_;
        if (b && s.bClk == 2) slewNow_ = std::max(slewA_, 1.0f - std::exp(-1.0f / (0.04f / rate_ * fs_)));
        engageT_ = s.engage ? 1.0f : 0.0f;
        engageCoef_ = 1.0f - std::exp(-1.0f / (0.010f * fs_));
        level_ = volumeGain(s.volume);
        if (s.tone != toneKey_)
        {
            toneKey_ = s.tone;
            toneC_ = bqLowpass(toneHz(s.tone), 0.6f, fs_);
        }
        toneOn_ = s.tone > 0.0f;
        // wet / dry power normalisation, and the loop's resonance (a little of it is taken back off the wet path)
        const float w = gT_, d = 1.0f - gT_;
        norm_ = std::pow(std::max(1e-6f, d * d + w * w), -0.30f);   // power-matched, 3 dB shy of it so the peaks stay down
        wetTrim_ = std::pow(1.0f - fb_ * fb_, 0.45f);
        // the sweep: each channel's stage corners from its slewed wave
        const float span = depthOct(s.depth);
        const float fc = centreHz(s.centre);
        // BENT
        bias_ = b && s.bBias > 0.0f ? n127(s.bBias) : 0.0f;
        drift_ = b && s.bDrift > 0.0f ? n127(s.bDrift) : 0.0f;
        whineAmt_ = b && s.bWhine > 0.0f ? n127(s.bWhine) : 0.0f;
        step_ = b && s.bStep > 0.0f ? n127(s.bStep) : 0.0f;
        sag_ = b && s.bSag > 0.0f ? n127(s.bSag) : 0.0f;
        crackle_ = b && s.bCrackle > 0.0f ? n127(s.bCrackle) : 0.0f;
        if (step_ > 0.0f) stepLevels_ = std::exp2(std::round(7.0f - 5.0f * step_));
        crackleStep();
        static const float kStagger[kStagesMax] = { 1.00f, 0.93f, 1.08f, 0.96f, 1.05f, 0.90f };
        for (int c = 0; c < 2; ++c)
        {
            Ch& h = ch_[c];
            const float pos = s.direct ? directSm_ : h.m2;
            const float oct = (pos - 0.5f) * span;
            const float base = fc * std::exp2(oct);
            if (drift_ > 0.0f)
                for (int k = 0; k < kStagesMax; ++k) driftNow_[c][k] = driftRnd_[c][k].step(brng_, 0.5f, 3.0f, fs_ / (float)kCtl);
            for (int k = 0; k < kStagesMax; ++k)
            {
                float f = base * kStagger[k];
                if (drift_ > 0.0f) f *= std::exp2(0.7f * drift_ * driftNow_[c][k]);
                h.hz[k] = f;
                h.aT[k] = coef(f);
                h.da[k] = (h.aT[k] - h.a[k]) * (1.0f / (float)kCtl);
            }
            if (whineAmt_ > 0.0f) whine_[c].setHz(std::clamp(2800.0f + 4200.0f * pos, 400.0f, 9000.0f), fs_);
        }
    }

    // BENT CRACKLE: a dirty pot: now and then a burst of scratch (rarer at low settings)
    void crackleStep()
    {
        crackleEnv_ = 0.0f;
        if (crackle_ <= 0.0f) return;
        const float blocksPerSec = fs_ / (float)kCtl;
        if (crackleLeft_ > 0)
        {
            const float u = 1.0f - (float)crackleLeft_ / (float)crackleLen_;
            crackleEnv_ = (1.0f - u) * (0.5f + 0.5f * brng_.uni());
            --crackleLeft_;
            return;
        }
        if (crackleWait_ > 0) { --crackleWait_; return; }
        crackleLen_ = std::max(1, (int)((0.004f + 0.04f * brng_.uni()) * blocksPerSec));
        crackleLeft_ = crackleLen_;
        crackleWait_ = (int)((0.05f + (2.5f - 2.3f * crackle_) * brng_.uni()) * blocksPerSec);
    }

    // BENT BIAS: a JFET stage starved of bias: lopsided, grainy
    float biasStage(float u) const
    {
        const float k = 1.0f + 3.0f * bias_, off = 0.22f * bias_;
        return (satR(u * k + off) - satR(off)) / (1.0f + 2.0f * bias_);
    }

    // ---- one channel, one sample -----------------------------------------------------------------------------------
    float channel(int c, float x, float ph)
    {
        Ch& h = ch_[c];
        // the wave, slewed
        float t = s_.direct ? directSm_ : waveAt(ph, split_, s_.shapeA, s_.shapeB);
        if (step_ > 0.0f) t = std::floor(t * stepLevels_ + 0.5f) / stepLevels_;      // BENT STEP
        h.m1 += (t - h.m1) * slewNow_;
        h.m2 += (h.m1 - h.m2) * slewNow_;
        // the chain
        float u = x + h.fbSig;
        if (bias_ > 0.0f) u = biasStage(u);
        float t2 = 0.0f, t4 = 0.0f;
        for (int k = 0; k < kStagesMax; ++k)
        {
            h.a[k] += h.da[k];
            const float y = h.a[k] * u + h.z[k];
            h.z[k] = u - h.a[k] * y;
            u = y;
            if (k == 1) t2 = u;
            else if (k == 3) { t4 = u; if (bias_ > 0.0f) u = biasStage(u); }
        }
        const float wet = tapG_[0] * t2 + tapG_[1] * t4 + tapG_[2] * u;
        // FEED: the output back to the input (soft-limited, darker, DC-free)
        const float fbs = fb_ * satR(wet);
        h.fbLp += (fbs - h.fbLp) * 0.55f;
        h.fbDc += (h.fbLp - h.fbDc) * dcA_;
        h.fbSig = h.fbLp - h.fbDc;
        float wv = wet;
        if (toneOn_) wv = h.tone.run(wv, toneC_);
        float y;
        if (gS_ == 0.0f) y = x;
        else y = (1.0f - gS_) * x + gS_ * wetTrim_ * wv;
        if (gS_ != 0.0f) y *= norm_;
        // BENT
        if (whineAmt_ > 0.0f) y += whineAmt_ * 0.03f * whine_[c].run();
        if (crackle_ > 0.0f && crackleEnv_ > 0.0f) y += crackleEnv_ * crackle_ * 0.10f * brng_.next();
        y *= level_;
        if (sag_ > 0.0f)                                                             // BENT SAG: the 18 V rail droops
        {
            const float a = std::fabs(y);
            sagEnv_ += (a - sagEnv_) * (a > sagEnv_ ? 0.01f : 0.0003f);
            y = satR(y * (1.0f + 0.8f * sag_) / (1.0f + 3.5f * sag_ * sagEnv_)) * (1.0f + 0.4f * sag_);
        }
        return ceilClip(y);
    }

    float fs_ = 48000.0f;
    Settings s_;
    Ch ch_[2];
    double phase_ = 0.0, phInc_ = 0.0, spreadPh_ = 0.0;
    float rate_ = 1.0f, split_ = 0.5f;
    bool spreadOn_ = false, lockPending_ = false, toneOn_ = false;
    float gS_ = 0.5f, gT_ = 0.5f, knobA_ = 0.001f, tapA_ = 0.002f;
    float tapG_[3] = { 0.0f, 1.0f, 0.0f }, tapT_[3] = { 0.0f, 1.0f, 0.0f };
    float fb_ = 0.0f, dcA_ = 0.001f, slewA_ = 0.01f, slewNow_ = 0.01f;
    float engageG_ = 1.0f, engageT_ = 1.0f, engageCoef_ = 0.002f;
    float level_ = 1.0f, norm_ = 1.0f, wetTrim_ = 1.0f, toneKey_ = -1.0f;
    float directSm_ = 0.0f;
    BqC toneC_;
    // BENT
    Rng brng_{ 0xB0BB1E5u };
    SmoothRnd driftRnd_[2][kStagesMax];
    float driftNow_[2][kStagesMax] = {};
    QuadOsc whine_[2];
    float bias_ = 0.0f, drift_ = 0.0f, whineAmt_ = 0.0f, step_ = 0.0f, sag_ = 0.0f, crackle_ = 0.0f, stepLevels_ = 128.0f;
    float sagEnv_ = 0.0f, crackleEnv_ = 0.0f;
    int crackleLeft_ = 0, crackleLen_ = 1, crackleWait_ = 0;
};

// ----------------------------------------------------------------------------------------------------------------
// Ramping (BOUNCE) and expression: moves the knobs whose left-bank dip switches are on, in the direction their
// right-bank dip says, over the range SWEEP picks.
// ----------------------------------------------------------------------------------------------------------------
class Ramper
{
public:
    void trigger() { rampPos_ = 0.0; phase_ = 0.0; }     // the pedal was engaged: ramp again from the start
    void reset() { phase_ = 0.0; rampPos_ = 0.0; }

    // Advances by dt seconds and returns the modulation position 0..1. Bounce: back and forth (a second, slow LFO);
    // otherwise one ramp from 0 to 1 that then holds.
    float advance(double dt, float rampKnob, bool bounce, bool running)
    {
        const double half = rampSec(rampKnob);
        if (!bounce)
        {
            if (running && rampPos_ < 1.0) rampPos_ = std::min(1.0, rampPos_ + dt / half);
            return (float)rampPos_;
        }
        if (running)
        {
            phase_ += dt / (2.0 * half);
            phase_ -= std::floor(phase_);
        }
        const float ph = (float)phase_;
        return ph < 0.5f ? 2.0f * ph : 2.0f - 2.0f * ph;   // triangle
    }

    // Where a knob sits for position w. SWEEP T: the range is knob..127, SWEEP B: 0..knob. RISE moves clockwise
    // through it as w goes 0 -> 1, FALL counter-clockwise. The knob is where the ramp starts or stops.
    static float apply(float knob, float w, bool sweepTop, bool rise)
    {
        const float lo = sweepTop ? knob : 0.0f, hi = sweepTop ? 127.0f : knob;
        return rise ? lo + (hi - lo) * w : hi - (hi - lo) * w;
    }

private:
    double phase_ = 0.0, rampPos_ = 0.0;
};

}  // namespace cnz
