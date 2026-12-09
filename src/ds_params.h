// ds_params.h - Dead Starz parameter list and its map onto the Dark Star's MIDI CCs.
//
// SPDX-License-Identifier: MIT
//
// PARAMETER ORDER IS FROZEN once released (saved projects, the skin, Q-Links and the Knob FX map depend on it). Only
// ever append. Every knob holds the pedal's own MIDI value (0..127) and every switch its step, so a plugin value is the
// CC value the real pedal wants (maker's MIDI table, see docs/CC-MAP.md).

#pragma once

namespace ds {

enum P
{
    kVolume,                                         // the pedal's VOLUME (CC 7). Parameter 0: harmless (the host nudges it on load)
    // --- face controls, strip by strip, top to bottom ---------------------------------------------------------------
    kFilter, kPitch1, kPitch2, kCrush,               // top row
    kLag, kMultiply, kDecay,                         // second row
    kMix, kSpread,                                   // the two small knobs under VOLUME on the left
    kEngage, kAux,                                   // footswitches: ON/OFF (bypass switch, on = engaged) and AUX
    kPreset,                                         // the PRESETS button: Live, 1, 2, 3 (the LEDs)
    // --- the pedal's hidden / gesture settings -----------------------------------------------------------------------
    kAuxFn, kRouting, kTrails,                       // what AUX does (Filter / Hold / Pitch); Mono / Mono-in-stereo-out / Stereo; trails
    kExpression, kExpTarget, kExpToe,                // expression: the pedal's jack (CC 11); ours: which knob it moves, and the toe value
    kMidiCh, kSave,                                  // MIDI channel (stored only); SAVE: store the live sound in the selected preset slot
    // --- BENT page (appended): the circuit-bent board, all inert while Bend is down ----------------------------------
    kBWobble, kBDust, kBStarve, kBLeak, kBSkip, kBHum, kBRam, kBend,
    kNumParams
};

// CC number per parameter (-1 = plugin only, no pedal CC).
constexpr int kCC[kNumParams] = {
    7,
    20, 16, 17, 19,
    18, 21, 15,
    14, 22,
    23, 24,
    -1,
    80, 82, 81,
    11, -1, -1,
    102, 25,
    -1, -1, -1, -1, -1, -1, -1, -1,
};

}  // namespace ds
