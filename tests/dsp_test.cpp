// DSP tests for src/ds_engine.h (no plugin framework). Build: python tools/run_tests.py (or tools/build_all.py).
//
// Measures the core effect (RT60 vs DECAY, pitch intervals in cents, CRUSH rate / drive, FILTER response, stereo
// SPREAD correlation, HOLD level stability, engage click), checks the dry path and Bend Off, renders every factory
// program, stresses every mode with random parameters, and prints the CPU figure.
#include "ds_map.h"

#include <chrono>
#include <cmath>
#include <cstdio>
#include <functional>
#include <vector>

using namespace dse;
using ds::kDef;
static int fails = 0;
#define CHECK(c, ...) do { if (!(c)) { ++fails; std::printf("FAIL line %d: ", __LINE__); std::printf(__VA_ARGS__); std::printf("\n"); } } while (0)

static const float FS = 48000.0f;
static const int B = 128;

struct Run
{
    Engine e;
    std::vector<float> L, R;
    Run() { e.prepare(FS); }
    void feed(int n, const std::function<float(int)>& f, const std::function<Settings(int)>& g, const std::function<float(int)>& fr = nullptr)
    {
        L.assign((size_t)n, 0.0f); R.assign((size_t)n, 0.0f);
        std::vector<float> a(B), b(B), oa(B), ob(B);
        for (int i = 0; i < n; i += B)
        {
            const int m = std::min(B, n - i);
            for (int k = 0; k < m; ++k) { a[k] = f(i + k); b[k] = fr ? fr(i + k) : a[k]; }
            e.set(g(i));
            e.process(a.data(), b.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) { L[i + k] = oa[k]; R[i + k] = ob[k]; }
        }
    }
    void feed(int n, const std::function<float(int)>& f, const Settings& s) { feed(n, f, [&](int) { return s; }); }
    float rms(int from, int to) const
    {
        double s = 0; int c = 0;
        for (int i = from; i < to && i < (int)L.size(); ++i) { s += (double)L[i] * L[i] + (double)R[i] * R[i]; c += 2; }
        return (float)std::sqrt(s / std::max(1, c));
    }
    bool finite(float lim = 1.0001f) const
    {
        for (size_t i = 0; i < L.size(); ++i)
            if (!std::isfinite(L[i]) || !std::isfinite(R[i]) || std::fabs(L[i]) > lim || std::fabs(R[i]) > lim) return false;
        return true;
    }
};

static Settings wet()   // wet only, so the measurement sees the reverb alone
{
    Settings s = ds::toSettings(kDef);
    s.mix = 127; s.volume = 64; s.decay = 70;
    return s;
}
static uint32_t rs = 12345u;
static float rnd() { rs ^= rs << 13; rs ^= rs >> 17; rs ^= rs << 5; return (float)(rs & 0xFFFFFF) / 16777216.0f * 2.0f - 1.0f; }
static float hashNoise(int i)
{
    uint32_t x = (uint32_t)i * 2654435761u; x ^= x >> 15; x *= 2246822519u; x ^= x >> 13; x *= 3266489917u; x ^= x >> 16;
    return (float)(x & 0xFFFF) / 32768.0f - 1.0f;
}
static std::function<float(int)> noiseBurst(int start, int len, float amp)
{
    return [=](int i) { return (i < start || i >= start + len) ? 0.0f : amp * hashNoise(i); };
}
static std::function<float(int)> sine(float hz, float amp) { return [=](int i) { return amp * std::sin(2.0f * kPi * hz * (float)i / FS); }; }

static double goertzel(const std::vector<float>& x, int from, int to, double hz)
{
    const double w = 2.0 * 3.14159265358979 * hz / FS, c = 2.0 * std::cos(w);
    double s0 = 0, s1 = 0, s2 = 0;
    for (int i = from; i < to; ++i) { s0 = x[(size_t)i] + c * s1 - s2; s2 = s1; s1 = s0; }
    return (s1 * s1 + s2 * s2 - c * s1 * s2) / std::max(1, to - from);
}
// power-weighted mean frequency in a band (the two-tap shifter's window sidebands are symmetric about the true pitch)
[[maybe_unused]] static double centroidHz(const std::vector<float>& x, int from, int to, double lo, double hi, double step)
{
    double sw = 0, sp = 0;
    for (double f = lo; f <= hi; f += step) { const double p = goertzel(x, from, to, f); sw += p * f; sp += p; }
    return sw / std::max(1e-30, sp);
}
// mean power over a band (log-spaced bins), a steadier reading for noise than one bin
static double bandPow(const std::vector<float>& x, int from, int to, double hz)
{
    double s = 0; int c = 0;
    for (double k = 0.88; k <= 1.14; k *= 1.03) { s += goertzel(x, from, to, hz * k); ++c; }
    return s / c;
}
static double peakHz(const std::vector<float>& x, int from, int to, double lo, double hi, double step)
{
    double best = 0, bp = -1;
    for (double f = lo; f <= hi; f += step) { const double p = goertzel(x, from, to, f); if (p > bp) { bp = p; best = f; } }
    return best;
}

int main()
{
    std::printf("== Dead Starz DSP tests\n");

    // ---- 1. RT60 vs DECAY (impulse, wet only, filter noon): Schroeder backward integration, T20 extrapolated to 60 dB
    {
        std::printf("RT60 vs DECAY (T20 x 3, seconds):");
        const float dec[] = { 20, 45, 70, 95, 115 };
        double prev = 0;
        for (float d : dec)
        {
            Run r; Settings s = wet(); s.decay = d;
            const int n = (int)(FS * 40.0f);
            r.feed(n, [](int i) { return i == 0 ? 1.0f : 0.0f; }, s);
            std::vector<double> e((size_t)n + 1, 0.0);
            for (int i = n - 1; i >= 0; --i) e[(size_t)i] = e[(size_t)i + 1] + (double)r.L[(size_t)i] * r.L[(size_t)i] + (double)r.R[(size_t)i] * r.R[(size_t)i];
            // find -5 dB and -25 dB points of the integrated decay curve
            int a = -1, b = -1;
            for (int i = 0; i < n; ++i)
            {
                const double db = 10.0 * std::log10(e[(size_t)i] / e[0] + 1e-30);
                if (a < 0 && db <= -5.0) a = i;
                if (b < 0 && db <= -25.0) { b = i; break; }
            }
            const double rt = (a >= 0 && b > a) ? 3.0 * (b - a) / FS : -1.0;
            std::printf(" %g->%.2f (target %.2f)", d, rt, rt60Sec(d));
            CHECK(rt > prev * 0.99, "RT60 not monotonic at decay %g", d);
            if (rt > 0) prev = rt;
        }
        std::printf("\n");
    }

    // ---- 2. pitch intervals: steady sine, short decay so the tail is one pass; the dominant frequency of each channel
    {
        // The shifters are delay lines with sin^4 windows (W = 2048 samples at 48 kHz). A pure tone whose frequency is not a
        // whole number of cycles per window gets a phase step at every wrap and the line smears by up to fs/2W = 11.7 Hz;
        // 468.75 Hz = 20 cycles per window, so the test sees the true interval. Music (broadband) is not affected.
        const double F0 = 468.75;
        std::printf("pitch (strongest line of a 468.75 Hz sine's wet; both knobs equal; cents error vs target):\n");
        struct T { float knob; float semis; };
        const T ts[] = { { 122, 12 }, { 101, 7 }, { 6, -12 }, { 36, -5 }, { 127, 24 }, { 0, -24 }, { 69, 0.25f }, { 59, -0.25f } };
        for (const T& t : ts)
        {
            Run r; Settings s = wet(); s.pitch1 = s.pitch2 = t.knob; s.decay = 4;
            r.feed((int)(FS * 4.0f), sine((float)F0, 0.3f), s);
            const double target = F0 * std::pow(2.0, t.semis / 12.0);
            const double fL = peakHz(r.L, (int)(FS * 2.0f), (int)(FS * 4.0f), target * 0.9, target * 1.1, target * 0.0008);
            const double fR = peakHz(r.R, (int)(FS * 2.0f), (int)(FS * 4.0f), target * 0.9, target * 1.1, target * 0.0008);
            const double cl = 1200.0 * std::log2(fL / target), cr = 1200.0 * std::log2(fR / target);
            std::printf("  knob %3g (%+.2f st): L %.1f Hz (%+.1f ct)  R %.1f Hz (%+.1f ct)\n", t.knob, t.semis, fL, cl, fR, cr);
            CHECK(std::fabs(cl) < 30.0 && std::fabs(cr) < 30.0, "pitch %g off by %.1f / %.1f cents", t.knob, cl, cr);
        }
        // the two sides are independent: PITCH 1 only
        {
            Run r; Settings s = wet(); s.pitch1 = 122; s.pitch2 = 64; s.decay = 4; s.spread = 127;
            r.feed((int)(FS * 4.0f), sine((float)F0, 0.3f), s);
            const double pl880 = goertzel(r.L, (int)(FS * 2.0f), (int)(FS * 4.0f), (2*F0)), pl440 = goertzel(r.L, (int)(FS * 2.0f), (int)(FS * 4.0f), F0);
            const double pr880 = goertzel(r.R, (int)(FS * 2.0f), (int)(FS * 4.0f), (2*F0)), pr440 = goertzel(r.R, (int)(FS * 2.0f), (int)(FS * 4.0f), F0);
            std::printf("  PITCH 1 +12 only: L octave/fundamental = %.1f dB, R octave/fundamental = %.1f dB\n", 10 * std::log10(pl880 / pl440 + 1e-30), 10 * std::log10(pr880 / pr440 + 1e-30));
        }
    }

    // ---- 3. CRUSH: rate reduction shows as the image of a sine about the held rate (crush 0 = 1/16 of 48 kHz = 3 kHz)
    {
        std::printf("CRUSH: ");
        const double f0 = 500.0;
        for (float c : { 64.0f, 32.0f, 0.0f })
        {
            Run r; Settings s = wet(); s.crush = c; s.decay = 40;
            r.feed((int)(FS * 3.0f), sine((float)f0, 0.2f), s);
            const double rate = c >= 64 ? FS : FS * std::pow(0.0625, (0.48 - c / 127.0) / 0.48);
            const double pf = goertzel(r.L, (int)FS, (int)(FS * 3.0f), f0), pim = goertzel(r.L, (int)FS, (int)(FS * 3.0f), rate - f0 > 20000 ? 23000 : rate - f0);
            std::printf("[crush %g: rate %.0f Hz, image/fundamental %.1f dB] ", c, rate, 10 * std::log10(pim / pf + 1e-30));
            if (c == 0.0f) CHECK(10 * std::log10(pim / pf + 1e-30) > -22.0, "no sample-rate image at crush 0");
            if (c == 64.0f) CHECK(10 * std::log10(pim / pf + 1e-30) < -40.0, "image at noon");
        }
        const float cv[] = { 127, 100, 82 };
        std::printf("\n       drive: wet peak vs clean");
        for (float c : cv)
        {
            Run q; Settings t = wet(); t.crush = c; t.decay = 60;
            q.feed((int)(FS * 2.0f), sine(300.0f, 0.1f), t);
            float pk = 0; for (int i = (int)FS; i < (int)(FS * 2.0f); ++i) pk = std::max(pk, std::fabs(q.L[(size_t)i]));
            Run q0; Settings t0 = wet(); t0.decay = 60; q0.feed((int)(FS * 2.0f), sine(300.0f, 0.1f), t0);
            float pk0 = 0; for (int i = (int)FS; i < (int)(FS * 2.0f); ++i) pk0 = std::max(pk0, std::fabs(q0.L[(size_t)i]));
            std::printf(" [%g: %+.1f dB]", c, 20 * std::log10(pk / std::max(1e-9f, pk0)));
        }
        std::printf("\n");
    }

    // ---- 4. FILTER response: wet noise through the engine, band power relative to noon
    {
        std::printf("FILTER (wet noise, power vs noon in dB at 60 / 250 / 1k / 4k / 8k Hz):\n");
        const double hz[] = { 60, 250, 1000, 4000, 8000 };
        Run ref; Settings s = wet(); s.decay = 60;
        ref.feed((int)(FS * 6.0f), noiseBurst(0, (int)(FS * 6.0f), 0.2f), s);
        double p0[5];
        for (int k = 0; k < 5; ++k) p0[k] = bandPow(ref.L, (int)(FS * 2.0f), (int)(FS * 6.0f), hz[k]);
        for (float f : { 0.0f, 20.0f, 40.0f, 90.0f, 110.0f, 127.0f })
        {
            Run r; Settings t = s; t.filter = f;
            r.feed((int)(FS * 6.0f), noiseBurst(0, (int)(FS * 6.0f), 0.2f), t);
            std::printf("  filter %3g (LP %.0f Hz, HP %.0f Hz):", f, filterMap(f).lp, filterMap(f).hp);
            for (int k = 0; k < 5; ++k) std::printf(" %+6.1f", 10 * std::log10(bandPow(r.L, (int)(FS * 2.0f), (int)(FS * 6.0f), hz[k]) / p0[k] + 1e-30));
            std::printf("\n");
        }
        Run r; Settings t = s; t.filter = 0;
        r.feed((int)(FS * 6.0f), noiseBurst(0, (int)(FS * 6.0f), 0.2f), t);
        CHECK(r.rms((int)(FS * 4.0f), (int)(FS * 6.0f)) < 0.002f, "filter fully down still lets signal through");
    }

    // ---- 5. SPREAD: L/R correlation of the wet (mono noise in, stereo routing)
    {
        std::printf("SPREAD (L/R correlation): ");
        for (float sp : { 127.0f, 96.0f, 64.0f, 32.0f, 0.0f })
        {
            Run r; Settings s = wet(); s.spread = sp; s.decay = 80;
            r.feed((int)(FS * 4.0f), noiseBurst(0, (int)(FS * 4.0f), 0.2f), s);
            double sl = 0, sr = 0, sx = 0;
            for (int i = (int)FS; i < (int)(FS * 4.0f); ++i) { sl += (double)r.L[(size_t)i] * r.L[(size_t)i]; sr += (double)r.R[(size_t)i] * r.R[(size_t)i]; sx += (double)r.L[(size_t)i] * r.R[(size_t)i]; }
            const double c = sx / std::sqrt(sl * sr + 1e-30);
            std::printf(" %g->%+.2f", sp, c);
            if (sp == 64.0f) CHECK(c > 0.95, "mono spread not mono: %.3f", c);
        }
        std::printf("\n");
        // swapped: with an input only on the left, spread 0 puts the reverb's left half on the right
        Run a, b; Settings s = wet(); s.decay = 70;
        s.spread = 127; a.feed((int)(FS * 2.0f), noiseBurst(0, 4800, 0.4f), [&](int) { return s; }, [](int) { return 0.0f; });
        s.spread = 0; b.feed((int)(FS * 2.0f), noiseBurst(0, 4800, 0.4f), [&](int) { return s; }, [](int) { return 0.0f; });
        // the same settings from a fresh engine: spread 0 is the exact left/right swap of spread 127
        double e = 0; for (size_t i = 0; i < a.L.size(); ++i) e += std::fabs(a.L[i] - b.R[i]) + std::fabs(a.R[i] - b.L[i]);
        CHECK(e < 1e-2, "spread 0 is not the exact swap of spread 127 (err %.5f)", e);
    }

    // ---- 6. dry path and bypass
    {
        Run r; Settings s = ds::toSettings(kDef); s.mix = 0;
        r.feed((int)(FS * 2.0f), sine(330.0f, 0.5f), s);
        double err = 0; for (int i = 0; i < (int)(FS * 2.0f); ++i) err = std::max(err, (double)std::fabs(r.L[(size_t)i] - 0.5f * std::sin(2.0f * kPi * 330.0f * (float)i / FS)));
        std::printf("MIX 0 dry exact: max error %.2e\n", err);
        CHECK(err == 0.0, "mix 0 is not bit-exact dry");
        Run q; Settings t = ds::toSettings(kDef); t.engage = false; t.trails = false;
        q.feed((int)(FS * 2.0f), sine(330.0f, 0.5f), t);
        double e2 = 0; for (int i = (int)(FS * 0.5f); i < (int)(FS * 2.0f); ++i) e2 = std::max(e2, (double)std::fabs(q.L[(size_t)i] - 0.5f * std::sin(2.0f * kPi * 330.0f * (float)i / FS)));
        std::printf("bypass (trails off) dry exact after the fade: max error %.2e\n", e2);
        CHECK(e2 < 1e-6, "bypass not dry");
        // trails: engaged, then bypass, the tail keeps ringing
        Run tr; Settings u = ds::toSettings(kDef); u.decay = 90; u.mix = 127;
        tr.feed((int)(FS * 4.0f), noiseBurst(0, 9600, 0.3f), [&](int i) { Settings x = u; x.engage = i < (int)(FS * 0.5f); return x; });
        const float tail = tr.rms((int)(FS * 1.0f), (int)(FS * 1.5f));
        Run nt; Settings w = u; w.trails = false;
        nt.feed((int)(FS * 4.0f), noiseBurst(0, 9600, 0.3f), [&](int i) { Settings x = w; x.engage = i < (int)(FS * 0.5f); return x; });
        std::printf("trails on: tail rms %.4f after bypass; trails off: %.6f\n", tail, nt.rms((int)(FS * 1.0f), (int)(FS * 1.5f)));
        CHECK(tail > 0.002f, "trails: no tail");
        CHECK(nt.rms((int)(FS * 1.0f), (int)(FS * 1.5f)) < 1e-4f, "no trails: tail still audible");
        // click at engage: biggest sample step vs the input's own
        Run ck; Settings k = ds::toSettings(kDef); k.mix = 127; k.engage = false;
        ck.feed((int)(FS * 2.0f), sine(200.0f, 0.4f), [&](int i) { Settings x = k; x.engage = i >= (int)(FS * 0.5f); return x; });
        float mx = 0; for (int i = 1; i < (int)(FS * 2.0f); ++i) mx = std::max(mx, std::fabs(ck.L[(size_t)i] - ck.L[(size_t)i - 1]));
        std::printf("engage click: max sample step %.4f (input's own: %.4f)\n", mx, 0.4f * 2.0f * kPi * 200.0f / FS);
        CHECK(mx < 0.06f, "engage click");
    }

    // ---- 7. HOLD: level stability over 10 s, input gated
    {
        Run r; Settings s = wet(); s.decay = 60; s.filter = 64;
        r.feed((int)(FS * 14.0f), [](int i) { return i < 12000 ? 0.3f * (std::sin(2.0f * kPi * 220.0f * (float)i / FS) + std::sin(2.0f * kPi * 330.0f * (float)i / FS)) : 0.0f; }, [&](int i) { Settings x = s; x.aux = i >= (int)(FS * 1.0f); x.auxFn = 1; return x; });
        const float a = r.rms((int)(FS * 3.0f), (int)(FS * 4.0f)), b = r.rms((int)(FS * 12.0f), (int)(FS * 13.0f));
        std::printf("HOLD: rms at 3 s %.4f, at 12 s %.4f (%.2f dB)\n", a, b, 20 * std::log10(b / std::max(1e-9f, a)));
        CHECK(a > 0.001f && std::fabs(20 * std::log10(b / a)) < 3.0f, "hold level drifts");
        // new input after the hold has started is not heard
        Run h2; h2.feed((int)(FS * 4.0f), [&](int i) { return i < 9600 ? 0.0f : (i > (int)(FS * 2.0f) && i < (int)(FS * 2.0f) + 9600 ? 0.4f * rnd() : 0.0f); },
                        [&](int) { Settings x = s; x.aux = true; x.auxFn = 1; return x; });
        std::printf("HOLD blocks new input: rms with burst during hold %.6f\n", h2.rms((int)(FS * 2.0f), (int)(FS * 3.0f)));
        CHECK(h2.rms((int)(FS * 2.0f), (int)(FS * 3.0f)) < 1e-4f, "hold lets input in");
    }

    // ---- 8. LAG: pre-delay (first output arrives later)
    {
        for (float lg : { 0.0f, 64.0f, 127.0f })
        {
            Run r; Settings s = wet(); s.lag = lg; s.decay = 50;
            r.feed((int)(FS * 2.0f), [](int i) { return i == 0 ? 1.0f : 0.0f; }, s);
            int first = -1; for (int i = 0; i < (int)(FS * 2.0f); ++i) if (std::fabs(r.L[(size_t)i]) > 0.004f || std::fabs(r.R[(size_t)i]) > 0.004f) { first = i; break; }
            std::printf("LAG %g: knob %.0f ms, first output at %.1f ms\n", lg, lagMs(lg), 1000.0 * first / FS);
        }
    }

    // ---- 9. MULTIPLY: feedback makes the tail ring; bounded
    {
        for (float m : { 0.0f, 40.0f, 80.0f, 110.0f, 127.0f })
        {
            Run r; Settings s = wet(); s.multiply = m; s.decay = 90;
            r.feed((int)(FS * 20.0f), noiseBurst(0, 9600, 0.3f), s);
            std::printf("MULTIPLY %g: rms at 5 s %.4f, at 18 s %.4f, finite=%d\n", m, r.rms((int)(FS * 5), (int)(FS * 6)), r.rms((int)(FS * 18), (int)(FS * 19)), (int)r.finite());
            CHECK(r.finite(), "multiply %g not finite/bounded", m);
        }
    }

    // ---- 10. Bend Off bit-identical, bends bounded at full travel
    {
        Settings base = wet(); base.decay = 90; base.multiply = 40; base.pitch1 = 101;
        Settings off = base;
        off.bWobble = off.bDust = off.bStarve = off.bLeak = off.bSkip = off.bHum = 127; off.bRam = 2; off.bend = false;
        Run a, b; a.feed((int)(FS * 4.0f), noiseBurst(0, 48000, 0.3f), base); b.feed((int)(FS * 4.0f), noiseBurst(0, 48000, 0.3f), off);
        bool same = true; for (size_t i = 0; i < a.L.size(); ++i) if (a.L[i] != b.L[i] || a.R[i] != b.R[i]) { same = false; break; }
        std::printf("Bend Off bit-identical with every bend at 100%%: %s\n", same ? "yes" : "NO");
        CHECK(same, "Bend Off not identical");
        Settings on = off; on.bend = true;
        Run c; c.feed((int)(FS * 10.0f), noiseBurst(0, 48000, 0.3f), on);
        CHECK(c.finite(), "bends at full travel not bounded");
        bool diff = false; for (size_t i = 0; i < a.L.size() && i < c.L.size(); ++i) if (a.L[i] != c.L[i]) { diff = true; break; }
        CHECK(diff, "Bend On has no effect");
        // each bend alone differs from stock
        for (int k = 0; k < 7; ++k)
        {
            Settings x = base; x.bend = true;
            if (k == 0) x.bWobble = 127;
            if (k == 1) x.bDust = 127;
            if (k == 2) x.bStarve = 127;
            if (k == 3) x.bLeak = 127;
            if (k == 4) x.bSkip = 127;
            if (k == 5) x.bHum = 127;
            if (k == 6) x.bRam = 2;
            x.lag = 20;
            Settings y = x; y.bend = false;
            Run p, q; p.feed((int)(FS * 4.0f), noiseBurst(0, 48000, 0.3f), x); q.feed((int)(FS * 4.0f), noiseBurst(0, 48000, 0.3f), y);
            double d = 0; for (size_t i = 0; i < p.L.size(); ++i) d += std::fabs(p.L[i] - q.L[i]);
            std::printf("  bend %d: summed difference vs stock %.2f, finite=%d\n", k, d, (int)p.finite());
            CHECK(d > 0.5 && p.finite(), "bend %d does nothing or runs away", k);
        }
    }

    // ---- 11. every factory program: finite, under full scale, not silent, with a tail
    {
        int idx = 0;
        for (const ds::ProgDef& pd : ds::programs())
        {
            float v[ds::kNumParams];
            for (int i = 0; i < ds::kNumParams; ++i) v[i] = kDef[i];
            for (const ds::KV& x : pd.kv) v[x.p] = x.v;
            Settings s = ds::toSettings(v);
            Run r;
            r.feed((int)(FS * 6.0f), [](int i) { return (i % 24000) < 4800 ? 0.3f * std::sin(2.0f * kPi * 220.0f * (float)i / FS) * (1.0f - (float)(i % 24000) / 4800.0f) : 0.0f; }, s);
            const float body = r.rms(0, (int)(FS * 6.0f)), tail = r.rms((int)(FS * 5.6f), (int)(FS * 6.0f));
            std::printf("  program %2d %-22s rms %.4f tail %.5f %s\n", idx, pd.name, body, tail, r.finite(0.9999f) ? "" : "NOT FINITE / OVER");
            CHECK(r.finite(0.9999f), "program %s not finite or over full scale", pd.name);
            CHECK(body > 0.002f, "program %s silent", pd.name);
            ++idx;
        }
    }

    // ---- 12. stress: random parameters every block, 25 s, every routing / aux function
    {
        for (int mode = 0; mode < 6; ++mode)
        {
            Run r; r.L.assign((size_t)(FS * 25.0f), 0.0f);
            std::vector<float> a(B), b(B), oa(B), ob(B);
            bool ok = true; float peak = 0.0f;
            for (int i = 0; i < (int)(FS * 25.0f); i += B)
            {
                Settings s;
                s.volume = (rnd() * 0.5f + 0.5f) * 127; s.filter = (rnd() * 0.5f + 0.5f) * 127; s.pitch1 = (rnd() * 0.5f + 0.5f) * 127; s.pitch2 = (rnd() * 0.5f + 0.5f) * 127;
                s.crush = (rnd() * 0.5f + 0.5f) * 127; s.lag = (rnd() * 0.5f + 0.5f) * 127; s.multiply = (rnd() * 0.5f + 0.5f) * 127;
                s.decay = (rnd() * 0.5f + 0.5f) * 127; s.mix = (rnd() * 0.5f + 0.5f) * 127; s.spread = (rnd() * 0.5f + 0.5f) * 127;
                s.engage = rnd() > -0.6f; s.aux = rnd() > 0.4f; s.auxFn = (int)((rnd() * 0.5f + 0.5f) * 2.99f); s.routing = mode % 3; s.trails = rnd() > 0.0f;
                s.bend = mode >= 3;
                s.bWobble = (rnd() * 0.5f + 0.5f) * 127; s.bDust = (rnd() * 0.5f + 0.5f) * 127; s.bStarve = (rnd() * 0.5f + 0.5f) * 127;
                s.bLeak = (rnd() * 0.5f + 0.5f) * 127; s.bSkip = (rnd() * 0.5f + 0.5f) * 127; s.bHum = (rnd() * 0.5f + 0.5f) * 127; s.bRam = (int)((rnd() * 0.5f + 0.5f) * 2.99f);
                if ((i / B) % 40 < 5) { s.decay = 127; s.multiply = 127; }
                const int m = std::min(B, (int)(FS * 25.0f) - i);
                for (int k = 0; k < m; ++k) { a[k] = (i / 9600) % 3 ? 0.0f : 0.5f * rnd(); b[k] = a[k] * 0.7f; }
                r.e.set(s); r.e.process(a.data(), b.data(), oa.data(), ob.data(), m);
                for (int k = 0; k < m; ++k) { if (!std::isfinite(oa[k]) || !std::isfinite(ob[k])) ok = false; peak = std::max(peak, std::max(std::fabs(oa[k]), std::fabs(ob[k]))); }
            }
            std::printf("stress mode %d: finite=%d peak %.3f\n", mode, (int)ok, peak);
            CHECK(ok && peak <= 1.0001f, "stress mode %d: finite=%d peak %.3f", mode, (int)ok, peak);
        }
    }

    // ---- 13. block-size independence (32..512 give the same finite result class) and sample rates
    for (float fsx : { 44100.0f, 48000.0f, 96000.0f })
    {
        Engine e; e.prepare(fsx);
        Settings s = wet(); s.pitch1 = 122; s.pitch2 = 6; s.decay = 100; s.multiply = 50; s.lag = 40;
        std::vector<float> a(512), b(512), oa(512), ob(512);
        bool ok = true;
        for (int blk = 0; blk < 400; ++blk)
        {
            const int m = (blk % 5 == 0) ? 32 : (blk % 5 == 1 ? 512 : 97);
            for (int k = 0; k < m; ++k) a[k] = b[k] = (blk < 20) ? 0.3f * rnd() : 0.0f;
            e.set(s); e.process(a.data(), b.data(), oa.data(), ob.data(), m);
            for (int k = 0; k < m; ++k) if (!std::isfinite(oa[k]) || std::fabs(oa[k]) > 1.0001f) ok = false;
        }
        CHECK(ok, "fs %.0f odd blocks not finite", fsx);
    }

    // ---- 14. CPU (PC): seconds of audio per second, worst case settings
    {
        Engine e; e.prepare(FS);
        Settings s = wet(); s.pitch1 = 122; s.pitch2 = 6; s.decay = 110; s.multiply = 60; s.crush = 100; s.lag = 40; s.mix = 64;
        std::vector<float> a(B), b(B), oa(B), ob(B);
        const int blocks = (int)(FS * 20.0f) / B;
        const auto t0 = std::chrono::steady_clock::now();
        for (int blk = 0; blk < blocks; ++blk)
        {
            for (int k = 0; k < B; ++k) a[k] = b[k] = 0.2f * std::sin(0.05f * (float)(blk * B + k));
            e.set(s); e.process(a.data(), b.data(), oa.data(), ob.data(), B);
        }
        const double sec = std::chrono::duration<double>(std::chrono::steady_clock::now() - t0).count();
        std::printf("CPU (PC, both shifters, crush drive, multiply): %.1fx real time = %.2f %% of one core\n", 20.0 / sec, 100.0 * sec / 20.0);
    }

    std::printf(fails ? "\nFAILED: %d\n" : "\nAll DSP tests passed\n", fails);
    return fails ? 1 : 0;
}
