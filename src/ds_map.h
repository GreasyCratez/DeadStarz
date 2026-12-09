// ds_map.h - parameter defaults, the plain-value -> engine Settings map and the factory programs.
//
// SPDX-License-Identifier: MIT
//
// Shared by the plugin and tests/dsp_test.cpp, so the tests render exactly the programs the user gets.

#pragma once

#include "ds_engine.h"
#include "ds_params.h"

#include <cmath>
#include <initializer_list>

namespace ds {

// Plain defaults, in parameter order (knobs 0..127, choices = index, switches 0/1, MIDI channel 1..16).
constexpr float kDef[kNumParams] = {
    50,                                  // Volume (unity)
    64, 64, 64, 64,                      // Filter, Pitch 1, Pitch 2, Crush: all at noon = off / flat
    0, 0, 70,                            // Lag, Multiply, Decay
    40, 127,                             // Mix, Spread
    1, 0,                                // Engage on, Aux off
    0,                                   // Preset: Live
    1, 2, 1,                             // Aux function Hold, Routing Stereo, Trails on
    0, 0, 127,                           // Expression, target Off, toe
    1, 0,                                // MIDI ch, Save
    0, 0, 0, 0, 0, 0, 0, 0,              // BENT
};

inline dse::Settings toSettings(const float* v)
{
    auto i = [&](int k) { return (int)std::lround(v[k]); };
    auto b = [&](int k) { return v[k] >= 0.5f; };
    dse::Settings s;
    s.volume = v[kVolume]; s.filter = v[kFilter]; s.pitch1 = v[kPitch1]; s.pitch2 = v[kPitch2]; s.crush = v[kCrush];
    s.lag = v[kLag]; s.multiply = v[kMultiply]; s.decay = v[kDecay]; s.mix = v[kMix]; s.spread = v[kSpread];
    s.engage = b(kEngage); s.aux = b(kAux);
    s.auxFn = std::clamp(i(kAuxFn), 0, 2); s.routing = std::clamp(i(kRouting), 0, 2); s.trails = b(kTrails);
    s.bend = b(kBend);
    s.bWobble = v[kBWobble]; s.bDust = v[kBDust]; s.bStarve = v[kBStarve]; s.bLeak = v[kBLeak]; s.bSkip = v[kBSkip]; s.bHum = v[kBHum];
    s.bRam = std::clamp(i(kBRam), 0, 2);
    return s;
}

struct KV { int p; float v; };
struct ProgDef { const char* name; std::initializer_list<KV> kv; };

// Pitch knob positions (see dse::pitchSemis): +7 = 101, +12 = 122, +24 = 127, -12 = 6, -5 = 36, -24 = 0, detune +25c = 69
// Factory programs: each is built around a different part of the pedal. The last five carry bends.
inline const std::initializer_list<ProgDef>& programs()
{
    static const std::initializer_list<ProgDef> p = {
        { "Init", {} },
        { "Slow Collapse", { { kDecay, 104 }, { kFilter, 50 }, { kMix, 60 }, { kLag, 30 }, { kVolume, 52 } } },
        { "Orbit Decay", { { kPitch1, 101 }, { kPitch2, 6 }, { kDecay, 96 }, { kMix, 62 } } },
        { "Shimmer Wash", { { kPitch1, 122 }, { kPitch2, 122 }, { kDecay, 98 }, { kFilter, 78 }, { kMix, 70 } } },
        { "Sub Gravity", { { kPitch1, 6 }, { kPitch2, 6 }, { kDecay, 108 }, { kFilter, 36 }, { kMix, 66 } } },
        { "Binary Star", { { kPitch1, 69 }, { kPitch2, 59 }, { kDecay, 84 }, { kSpread, 127 }, { kMix, 64 } } },
        { "Neutron Crush", { { kCrush, 16 }, { kDecay, 90 }, { kFilter, 56 }, { kMix, 70 }, { kVolume, 54 } } },
        { "Stellar Overdrive", { { kCrush, 112 }, { kDecay, 86 }, { kFilter, 44 }, { kMix, 64 }, { kVolume, 58 } } },
        { "Long Shadow", { { kLag, 96 }, { kDecay, 112 }, { kFilter, 54 }, { kMix, 74 }, { kVolume, 48 } } },
        { "Narrow Beam", { { kSpread, 64 }, { kFilter, 88 }, { kDecay, 80 }, { kMix, 60 } } },
        { "Backward Orbit", { { kSpread, 0 }, { kPitch1, 101 }, { kDecay, 92 }, { kMix, 64 } } },
        { "Dust Cloud", { { kFilter, 92 }, { kPitch1, 122 }, { kPitch2, 101 }, { kDecay, 90 }, { kMix, 72 }, { kVolume, 70 } } },
        { "Ringing Heaven", { { kMultiply, 70 }, { kDecay, 100 }, { kPitch1, 101 }, { kMix, 66 }, { kVolume, 56 } } },
        { "Self Oscillator", { { kMultiply, 112 }, { kDecay, 112 }, { kFilter, 60 }, { kMix, 70 }, { kVolume, 38 } } },
        { "Mono Cavern", { { kRouting, 1 }, { kDecay, 100 }, { kFilter, 46 }, { kMix, 60 }, { kVolume, 52 } } },
        { "Bent: Rotten Orbit", { { kDecay, 96 }, { kMix, 66 }, { kBend, 1 }, { kBWobble, 96 }, { kBStarve, 30 }, { kVolume, 50 } } },
        { "Bent: Dust Storm", { { kDecay, 90 }, { kMix, 64 }, { kBend, 1 }, { kBDust, 100 }, { kBHum, 30 }, { kVolume, 50 } } },
        { "Bent: Starved Star", { { kDecay, 104 }, { kMix, 64 }, { kBend, 1 }, { kBStarve, 96 }, { kBRam, 2 }, { kVolume, 50 } } },
        { "Bent: Short Circuit", { { kDecay, 84 }, { kMix, 64 }, { kBend, 1 }, { kBLeak, 100 }, { kVolume, 46 } } },
        { "Bent: Skipping Stone", { { kLag, 20 }, { kDecay, 90 }, { kMix, 70 }, { kBend, 1 }, { kBSkip, 100 }, { kBHum, 50 }, { kVolume, 48 } } },
    };
    return p;
}

}  // namespace ds
