// DSP tests for src/numbat_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
#include "numbat_engine.h"
#include "numbat_params.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <memory>
#include <vector>

using namespace cnz;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    std::unique_ptr<Engine> e{ new Engine() };
    std::vector<float> L, R;
    explicit Run(const Settings& s) { e->set(s); e->prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const Settings& s, const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a(B), b(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) { a[k] = f(i + k); b[k] = fr ? fr(i + k) : a[k]; }
            e->set(s);
            e->process(a.data(), b.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[i + k] = oa[k]; R[i + k] = ob[k]; }
        }
    }
    float rms(const std::vector<float>& x, int from, int to) const
    {
        double s = 0;
        for (int i = from; i < to; ++i) s += (double)x[i] * x[i];
        return (float)std::sqrt(s / std::max(1, to - from));
    }
    float rms(int from, int to) const { return std::sqrt(0.5f * (rms(L, from, to) * rms(L, from, to) + rms(R, from, to) * rms(R, from, to))); }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
    float peak() const
    {
        float p = 0;
        for (size_t i = 0; i < L.size(); ++i) p = std::max(p, std::max(std::fabs(L[i]), std::fabs(R[i])));
        return p;
    }
};

static float db(float a, float b) { return 20.0f * std::log10(std::max(a, 1e-9f) / std::max(b, 1e-9f)); }
static std::function<float(int)> sine(float hz, float amp = 0.25f) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }
static std::function<float(int)> noise(float amp = 0.25f)
{
    auto r = std::make_shared<Rng>(77u);
    return [=](int) { return amp * r->next(); };
}
// "Music": noise through a 1-pole low-pass at 1.5 kHz (most energy low, like a mix), RMS about 0.12
static std::function<float(int)> warmNoise(float amp = 0.9f)
{
    auto r = std::make_shared<Rng>(91u);
    auto lp = std::make_shared<float>(0.0f);
    const float a = 1.0f - std::exp(-2.0f * kPi * 1500.0f / FS);
    return [=](int) { *lp += (amp * r->next() - *lp) * a; return *lp; };
}
static float corr(const std::vector<float>& a, const std::vector<float>& b, size_t from = 0)
{
    double ma = 0, mb = 0; size_t n = std::min(a.size(), b.size());
    for (size_t i = from; i < n; ++i) { ma += a[i]; mb += b[i]; }
    ma /= (double)(n - from); mb /= (double)(n - from);
    double sab = 0, saa = 0, sbb = 0;
    for (size_t i = from; i < n; ++i) { sab += (a[i] - ma) * (b[i] - mb); saa += (a[i] - ma) * (a[i] - ma); sbb += (b[i] - mb) * (b[i] - mb); }
    return (float)(sab / std::sqrt(std::max(1e-20, saa * sbb)));
}

// Magnitude response of the static chain from its impulse response (naive DFT at nf log-spaced points).
static std::vector<float> response(Settings s, int nf, float f0, float f1)
{
    s.depth = 0;
    Run r(s);
    const int n = 32768;
    r.feed(n, [](int i) { return i == 4000 ? 0.5f : 0.0f; }, s);
    std::vector<float> h(r.L.begin() + 4000, r.L.end());
    std::vector<float> mag((size_t)nf);
    for (int k = 0; k < nf; ++k)
    {
        const double f = f0 * std::pow((double)f1 / f0, (double)k / (nf - 1)), w = 2.0 * 3.14159265358979 * f / FS;
        double re = 0, im = 0;
        for (int i = 0; i < (int)h.size(); ++i) { re += h[(size_t)i] * std::cos(w * i); im -= h[(size_t)i] * std::sin(w * i); }
        mag[(size_t)k] = (float)(std::sqrt(re * re + im * im) / 0.5);
    }
    return mag;
}

static int countNotches(const std::vector<float>& m)
{
    float mx = 0; for (float v : m) mx = std::max(mx, v);
    int n = 0;
    for (size_t i = 1; i + 1 < m.size(); ++i)
        if (m[i] < m[i - 1] && m[i] <= m[i + 1] && m[i] < 0.35f * mx) ++n;
    return n;
}

int main()
{
    const int N = (int)FS * 4;

    // --- 1. Bypass: the input, bit for bit ------------------------------------------------------------------------
    {
        Settings s; s.engage = false; s.feed = 127; s.bend = true; s.bBias = 127;
        std::vector<float> x((size_t)N); auto in = noise(0.5f); for (int i = 0; i < N; ++i) x[(size_t)i] = in(i);
        Run r(s); r.feed(N, [&](int i) { return x[(size_t)i]; }, s);
        bool same = true;
        for (int i = 0; i < N; ++i) if (r.L[i] != x[(size_t)i] || r.R[i] != x[(size_t)i]) { same = false; break; }
        CHECK(same, "bypass is not the input bit for bit");
    }

    // --- 2. MIX 0 = the dry signal, bit for bit (at unity VOLUME) --------------------------------------------------
    {
        Settings s; s.mix = 0; s.feed = 127; s.depth = 127; s.rate = 100;
        std::vector<float> x((size_t)N); auto in = noise(0.5f); for (int i = 0; i < N; ++i) x[(size_t)i] = in(i);
        Run r(s); r.feed(N, [&](int i) { return x[(size_t)i]; }, s);
        bool same = true;
        for (int i = 0; i < N; ++i) if (r.L[i] != x[(size_t)i] || r.R[i] != x[(size_t)i]) { same = false; break; }
        CHECK(same, "mix 0 is not the dry signal bit for bit");
    }

    // --- 3. Notches per stage count at MIX noon ------------------------------------------------------------------------
    for (int st : { 2, 4, 6 })
    {
        Settings s; s.mix = 63.5f; s.feed = 0; s.stages = st;
        const auto m = response(s, 360, 20.0f, 20000.0f);
        const int n = countNotches(m);
        std::printf("%d stages: %d notch(es)\n", st, n);
        CHECK(n == st / 2, "%d stages give %d notches, expected %d", st, n, st / 2);
    }

    // --- 4. Sweep range in Hz at DEPTH min / noon / max ----------------------------------------------------------------
    for (float dp : { 0.0f, 64.0f, 127.0f })
    {
        Settings s; s.depth = dp; s.rate = 60; s.shapeA = kTri; s.shapeB = kTri;
        Run r(s);
        float lo = 1e9f, hi = 0.0f;
        std::vector<float> a(B, 0.0f), oa(B), ob(B);
        for (int i = 0; i < (int)FS * 12; i += B)
        {
            r.e->set(s); r.e->process(a.data(), a.data(), oa.data(), ob.data(), B);
            if (i > (int)FS) { lo = std::min(lo, r.e->sweepHz(0)); hi = std::max(hi, r.e->sweepHz(0)); }
        }
        std::printf("depth %3.0f: first stage sweeps %.0f .. %.0f Hz\n", (double)dp, (double)lo, (double)hi);
        if (dp == 0.0f) CHECK(hi - lo < 2.0f, "depth 0 still sweeps");
        if (dp == 127.0f) CHECK(lo < 95.0f && hi > 3400.0f, "full depth range %.0f .. %.0f Hz", (double)lo, (double)hi);
    }

    // --- 5. RATE and the wave ----------------------------------------------------------------------------------------
    {
        CHECK(std::fabs(rateHz(0) - 0.03f) < 1e-4f && std::fabs(rateHz(127) - 10.0f) < 1e-3f, "rate range %.3f .. %.3f", (double)rateHz(0), (double)rateHz(127));
        std::printf("rate %.2f s .. %.2f Hz\n", 1.0 / (double)rateHz(0), (double)rateHz(127));
        Settings s; s.rate = 64;
        Run r(s); r.feed((int)FS, sine(300), s);
        CHECK(std::fabs(r.e->rateHzNow() - rateHz(64)) < 1e-4f, "rate");
        CHECK(std::fabs(r.e->phase() - std::fmod((double)rateHz(64), 1.0)) < 0.01, "phase after 1 s");
        CHECK(std::fabs(waveAt(0.5f, 0.5f, kSine, kSine) - 1.0f) < 1e-4f && std::fabs(waveAt(0.0f, 0.5f, kSine, kSine)) < 1e-4f, "wave ends");
        CHECK(std::fabs(waveAt(0.25f, 0.5f, kTri, kTri) - 0.5f) < 1e-4f, "triangle mid");
        CHECK(waveAt(0.01f, 0.5f, kSquare, kSquare) == 1.0f && waveAt(0.51f, 0.5f, kSquare, kSquare) == 0.0f, "square halves");
        // FORM: the rise's share of the cycle at CCW / noon / CW
        std::printf("FORM rise fraction: %.2f / %.2f / %.2f\n", (double)formSplit(0), (double)formSplit(64), (double)formSplit(127));
        CHECK(std::fabs(formSplit(0) - 0.05f) < 1e-4f && std::fabs(formSplit(64) - 0.5f) < 1e-4f && std::fabs(formSplit(127) - 0.95f) < 1e-4f, "form");
        // SPREAD: the right channel's sweep runs half a cycle behind at full
        Settings w; w.spread = 127; w.depth = 127; w.rate = 100;
        Run q(w); q.feed(N, noise(), w);
        CHECK(corr(q.L, q.R, 9600) < 0.9f, "spread 127: the sides are still the same (corr %.3f)", (double)corr(q.L, q.R, 9600));
        Settings m; m.spread = 0;
        Run z(m); z.feed(N, noise(), m);
        CHECK(corr(z.L, z.R, 9600) > 0.9999f, "spread 0: the sides differ");
    }

    // --- 6. FEED at max stays bounded: 60 s, every stage count, wet and noon ---------------------------------------
    for (int st : { 2, 4, 6 })
        for (float mixv : { 63.5f, 127.0f })
        {
            Settings s; s.feed = 127; s.stages = st; s.mix = mixv; s.depth = 40; s.rate = 30;
            Run r(s); r.feed((int)FS * 60, warmNoise(0.9f), s);
            std::printf("feed 127, %d stages, mix %.0f: peak %.3f over 60 s\n", st, (double)mixv, (double)r.peak());
            CHECK(r.finite(), "feed 127 (%d stages): not finite or over 1", st);
            CHECK(r.peak() < 0.95f, "feed 127 (%d stages, mix %.0f): peak %.3f", st, (double)mixv, (double)r.peak());
        }

    // --- 7. MIX max: 100 % wet, a pure phase vibrato ------------------------------------------------------------------
    {
        Settings s; s.mix = 127; s.feed = 0; s.depth = 0; s.stages = 4;
        Run r(s); r.feed(N, noise(), s);
        const float g = db(r.rms(9600, N), 0.25f / std::sqrt(3.0f));
        std::printf("mix 127 (static, no feedback): %+.2f dB vs the input (an allpass is flat)\n", (double)g);
        CHECK(std::fabs(g) < 0.3f, "all-wet level %+.2f dB", (double)g);
        // pitch wobble: 1 kHz sine, instantaneous frequency from zero crossings
        auto wobble = [&](float depth) {
            Settings v; v.mix = 127; v.feed = 0; v.depth = depth; v.rate = 70; v.stages = 6; v.centre = 100;
            Run q(v); q.feed(N, sine(1000.0f, 0.5f), v);
            std::vector<float> per;
            int last = -1;
            for (int i = 9601; i < N; ++i)
                if (q.L[i - 1] < 0.0f && q.L[i] >= 0.0f) { if (last >= 0) per.push_back((float)(i - last)); last = i; }
            float lo = 1e9f, hi = 0.0f; for (float p : per) { lo = std::min(lo, p); hi = std::max(hi, p); }
            return (hi - lo) / 48.0f;                       // spread of the period, in cents-ish (fraction of 48 samples)
        };
        const float wv = wobble(127), w0 = wobble(0);
        std::printf("vibrato: period spread %.4f (depth 127) vs %.4f (depth 0), period 48 samples\n", (double)wv, (double)w0);
        CHECK(wv > 0.02f && wv > 4.0f * w0 + 1e-4f, "no measurable pitch modulation at mix 127");
    }

    // --- 8. Bend Off is the stock pedal, bit for bit ------------------------------------------------------------------
    for (int shape = 0; shape < 3; ++shape)
        for (int st : { 2, 4, 6 })
        {
            Settings a; a.shapeA = shape; a.shapeB = 2 - shape; a.stages = st; a.feed = 100; a.depth = 110; a.rate = 80; a.spread = 64; a.tone = 30;
            Settings b = a; b.bBias = 90; b.bDrift = 127; b.bWhine = 127; b.bStep = 99; b.bSag = 127; b.bCrackle = 127; b.bClk = 2;
            Run ra(a), rb(b);
            ra.feed(N, noise(), a); rb.feed(N, noise(), b);
            bool same = true;
            for (int i = 0; i < N; ++i) if (ra.L[i] != rb.L[i] || ra.R[i] != rb.R[i]) { same = false; break; }
            CHECK(same, "Bend Off is not the stock output (shape %d stages %d)", shape, st);
            Settings c = a; c.bend = true;
            Run rc(c); rc.feed(N, noise(), c);
            bool same2 = true;
            for (int i = 0; i < N; ++i) if (ra.L[i] != rc.L[i] || ra.R[i] != rc.R[i]) { same2 = false; break; }
            CHECK(same2, "Bend On at zero is not the stock output");
        }

    // --- 9. Bends, each at full and all together: bounded, and they do something ---------------------------------------
    {
        Settings base; base.feed = 90; base.depth = 90; base.rate = 70;
        Run ref(base); ref.feed(N, noise(0.5f), base);
        const char* names[7] = { "Bias", "Drift", "Whine", "Step", "Sag", "Crackle", "Clk Audio" };
        for (int k = 0; k < 7; ++k)
        {
            Settings s = base; s.bend = true;
            float* knobs[6] = { &s.bBias, &s.bDrift, &s.bWhine, &s.bStep, &s.bSag, &s.bCrackle };
            if (k < 6) *knobs[k] = 127; else s.bClk = 2;
            Run r(s); r.feed(N, noise(0.5f), s);
            CHECK(r.finite(), "bend %s at full: not finite or over 1", names[k]);
            double diff = 0;
            for (int i = 9600; i < N; ++i) diff += std::fabs(r.L[i] - ref.L[i]);
            CHECK(diff / (N - 9600) > 1e-3, "bend %s does nothing", names[k]);
        }
        for (int cap = 0; cap < 3; ++cap)
        {
            Settings s = base; s.bend = true; s.feed = 127; s.bClk = cap;
            s.bBias = 127; s.bDrift = 127; s.bWhine = 127; s.bStep = 127; s.bSag = 127; s.bCrackle = 127; s.shapeA = kSquare;
            Run r(s); r.feed(N, noise(0.9f), s);
            CHECK(r.finite(), "bends at full, clk %d: not finite or over 1", cap);
        }
    }

    // --- 10. Stage count changes glide (no click) ------------------------------------------------------------------------
    {
        Settings s; s.mix = 127; s.depth = 0; s.feed = 0; s.stages = 2;
        Run r(s);
        std::vector<float> x((size_t)N);
        float worst = 0.0f;
        std::vector<float> a(B), oa(B), ob(B);
        float prev = 0.0f; int idx = 0;
        for (int i = 0; i < (int)FS * 2; i += B)
        {
            if (i == (int)FS) s.stages = 6;
            for (int k = 0; k < B; ++k) a[k] = 0.3f * std::sin(2.0f * kPi * 300.0f * (float)(idx++) / FS);
            r.e->set(s); r.e->process(a.data(), a.data(), oa.data(), ob.data(), B);
            for (int k = 0; k < B; ++k) { if (i > 4800) worst = std::max(worst, std::fabs(oa[k] - prev)); prev = oa[k]; }
        }
        std::printf("stage change: largest sample step %.3f (a 300 Hz sine of 0.3 steps at most %.3f)\n", (double)worst, (double)(0.3f * 2 * kPi * 300 / FS));
        CHECK(worst < 0.08f, "stage change clicks: %.3f", (double)worst);
    }

    // --- 11. Ramper ---------------------------------------------------------------------------------------------------------
    {
        Ramper rp; rp.trigger();
        float w = 0.0f;
        for (int i = 0; i < 100; ++i) w = rp.advance(0.01, 127.0f, false, true);   // 0.1 s ramp, 1 s run
        CHECK(std::fabs(w - 1.0f) < 1e-6f, "ramp and hold");
        CHECK(Ramper::apply(40, 0, true, true) == 40 && Ramper::apply(40, 1, true, true) == 127, "sweep top rise");
        CHECK(Ramper::apply(40, 0, false, false) == 40 && Ramper::apply(40, 1, false, false) == 0, "sweep bottom fall");
    }

    // --- 12. VOLUME: unity at 58, +12 dB at 127 ------------------------------------------------------------------------------
    {
        CHECK(volumeGain(58) == 1.0f, "unity");
        CHECK(std::fabs(20.0f * std::log10(volumeGain(127)) - 12.0f) < 0.01f, "max volume %.2f dB", (double)(20.0f * std::log10(volumeGain(127))));
        CHECK(volumeGain(0) == 0.0f && volumeGain(30) < 0.3f, "volume floor");
        std::printf("volume: 0 -> %.3f, 30 -> %.3f, 58 -> 1, 127 -> %.2f\n", (double)volumeGain(0), (double)volumeGain(30), (double)volumeGain(127));
    }

    // --- 13. Fuzz: random settings every block, 20 s ------------------------------------------------------------------------
    {
        Rng rr(4242u);
        Settings s; Run r(s);
        const int n = (int)FS * 20;
        std::vector<float> a(B), bb(B), oa(B), ob(B);
        bool ok = true;
        auto in = noise(0.8f);
        for (int i = 0; i < n; i += B)
        {
            auto u = [&] { return rr.uni() * 127.0f; };
            if (rr.uni() < 0.3f)
            {
                s.volume = u(); s.feed = u(); s.mix = u(); s.rate = u(); s.depth = u(); s.form = u();
                s.spread = u(); s.tone = rr.uni() < 0.5f ? 0.0f : u(); s.centre = u();
                s.shapeA = (int)(rr.uni() * 2.99f); s.shapeB = (int)(rr.uni() * 2.99f);
                s.stages = 2 * (1 + (int)(rr.uni() * 2.99f));
                s.engage = rr.uni() < 0.85f; s.bend = rr.uni() < 0.5f;
                s.bBias = u(); s.bDrift = u(); s.bWhine = u(); s.bStep = u(); s.bSag = u(); s.bCrackle = u(); s.bClk = (int)(rr.uni() * 2.99f);
                s.periodSec = rr.uni() < 0.3f ? 0.02 + rr.uni() : 0.0;
                s.lockCycles = rr.uni() < 0.2f ? rr.uni() * 1000.0 : -1.0;
                s.direct = rr.uni() < 0.1f; s.directPos = rr.uni();
            }
            for (int k = 0; k < B; ++k) { a[k] = in(i + k); bb[k] = in(i + k + 7); }
            r.e->set(s);
            r.e->process(a.data(), bb.data(), oa.data(), ob.data(), B);
            for (int k = 0; k < B; ++k) if (!std::isfinite(oa[k]) || !std::isfinite(ob[k]) || std::fabs(oa[k]) > 1.0001f || std::fabs(ob[k]) > 1.0001f) ok = false;
        }
        CHECK(ok, "fuzz: output not finite or over 1");
    }

    // --- 14. Level: the defaults against bypass (noise) ------------------------------------------------------------------------
    {
        Settings s; s.engage = false;
        Run by(s); by.feed(N, warmNoise(), s);
        s.engage = true;
        Run r(s); r.feed(N, warmNoise(), s);
        const float g = db(r.rms(9600, N), by.rms(9600, N));
        std::printf("Init vs bypass (warm noise): %+.2f dB\n", (double)g);
        for (int st : { 2, 4, 6 })
            for (float fd : { 0.0f, 56.0f, 100.0f, 127.0f })
                for (float mx : { 20.0f, 63.5f, 127.0f })
                {
                    Settings m; m.stages = st; m.feed = fd; m.mix = mx;
                    Run q(m); q.feed(N, warmNoise(), m);
                    std::printf("  %d stages feed %3.0f mix %3.0f: %+.2f dB vs bypass\n", st, (double)fd, (double)mx, (double)db(q.rms(9600, N), by.rms(9600, N)));
                }
        CHECK(g > -2.0f && g < 2.5f, "Init level %+.2f dB", (double)g);
    }

    // --- 15. CPU ---------------------------------------------------------------------------------------------------------------
    {
        Settings s; s.spread = 64; s.feed = 90; s.stages = 6; s.tone = 40; s.bend = true; s.bDrift = 60; s.bWhine = 30;
        Run r(s);
        const int n = (int)FS * 30;
        std::vector<float> a(B, 0.1f), bb(B, 0.1f), oa(B), ob(B);
        const auto t0 = std::chrono::steady_clock::now();
        for (int i = 0; i < n; i += B) r.e->process(a.data(), bb.data(), oa.data(), ob.data(), B);
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("CPU: %.2f %% of one core (6 stages, spread, feed, tone, two bends) on this computer\n", 100.0 * sec / 30.0);
    }

    std::printf(fails ? "\n%d FAILED\n" : "\nall DSP tests passed\n", fails);
    return fails ? 1 : 0;
}
