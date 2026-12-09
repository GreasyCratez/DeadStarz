// ds_engine.h - Dead Starz DSP: a stereo pad reverb with a pitch shifter inside each side of the tank, a pre-delay
// (LAG), a feedback around the whole system (MULTIPLY), a bit/rate crusher + soft clipper (CRUSH), a low-pass /
// high-pass FILTER and a stereo SPREAD.
//
// SPDX-License-Identifier: MIT
//
// Signal flow (per channel; stereo, mono-in-stereo-out or mono, see Settings::routing):
//
//   in --+--> [dry: analog-through, unity up to MIX noon, then falling]
//        |
//        +--> send (ENGAGE / HOLD gate) --+--> LAG (pre-delay) --> input bandwidth --> 4 allpass diffusers
//                                         |                                              |
//                                         |   MULTIPLY: post-effects wet fed back here   |
//                                         +<---------------------------------------------+ (wet, one sample late)
//   tank L: modulated allpass -> damping -> DC block -> PITCH 1 shifter -> x DECAY -> delay -> allpass -> delay --+
//   tank R: modulated allpass -> damping -> DC block -> PITCH 2 shifter -> x DECAY -> delay -> allpass -> delay --+
//   (each tank feeds the other: a cross-coupled plate; the wet is tapped out of the delay behind the shifter)
//   wet --> CRUSH (rate reduction below noon, soft-clip drive above) --> FILTER (LP below noon, HP above)
//       --> SPREAD (reverse .. mono .. as-is) --> VOLUME --> + dry
//
// The topology is a cross-coupled "plate" tank (the classic published design: two looped allpass-delay sections
// feeding each other); every delay length, tap, gain and constant below is our own. The pitch shifters are four-tap
// crossfading delay-line shifters (sin^4 windows from a table), one in each side of the loop, so the tail climbs or
// falls as it recirculates, which is the pedal's character. Nothing here allocates, locks or does I/O in process():
// every buffer is sized in the constructor for 96 kHz.
//
// Realtime: per-sample smoothing of everything that could zipper; tan() only once per block; no per-sample
// transcendentals (sin^2 and the hum oscillator are a table and a rotating phasor).

#pragma once

#include <algorithm>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace dse {

constexpr float kPi = 3.14159265358979f;
constexpr float kMaxScale = 2.0f;   // 96 kHz

inline float clampf(float v, float lo, float hi) { return v < lo ? lo : (v > hi ? hi : v); }
inline float flushd(float x) { return std::fabs(x) < 1e-20f ? 0.0f : x; }

// ---- value maps (shared with the plugin's value text and the tests) -------------------------------------------------
// RT60 in seconds for the DECAY knob (0..127): from a very short ring to a very long wash.
inline float rt60Sec(float decay) { return 0.3f * std::pow(300.0f, clampf(decay / 127.0f, 0.0f, 1.0f)); }
// pre-delay in ms for LAG (0..127)
inline float lagMs(float lag) { const float x = clampf(lag / 127.0f, 0.0f, 1.0f); return 700.0f * x * x; }
// PITCH knobs (0..127): noon = bypass; near noon a slight detune; further out semitone steps up to +-12; the last
// few positions are +-24 (our reading of the manual: "snaps in semitones ... additional two octave settings at the
// extremes"). Returns semitones (fractional while detuning).
inline float pitchSemis(float v)
{
    const float n = std::round(v) - 64.0f;
    const float a = std::fabs(n);
    float s;
    if (a <= 2.0f) s = 0.0f;
    else if (a <= 8.0f) s = (a - 2.0f) / 6.0f * 0.5f;                       // detune: up to +-50 cents
    else if (a <= 60.0f) s = std::min(12.0f, 1.0f + std::floor((a - 9.0f) / (52.0f / 12.0f)));
    else s = 24.0f;
    return n < 0 ? -s : s;
}
// FILTER knob: LP cutoff and HP cutoff (Hz) and an end-of-travel gain (the LP below noon closes completely)
struct FilterMap { float lp, hp, gain; };
inline FilterMap filterMap(float v)
{
    const float x = clampf(v / 127.0f, 0.0f, 1.0f);
    FilterMap f{ 8000.0f, 15.0f, 1.0f };
    if (x < 0.5039f)                                       // below noon: the low pass closes: 8 kHz down to 40 Hz
    {
        const float t = clampf((0.5039f - x) / 0.5039f, 0.0f, 1.0f);
        f.lp = 8000.0f * std::pow(40.0f / 8000.0f, t);
        f.gain = t < 0.9f ? 1.0f : 1.0f - (t - 0.9f) / 0.1f;   // the last tenth of the turn lets nothing through
    }
    else                                                   // above noon: the high pass rises 15 Hz .. 1.5 kHz, the top opens
    {
        const float t = clampf((x - 0.5039f) / 0.4961f, 0.0f, 1.0f);
        f.hp = 15.0f * std::pow(1500.0f / 15.0f, t);
        f.lp = 8000.0f + 4000.0f * t;
    }
    return f;
}
inline float volumeGain(float v)
{
    const float x = clampf(v / 127.0f, 0.0f, 1.0f);
    const float u = x * 127.0f / 64.0f;
    return u <= 1.0f ? u * u : 1.0f + (u - 1.0f) * 1.0159f;   // 0 = off, noon-ish (64) = unity, 127 = about +6 dB
}
inline float mixDry(float mix) { return std::min(1.0f, 2.0f * (1.0f - clampf(mix / 127.0f, 0.0f, 1.0f))); }
inline float mixWet(float mix) { return std::min(1.0f, 2.0f * clampf(mix / 127.0f, 0.0f, 1.0f)); }
inline float tanhApprox(float x)   // rational, |error| < 2% (soft clipper)
{
    const float a = clampf(x, -3.0f, 3.0f);
    const float a2 = a * a;
    return a * (27.0f + a2) / (27.0f + 9.0f * a2);
}
// soft ceiling: transparent below `th`, then rolls off to `th + (1-th)`
inline float softLimit(float x, float th)
{
    const float a = std::fabs(x);
    if (a <= th) return x;
    const float r = 1.0f - th;
    const float y = th + r * tanhApprox((a - th) / r);
    return x < 0 ? -y : y;
}

struct Settings
{
    float volume = 64, filter = 64, pitch1 = 64, pitch2 = 64, crush = 64, lag = 0, multiply = 0, decay = 70, mix = 64, spread = 127;
    bool engage = true, aux = false;
    int auxFn = 1;          // 0 filter, 1 hold, 2 pitch
    int routing = 2;        // 0 mono, 1 mono in stereo out, 2 stereo
    bool trails = true;
    // BENT
    bool bend = false;
    float bWobble = 0, bDust = 0, bStarve = 0, bLeak = 0, bSkip = 0, bHum = 0;
    int bRam = 0;           // 0 16 bit, 1 12 bit, 2 8 bit
};

// ---- building blocks -----------------------------------------------------------------------------------------------
struct Delay
{
    std::vector<float> b;
    uint32_t m = 0, w = 0;
    void alloc(uint32_t pow2) { b.assign(pow2, 0.0f); m = pow2 - 1; w = 0; }
    void clear() { std::fill(b.begin(), b.end(), 0.0f); w = 0; }
    inline void write(float x) { b[w] = x; w = (w + 1) & m; }
    inline float read(uint32_t d) const { return b[(w - 1 - d) & m]; }   // d = 0: the sample just written
    inline float readF(float d) const
    {
        const float fl = std::floor(d);
        const uint32_t i = (uint32_t)fl;
        const float fr = d - fl;
        const float a = b[(w - 1 - i) & m], c = b[(w - 2 - i) & m];
        return a + (c - a) * fr;
    }
};

struct Allpass   // Schroeder allpass on a stored w[n] = x + g w[n-N]
{
    Delay d;
    uint32_t n = 1;
    float g = 0.5f;
    void alloc(uint32_t pow2) { d.alloc(pow2); }
    void setLen(uint32_t len, float gg) { n = std::max<uint32_t>(1, len); g = gg; }
    inline float process(float x)
    {
        const float z = d.read(n - 1);
        const float wv = x + g * z;
        d.write(wv);
        return z - g * wv;
    }
    // modulated: the read position moves by `mod` samples around n
    inline float processMod(float x, float mod)
    {
        const float z = d.readF((float)n - 1.0f + mod);
        const float wv = x + g * z;
        d.write(wv);
        return z - g * wv;
    }
};

struct SinSq   // sin^2(pi x), x in 0..1, as a table of 1025
{
    float t[1026];
    SinSq() { for (int i = 0; i < 1026; ++i) { const double s = std::sin(3.14159265358979 * i / 1024.0); t[i] = (float)(s * s); } }
    inline float at(float x) const { const float p = x * 1024.0f; const int i = (int)p; const float f = p - i; return t[i] + (t[i + 1] - t[i]) * f; }
};

// four-tap crossfading delay-line pitch shifter
struct Shifter
{
    std::vector<float> b;
    uint32_t m = 0, w = 0;
    float d = 0.0f;        // tap 1 delay in samples, 0..W
    float W = 2048.0f;
    float ratio = 1.0f, blend = 0.0f;       // smoothed
    void alloc(uint32_t pow2) { b.assign(pow2, 0.0f); m = pow2 - 1; w = 0; d = 0; }
    void clear() { std::fill(b.begin(), b.end(), 0.0f); w = 0; d = 0; ratio = 1.0f; blend = 0.0f; }
    // x in, target ratio / blend (0 = bypassed), smoothing coefficient per sample
    inline float process(float x, float ratioT, float blendT, float sm, const SinSq& win)
    {
        b[w] = x;
        ratio += (ratioT - ratio) * sm;
        blend += (blendT - blend) * sm * 2.0f;
        float y = x;
        if (blend > 1e-4f || blendT > 0.0f)
        {
            d += 1.0f - ratio;
            if (d >= W) d -= W; else if (d < 0.0f) d += W;
            auto tap = [&](float dd) {
                const float fl = std::floor(dd);
                const uint32_t i = (uint32_t)fl;
                const float fr = dd - fl;
                const float a = b[(w - i) & m], c = b[(w - i - 1) & m];
                return a + (c - a) * fr;
            };
            // four taps a quarter window apart, sin^4 windows (their sum is constant): smoother than two taps
            float s = 0.0f;
            for (int k = 0; k < 4; ++k)
            {
                float dk = d + W * 0.25f * (float)k;
                if (dk >= W) dk -= W;
                const float q = win.at(dk / W);
                s += tap(dk) * (q * q);
            }
            s *= (2.0f / 3.0f);
            y = x + (s - x) * blend;
        }
        w = (w + 1) & m;
        return y;
    }
};

struct Svf   // trapezoidal state-variable filter
{
    float s1 = 0, s2 = 0;
    inline void run(float x, float a1, float a2, float a3, float k, float& lp, float& hp)
    {
        const float v3 = x - s2;
        const float v1 = a1 * s1 + a2 * v3;
        const float v2 = s2 + a2 * s1 + a3 * v3;
        s1 = flushd(2.0f * v1 - s1);
        s2 = flushd(2.0f * v2 - s2);
        lp = v2;
        hp = x - k * v1 - v2;
    }
};

struct Rng
{
    uint32_t s = 2463534242u;
    inline uint32_t next() { s ^= s << 13; s ^= s >> 17; s ^= s << 5; return s; }
    inline float uni() { return (float)(next() & 0xFFFFFF) * (1.0f / 16777216.0f); }
    inline float bi() { return uni() * 2.0f - 1.0f; }
};

// ---- the engine ----------------------------------------------------------------------------------------------------
class Engine
{
public:
    Engine()
    {
        lag_[0].alloc(131072); lag_[1].alloc(131072);
        for (int c = 0; c < 2; ++c)
        {
            for (int k = 0; k < 4; ++k) diff_[c][k].alloc(8192);
            Tank& t = tank_[c];
            t.ap1.alloc(4096); t.ap2.alloc(8192); t.d1.alloc(16384); t.d2.alloc(16384);
            t.ps.alloc(8192);
        }
        prepare(48000.0f);
    }

    void prepare(float fs)
    {
        fs_ = fs > 8000.0f ? std::min(fs, 96000.0f) : 48000.0f;
        sc_ = fs_ / 48000.0f;
        // diffusers (ours)
        static const uint32_t kDiffLen[2][4] = { { 151, 113, 389, 281 }, { 167, 127, 359, 307 } };
        static const float kDiffG[4] = { 0.72f, 0.72f, 0.62f, 0.62f };
        for (int c = 0; c < 2; ++c)
            for (int k = 0; k < 4; ++k) diff_[c][k].setLen(sl(kDiffLen[c][k]), kDiffG[k]);
        // tanks (ours): left ~ 232 ms, right ~ 222 ms of loop
        static const uint32_t kAp1[2] = { 701, 887 }, kD1[2] = { 4673, 4297 }, kAp2[2] = { 1913, 2129 }, kD2[2] = { 3877, 3331 };
        for (int c = 0; c < 2; ++c)
        {
            Tank& t = tank_[c];
            t.ap1.setLen(sl(kAp1[c]), -0.65f);
            t.ap2.setLen(sl(kAp2[c]), 0.5f);
            t.n1 = sl(kD1[c]); t.n2 = sl(kD2[c]);
            t.ps.W = 2048.0f * sc_;
            t.tankSec = (float)(kAp1[c] + kD1[c] + kAp2[c] + kD2[c]) / 48000.0f;
        }
        // output taps (ours)
        // all taps come from AFTER the tank's own shifter (its d1, which the shifter feeds, and the allpass behind it),
        // so PITCH 1 is the left side of the wet and PITCH 2 the right, as on the pedal
        static const uint32_t kTapL[5] = { 193, 1409, 3011, 331, 1229 }, kTapR[5] = { 151, 1213, 2713, 277, 1847 };
        for (int k = 0; k < 5; ++k) { tapL_[k] = sl(kTapL[k]); tapR_[k] = sl(kTapR[k]); }
        // smoothing coefficients
        sm5_ = 1.0f - std::exp(-1.0f / (0.005f * fs_));
        sm15_ = 1.0f - std::exp(-1.0f / (0.015f * fs_));
        sm30_ = 1.0f - std::exp(-1.0f / (0.030f * fs_));
        sm60_ = 1.0f - std::exp(-1.0f / (0.060f * fs_));
        bw_ = 1.0f - std::exp(-2.0f * kPi * 9000.0f / fs_);
        dampBase_ = 1.0f - std::exp(-2.0f * kPi * 6500.0f / fs_);
        reset();
    }

    void reset()
    {
        for (int c = 0; c < 2; ++c)
        {
            lag_[c].clear();
            for (int k = 0; k < 4; ++k) diff_[c][k].d.clear();
            Tank& t = tank_[c];
            t.ap1.d.clear(); t.ap2.d.clear(); t.d1.clear(); t.d2.clear(); t.ps.clear();
            t.lp = 0; t.hpX = 0; t.hpY = 0; t.out = 0;
            bwz_[c] = 0; wetFb_[c] = 0; svfLp_[c] = Svf(); svfHp_[c] = Svf(); held_[c] = 0;
        }
        lagS_ = 0; sendS_ = 1; wetOnS_ = 1; dryS_ = 1; wetGS_ = 0; spreadS_ = 1; fbS_ = 0;
        fcLp_ = 8000.0f; fcHp_ = 15.0f; fGain_ = 1.0f; fGainS_ = 1.0f;
        crCount_ = 0;
        decayG_ = 0.5f; ratioT_[0] = ratioT_[1] = 1.0f; blendT_[0] = blendT_[1] = 0.0f;
        modPh1_ = 0; modPh2_ = 0.37f; skipCount_ = 0; skipTarget_ = 0; skipS_ = 0;
        humC_ = 1.0f; humS_ = 0.0f;
        quiet_ = 0; snap_ = true;
        rng_ = Rng();
        s_ = Settings();
    }

    void set(const Settings& s) { s_ = s; }
    const Settings& settings() const { return s_; }

    void process(const float* inL, const float* inR, float* outL, float* outR, int n)
    {
        blockPrep(n);
        const bool bend = s_.bend;
        const int routing = s_.routing;
        for (int i = 0; i < n; ++i)
        {
            const float dl = inL[i], dr = inR[i];
            // ---- smoothers
            sendS_ += (sendT_ - sendS_) * sm15_;
            wetOnS_ += (wetOnT_ - wetOnS_) * sm15_;
            dryS_ += (dryT_ - dryS_) * sm15_;
            wetGS_ += (wetGT_ - wetGS_) * sm30_;
            spreadS_ += (spreadT_ - spreadS_) * sm30_;
            fbS_ += (fbT_ - fbS_) * sm60_;
            lagS_ += (lagT_ - lagS_) * sm60_;
            fGainS_ += (fGain_ - fGainS_) * sm30_;
            // ---- inputs
            float xl = dl, xr = dr;
            if (routing != 2) { xl = xr = 0.5f * (dl + dr); }
            xl += fbS_ * wetFb_[0];
            xr += fbS_ * wetFb_[1];
            xl *= sendS_; xr *= sendS_;
            // ---- bends that act on the input side
            float lagNow = lagS_;
            if (bend)
            {
                if (s_.bSkip > 0.0f)
                {
                    if (--skipCount_ <= 0)
                    {
                        skipCount_ = (int)((0.05f + 1.1f * rng_.uni()) * fs_);
                        skipTarget_ = rng_.uni() < 0.35f ? 0.0f : rng_.uni() * 0.3f * fs_ * (s_.bSkip / 127.0f);
                    }
                    skipS_ += (skipTarget_ - skipS_) * sm15_;
                    lagNow += skipS_;
                }
            }
            lag_[0].write(xl); lag_[1].write(xr);
            lagNow = clampf(lagNow, 0.0f, 0.75f * fs_);
            float ll = lagNow < 1.0f ? lag_[0].read(0) : lag_[0].readF(lagNow);
            float lr = lagNow < 1.0f ? lag_[1].read(0) : lag_[1].readF(lagNow);
            // bandwidth + diffusion
            bwz_[0] += (ll - bwz_[0]) * bw_; bwz_[1] += (lr - bwz_[1]) * bw_;
            float a = bwz_[0], b = bwz_[1];
            for (int k = 0; k < 4; ++k) { a = diff_[0][k].process(a); b = diff_[1][k].process(b); }
            a *= 0.5f; b *= 0.5f;
            // ---- tanks
            float modA = 0.0f, modB = 0.0f;
            {
                modPh1_ += modInc1_; if (modPh1_ > 6.2831853f) modPh1_ -= 6.2831853f;
                modPh2_ += modInc2_; if (modPh2_ > 6.2831853f) modPh2_ -= 6.2831853f;
                // 2 cheap sine approximations: parabola (no transcendental in the loop)
                auto sn = [](float p) { const float x = p - kPi; const float y = x * (1.27323954f - 0.40528473f * std::fabs(x)); return -y; };
                const float s1 = sn(modPh1_), s2 = sn(modPh2_);
                modA = modDepth_ * (0.6f * s1 + 0.4f * s2);
                modB = modDepth_ * (0.6f * s2 - 0.4f * s1);
            }
            float injL = 0.0f, injR = 0.0f;
            if (bend)
            {
                if (s_.bDust > 0.0f)
                {
                    const float d = s_.bDust / 127.0f;
                    injL += 0.0006f * d * rng_.bi(); injR += 0.0006f * d * rng_.bi();
                    if ((rng_.next() & 0xFFFFF) < (uint32_t)(18.0f * d * d + 1.0f) && d > 0.02f) { const float p = rng_.bi() * 0.5f * d; if (rng_.next() & 1) injL += p; else injR += p; }
                }
                if (s_.bLeak > 0.0f)
                {
                    const float lk = 0.12f * s_.bLeak / 127.0f;
                    injL += lk * wetFb_[0]; injR += lk * wetFb_[1];
                }
            }
            const float inTL = a + decayCross_ * tank_[1].out + injL;
            const float inTR = b + decayCross_ * tank_[0].out + injR;
            tank_[0].run(inTL, decayG_, damp_, modA, ratioT_[0], blendT_[0], sm30_, win_, bits_, bend, sc_);
            tank_[1].run(inTR, decayG_, damp_, modB, ratioT_[1], blendT_[1], sm30_, win_, bits_, bend, sc_);
            // ---- the wet, tapped out of the delays (ours)
            const Tank& L = tank_[0]; const Tank& R = tank_[1];
            float wl = 0.5f * (L.d1.read(tapL_[0]) + L.d1.read(tapL_[1]) - L.d1.read(tapL_[2]) + L.ap2.d.read(tapL_[3]) - L.ap2.d.read(tapL_[4]));
            float wr = 0.5f * (R.d1.read(tapR_[0]) + R.d1.read(tapR_[1]) - R.d1.read(tapR_[2]) + R.ap2.d.read(tapR_[3]) - R.ap2.d.read(tapR_[4]));
            wl *= wetTrim_; wr *= wetTrim_;
            // ---- CRUSH
            if (crMode_ == 1)          // rate reduction (hold-and-repeat: aliasing is the point)
            {
                crCount_ += crRate_;
                if (crCount_ >= 1.0f) { crCount_ -= 1.0f; held_[0] = wl; held_[1] = wr; }
                wl = held_[0]; wr = held_[1];
            }
            else if (crMode_ == 2)     // soft clipping drive, level-compensated
            {
                wl = tanhApprox(wl * crDrive_) * crComp_;
                wr = tanhApprox(wr * crDrive_) * crComp_;
            }
            // ---- FILTER
            {
                float lp, hp, l2, h2;
                svfLp_[0].run(wl, fa1_, fa2_, fa3_, fk_, lp, hp);
                svfHp_[0].run(lp, ha1_, ha2_, ha3_, fk_, l2, h2);
                wl = h2 * fGainS_;
                svfLp_[1].run(wr, fa1_, fa2_, fa3_, fk_, lp, hp);
                svfHp_[1].run(lp, ha1_, ha2_, ha3_, fk_, l2, h2);
                wr = h2 * fGainS_;
            }
            if (bend && s_.bHum > 0.0f)
            {
                const float hc = humC_ * humCos_ - humS_ * humSin_;
                humS_ = humS_ * humCos_ + humC_ * humSin_;
                humC_ = hc;
                const float hv = (0.07f * s_.bHum / 127.0f) * (humS_ + 0.45f * (2.0f * humS_ * humC_));
                wl += hv; wr += hv;
            }
            wl = softLimit(wl, 0.8f); wr = softLimit(wr, 0.8f);
            wetFb_[0] = flushd(wl); wetFb_[1] = flushd(wr);
            // ---- mono routing: the wet is one signal
            if (routing == 0) { wl = wr = 0.5f * (wl + wr); }
            // ---- SPREAD (1 = as expected, 0.5 = mono, 0 = swapped)
            const float p = spreadS_;
            float ol = wl * p + wr * (1.0f - p), orr = wr * p + wl * (1.0f - p);
            const float wg = wetGS_ * wetOnS_;
            float yl = (routing == 0 ? 0.5f * (dl + dr) : dl) * dryS_ + ol * wg;
            float yr = (routing == 0 ? 0.5f * (dl + dr) : dr) * dryS_ + orr * wg;
            if (std::fabs(yl) > 0.95f) yl = softLimit(yl, 0.95f);
            if (std::fabs(yr) > 0.95f) yr = softLimit(yr, 0.95f);
            outL[i] = yl; outR[i] = yr;
        }
        // keep the tank finite
        if (!std::isfinite(tank_[0].out) || !std::isfinite(tank_[1].out) || !std::isfinite(wetFb_[0]) || !std::isfinite(wetFb_[1])) { Settings keep = s_; reset(); s_ = keep; }
        // bypassed with no trails: once the wet is gone, empty the tank so the next engage starts clean
        if (!s_.engage && !s_.trails && wetOnS_ < 1e-3f)
        {
            if (++quiet_ == 4) clearTanks();
        }
        else quiet_ = 0;
    }

private:
    struct Tank
    {
        Allpass ap1, ap2;
        Delay d1, d2;
        Shifter ps;
        uint32_t n1 = 1, n2 = 1;
        float lp = 0, hpX = 0, hpY = 0, out = 0, tankSec = 0.23f;
        inline void run(float x, float g, float damp, float mod, float ratioT, float blendT, float sm, const SinSq& win, float bits, bool bend, float sc)
        {
            x = ap1.processMod(x, mod * sc);
            lp += (x - lp) * damp; lp = flushd(lp);
            x = lp;
            const float y = x - hpX + 0.9985f * hpY;   // DC block (about 11 Hz at 48 kHz)
            hpX = x; hpY = flushd(y); x = hpY;
            if (bend && bits < 15.5f) { const float lv = std::exp2(bits - 1.0f); x = std::floor(x * lv + 0.5f) / lv; }
            x = ps.process(x, ratioT, blendT, sm, win);      // the pitch shifter sits at the head of the loop
            x = softLimit(x * g, 0.7f);
            d1.write(x);
            x = d1.read(n1 - 1);
            x = ap2.process(x);
            d2.write(x);
            out = d2.read(n2 - 1);
        }
    };

    uint32_t sl(uint32_t v) const { return std::max<uint32_t>(1, (uint32_t)std::lround(v * sc_)); }

    void clearTanks()
    {
        for (int c = 0; c < 2; ++c)
        {
            lag_[c].clear();
            for (int k = 0; k < 4; ++k) diff_[c][k].d.clear();
            Tank& t = tank_[c];
            t.ap1.d.clear(); t.ap2.d.clear(); t.d1.clear(); t.d2.clear(); t.ps.clear();
            t.lp = 0; t.hpX = 0; t.hpY = 0; t.out = 0; wetFb_[c] = 0; bwz_[c] = 0;
        }
    }

    // once per block: everything that needs a pow(), tan() or exp()
    void blockPrep(int n)
    {
        const float dt = (float)n / fs_;
        const float aB = 1.0f - std::exp(-dt / 0.03f);
        const Settings& s = s_;
        // engage / trails / hold
        const bool hold = s.aux && s.auxFn == 1;
        sendT_ = (s.engage && !hold) ? 1.0f : 0.0f;
        wetOnT_ = (s.engage || s.trails) ? 1.0f : 0.0f;
        dryT_ = s.engage ? mixDry(s.mix) : 1.0f;
        wetGT_ = mixWet(s.mix) * volumeGain(s.volume) * 1.0f;
        spreadT_ = clampf(s.spread / 127.0f, 0.0f, 1.0f);
        const float mulX = clampf(s.multiply / 127.0f, 0.0f, 1.0f);
        fbT_ = 0.30f * mulX * mulX;
        lagT_ = lagMs(s.lag) * 0.001f * fs_;
        // decay -> per-tank gain
        float rt = rt60Sec(s.decay) * kRtCal;   // calibrated against the measured RT60 (tests/dsp_test.cpp)
        if (hold) rt = 40000.0f;
        const float tankSec = 0.5f * (tank_[0].tankSec + tank_[1].tankSec);
        float g = std::pow(10.0f, -3.0f * tankSec / rt);
        float starve = 0.0f, bits = 16.0f;
        modDepth_ = 8.0f; modInc1_ = 2.0f * kPi * 0.6f / fs_ * (float)1; modInc2_ = 2.0f * kPi * 0.83f / fs_;
        damp_ = hold ? dampBase_ * 0.5f : dampBase_;
        wetTrim_ = kWetTrim;
        if (s.bend)
        {
            starve = s.bStarve / 127.0f;
            bits = s.bRam == 0 ? 16.0f : (s.bRam == 1 ? 12.0f : 8.0f);
            bits -= starve * 6.0f;
            g *= 1.0f - 0.12f * starve;
            damp_ = dampBase_ * (1.0f - 0.7f * starve);
            const float wob = s.bWobble / 127.0f;
            modDepth_ = 8.0f + 150.0f * wob;
            modInc1_ = 2.0f * kPi * (0.6f + 2.0f * wob) / fs_;
            modInc2_ = 2.0f * kPi * (0.83f + 1.1f * wob) / fs_;
            humSin_ = std::sin(2.0f * kPi * 50.0f / fs_); humCos_ = std::cos(2.0f * kPi * 50.0f / fs_);
            const float nn = std::sqrt(humC_ * humC_ + humS_ * humS_);
            if (nn < 1e-3f) { humC_ = 1.0f; humS_ = 0.0f; } else { humC_ /= nn; humS_ /= nn; }
        }
        bits_ = bits;
        decayG_ = snap_ ? g : decayG_ + (g - decayG_) * aB;
        decayCross_ = 1.0f;
        // pitch
        float p1 = pitchSemis(s.pitch1), p2 = pitchSemis(s.pitch2);
        if (s.aux && s.auxFn == 2) { p1 = 12.0f; p2 = 12.0f; }
        const float semis[2] = { p1, p2 };
        for (int c = 0; c < 2; ++c)
        {
            ratioT_[c] = std::exp2(semis[c] / 12.0f);
            blendT_[c] = semis[c] != 0.0f ? 1.0f : 0.0f;
        }
        if (s.routing == 0 && p2 != 0.0f && p1 == 0.0f) { /* mono: pitch 2 plays in parallel with the left, our tanks already mix to mono */ }
        // crush
        const float cx = clampf(s.crush / 127.0f, 0.0f, 1.0f);
        crMode_ = 0;
        if (cx < 0.5f - 0.02f)
        {
            const float t = (0.5f - 0.02f - cx) / (0.5f - 0.02f);
            crMode_ = 1;
            crRate_ = clampf(std::pow(0.0625f, t) * (48000.0f / fs_), 0.02f, 1.0f);   // 48k down to 3k (the rate is in Hz, not samples)
        }
        else if (cx > 0.5f + 0.02f)
        {
            const float t = (cx - 0.5f - 0.02f) / (0.5f - 0.02f);
            crMode_ = 2;
            crDrive_ = 1.0f + 14.0f * t * t;
            // level compensation: a wet of about 0.15 keeps its level through the clipper
            const float ref = 0.15f;
            crComp_ = std::min(1.0f, ref / std::max(1e-3f, tanhApprox(ref * crDrive_)));
        }
        // filter
        FilterMap fm = filterMap(s.filter);
        if (s.aux && s.auxFn == 0) { fm.lp = 40.0f; fm.gain = 0.0f; }
        fcLp_ += (fm.lp - fcLp_) * aB;
        fcHp_ += (fm.hp - fcHp_) * aB;
        fGain_ = fm.gain;
        if (snap_) { fcLp_ = fm.lp; fcHp_ = fm.hp; fGainS_ = fm.gain; }
        const float gl = std::tan(kPi * clampf(fcLp_, 20.0f, 0.45f * fs_) / fs_);
        const float gh = std::tan(kPi * clampf(fcHp_, 10.0f, 0.45f * fs_) / fs_);
        fk_ = 1.2f;
        fa1_ = 1.0f / (1.0f + gl * (gl + fk_)); fa2_ = gl * fa1_; fa3_ = gl * fa2_;
        ha1_ = 1.0f / (1.0f + gh * (gh + fk_)); ha2_ = gh * ha1_; ha3_ = gh * ha2_;
        if (snap_)
        {
            sendS_ = sendT_; wetOnS_ = wetOnT_; dryS_ = dryT_; wetGS_ = wetGT_; spreadS_ = spreadT_; fbS_ = fbT_; lagS_ = lagT_;
            snap_ = false;
        }
    }

    static constexpr float kWetTrim = 1.0f;
    static constexpr float kRtCal = 1.1f;

    float fs_ = 48000.0f, sc_ = 1.0f;
    Settings s_;
    Delay lag_[2];
    Allpass diff_[2][4];
    Tank tank_[2];
    SinSq win_;
    uint32_t tapL_[5] = {}, tapR_[5] = {};
    Svf svfLp_[2], svfHp_[2];
    float fa1_ = 0, fa2_ = 0, fa3_ = 0, ha1_ = 0, ha2_ = 0, ha3_ = 0, fk_ = 1.2f;
    float fcLp_ = 8000.0f, fcHp_ = 15.0f, fGain_ = 1.0f, fGainS_ = 1.0f;
    float sm5_ = 0, sm15_ = 0, sm30_ = 0, sm60_ = 0, bw_ = 0, dampBase_ = 0.5f, damp_ = 0.5f;
    float bwz_[2] = {}, wetFb_[2] = {}, held_[2] = {};
    float sendT_ = 1, sendS_ = 1, wetOnT_ = 1, wetOnS_ = 1, dryT_ = 1, dryS_ = 1, wetGT_ = 0, wetGS_ = 0, spreadT_ = 1, spreadS_ = 1;
    float fbT_ = 0, fbS_ = 0, lagT_ = 0, lagS_ = 0;
    float decayG_ = 0.5f, decayCross_ = 1.0f, wetTrim_ = 1.0f, bits_ = 16.0f;
    float ratioT_[2] = { 1, 1 }, blendT_[2] = { 0, 0 };
    int crMode_ = 0; float crRate_ = 1, crCount_ = 0, crDrive_ = 1, crComp_ = 1;
    float modDepth_ = 8, modInc1_ = 0, modInc2_ = 0, modPh1_ = 0, modPh2_ = 0.37f;
    int skipCount_ = 0; float skipTarget_ = 0, skipS_ = 0;
    float humC_ = 1, humS_ = 0, humCos_ = 1, humSin_ = 0;
    int quiet_ = 0;
    bool snap_ = true;   // after a reset the smoothers jump to their targets on the first block
    Rng rng_;
};

}  // namespace dse
