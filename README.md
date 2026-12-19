# Dead Starz

![DeadStarz](docs/screenshots/dead-starz.png)

A stereo pitch-shifting pad reverb effect for Akai MPC standalone, by GreasyCratez. Modelled on the Old Blood Noise Endeavors
Dark Star V3 (our own code and artwork).

## Controls

FILTER (LP left, HP right), PITCH 1 and PITCH 2 (two independent shifters in the two tanks), CRUSH (rate reduction below noon,
drive above), LAG (pre-delay to 700 ms), MULTIPLY (wet fed back into the input), DECAY (RT60 0.3 s to 90 s), VOLUME, MIX, SPREAD
(stereo width), PRESETS (Live plus three slots), AUX and ON/OFF footswitches. The MORE tab holds what the pedal does with gestures:
Aux Function (Filter / Hold / Pitch), Routing (Mono / Mono In Stereo Out / Stereo), Trails, Expression with target and toe, MIDI
channel and Save. 29 parameters.

## Pages and Q-Links

Function keys PEDAL, MORE, BENT. Q-Links are vertical columns: PEDAL A Filter, Volume, Mix, Spread | B Pitch 1, Lag | C Pitch 2,
Multiply | D Crush, Decay, Preset, On. MORE: Expression, Exp Toe, Aux Function, Routing | MIDI Ch, Exp Target, Trails, Save.
BENT: Wobble, Dust, Starve, Leak | Skip, Hum, RAM, Bend.

## Programs (20)

Init, Slow Collapse, Orbit Decay, Shimmer Wash, Sub Gravity, Binary Star, Neutron Crush, Stellar Overdrive, Long Shadow, Narrow Beam,
Backward Orbit, Dust Cloud, Ringing Heaven, Self Oscillator, Mono Cavern, and five "Bent:" programs.

## Knob FX (MPC Sample)

shortName `DEAD STARZ`. Knobs: Decay, Filter, Mix. Shift knobs: Pitch 1, Pitch 2, Crush. Everything else stays at Init: engaged, Trails on,
AUX off, Routing Stereo, Decay 70, Mix 40, Filter at noon.

## What is measured (PC, 2026-12-08)

RT60 within about 5 percent of target from 0.7 s to 21 s (50 s at the top, 5 percent under). Pitch intervals exact (0.0 cents) at
+-12, +7, -5, +-24 and +-0.25 semitones. Crush image rejection -122 dB at noon, -14 dB at full. Filter closes fully at 0 and
reaches 1.5 kHz high-pass at 127. Spread correlation 0.00 / +1.00 / 0.00 at 127 / 64 / 0. Mix 0 and bypass are bit-exact dry.
Bend Off is bit-identical. Level-matched: Init +0.7 / +1.3 dB against bypass, programs +0.2 to +2.9 dB (Self Oscillator is
exempt).

## CPU and memory

About 0.5 percent of one PC core per instance (about 160 times real time); the MPC is slower, expect a few percent. About 1.7 MB
of buffers per instance.

## Not implemented / honest notes

No real-time tempo features. Expression has one toe value. Pure sine test tones are smeared slightly by the delay-line shifter
(see docs/DESIGN.md). Several mappings are our reading of the manual (docs/DESIGN.md).

## Look

Deep navy folded-steel box with its top panel and jack nuts; seven bright-blue serrated knobs with a white pointer (four across the top, three staggered below), three small grey knobs down the left, two nickel footswitches, slab-style light-blue lettering printed on the face. The art is ours: a dead star that is a spinning record (grooves, crate label, bright ring), its light pulled into about 1,900 fine flowing strokes in three blues and white that swirl round every knob, a pale wedge of light holding PRESETS and three lamps, and a field of small stars and diamonds. The OURS panel (MORE tab) is a second, calmer navy box. The BENT page is the shared circuit-bent board.

## Status

0.1.2 (2026-12-10): skin only: the status LEDs glow when on and stay dark when off, so a footswitch's state reads at a glance (`tools/led_glow.py`). Built and tested offline 2026-12-10 (validator 0 errors / 0 warnings, host_sim PASS, Q-Links unchanged), released on GitHub 2026-12-10; tested on the MPC Key 61 (MPC OS 3.10.1.12) on 2026-12-10.

0.1.1 (skin only: new face and art) built and tested offline 2026-12-08; installed on the MPC Key 61 2026-12-08 (app restarted).
Tests on the final build 2026-12-08: DSP tests, validator 0 errors / 0 warnings, native + arm32 + arm64, host_sim PASS (20 / 20).

## Requirements

MPC OS 3.10.1 or later, with External plugins enabled (Preferences > Enhancements (Beta) > Enable
Enhancements and External Plugin Support). It also runs on the MPC Sample as Knob FX (firmware 1.4.0 or
later; MIDI Config > Dev Enhancements (Beta) > Custom Plug-In Support; install through the microSD card in
SD Card Access mode).

## Contact

Found a bug? Open an issue here with the plugin version, your MPC model and MPC OS version.
Anything else: [support@greasy.wtf](mailto:support@greasy.wtf). New releases and announcements:
[Discord](https://greasy.wtf/discord). Made something with it? We love being tagged:
[X @GreasyCratez](https://x.com/GreasyCratez) · [Instagram @greasy.wtf](https://instagram.com/greasy.wtf),
or post it in #show-and-tell on [Discord](https://greasy.wtf/discord).
All GreasyCratez plugins: [greasy.wtf/cratez](https://greasy.wtf/cratez).

## Licence

MIT licence. Copyright (c) 2026 GreasyCratez. No third-party DSP code; Barlow Semi Condensed, Rye and Sedgwick Ave (OFL) are used
for the skin art (licences in tools/fonts).

## Changes

* **0.1.3** (2026-12-12): Picking a preset in the MPC's PRESET menu now moves the knobs on the screen to the preset's values. Before, the sound changed but the knobs kept showing the old settings. Sound and parameters unchanged.
* **0.1.2** (2026-12-10): The status LED now glows when the pedal is on and stays dark when it is off, so the
  footswitch's state reads at a glance on the MPC screen. Skin only: sound, parameters and Q-Links unchanged.
* **0.1.1** (2026-12-09): First release: pedal face, MORE page, two pitch shifters in the tank, three preset slots, expression, BENT page, 20 programs.
