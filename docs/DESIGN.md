# Dead Starz design notes

Dead Starz is a GreasyCratez effect modelled on the Old Blood Noise Endeavors Dark Star V3 (stereo pitch-shifting pad
reverb). Everything here is our own code and artwork; no maker name, logo or artwork is used.

## Sources

- The pedal's published manual (oldbloodnoise.com, Dark Star V3 PDF): control names, MIDI chart, what each knob does.
- The manual's CC chart (read from its image, kept outside the repo). See `docs/CC-MAP.md`.
- A product photo of the face, used only to match colours, layout, hardware and the kind of art
  (`briefs/DeadStarz-ref/photo_front.jpg`, not shipped).

## Signal flow

Input, pre-delay (LAG), then two cross-coupled plate tanks (own delay lengths). A four-tap pitch shifter sits at the head of
each tank loop (PITCH 1 left tank, PITCH 2 right), the wet taps are read after the shifter. MULTIPLY feeds the post-effect wet
back into the input. CRUSH, FILTER (LP + HP), SPREAD matrix, VOLUME, MIX. HOLD gates the input and stretches the decay;
AUX Pitch adds +12 to both shifters; AUX Filter closes the low-pass.

## Our readings (the manual gives no numbers for these)

- LAG: 0..700 ms, squared taper. DECAY: RT60 0.3 s .. 90 s on an exponential curve.
- PITCH knob: dead zone at noon, detune up to 50 cents either side, then whole semitones to 12, then up to +-24.
- MULTIPLY: feedback of the wet into the input, scaled so noon-left is a few repeats and fully up self-oscillates.
- CRUSH: below noon sample-rate reduction (48 kHz down to 3 kHz), above noon drive (about +2 dB peak at the top).
- FILTER: left of noon low-pass (40 Hz .. 12 kHz), right of noon high-pass (up to 1.5 kHz).
- Presets: Live plus slots 1-3. SAVE stores the live values in the selected slot. A recalled slot plays its stored values
  until a control is moved (pedal behaviour). The pedal's 5 s hold to save is a SAVE button here.
- AUX hold/tap gestures became the Aux Function choice (Filter / Hold / Pitch) and the AUX footswitch.
- Expression: sweeps the chosen target from the knob (heel) to EXP TOE (toe); the pedal's per-parameter toe setting is
  simplified to one toe value.
- Mono modes: in Mono the right tank mirrors PITCH 1 (our reading of how the pedal handles PITCH 2 in mono).

## Known limit

A delay-line pitch shifter smears a pure sine that is off its window grid by up to fs/(2 W), about 12 Hz. The tests therefore
use 468.75 Hz (20 cycles per 2048 samples) to see the true interval. Music is unaffected, but a pure test tone through the
shifter can sound slightly chorused.

## Photo versus ours (PEDAL face)

Matched: navy enclosure, light-blue fluted knobs with a white pointer, three small grey knobs down the left, light-blue
print in a western display letter, the pale beam with three yellow lamps and a PRESETS button, AUX and ON/OFF footswitches in
the bottom corners, three jack nuts on the top edge, a lamp over each footswitch.

Not matched (on purpose or not possible):

- The real face has a large figure illustration; ours is an original black hole scene (flow lines, accretion ring) drawn in code.
- The real second row of knobs is staggered between the top row; ours sits directly under it so each Q-Link column is one
  tidy strip.
- Our face is a little wider than the photo, and has no real jacks or enclosure edge.
- The real PRESETS control is one small black switch; ours is a push button plus three touch lamps.
- AUX has no Q-Link (it is a touch footswitch); the face has an extra OURS panel and MORE tab for what the pedal does with
  gestures.
- Fonts differ (Rye for the western letter); the MPC draws live values in its own font.

## Q-Links

PEDAL: A Filter, Volume, Mix, Spread; B Pitch 1, Lag; C Pitch 2, Multiply; D Crush, Decay, Preset, On.
MORE: E Expression, Exp Toe, Aux Function, Routing; F MIDI Ch, Exp Target, Trails, Save.
BENT: Wobble, Dust, Starve, Leak | Skip, Hum, RAM, Bend. All "Column".

## Reskin 2026-12-08

Skin only (version 0.1.1). Real pedal (photo) versus ours before and after, part by part:

- Enclosure: real is a deep navy folded-steel box with a darker top panel and jack nuts. Before: flat panel, no depth. Now: satin
  paint, lit rounded edge, drop shadow, foreshortened top panel with three nickel jack nuts and two small sockets.
- Big knobs: real is bright blue, finely serrated skirt under a smooth cap, fat white pointer. Now a height-map knob (4x
  supersampled, top-left light, contact shadow), thinner pointer exact over all 127 frames.
- Small knobs: real is three grey knurled knobs with a short bar; same now.
- Footswitches: real is round nickel with a washer; now chrome environment-ramp shading (hex nut, bushing, round cap), with
  transparent room under the button for its legend so the Q-Link frame stays even.
- Lamps / PRESETS: milky pale-yellow lamps, a small black cap; same kind.
- Lettering: real is a light-blue western slab letter printed straight on the navy; ours is Rye with a soft dark halo, value
  windows are slim dark slots.
- Art: real is a figure with hair as a dense fine line illustration. Ours is original: flow-field streamlines (a spiral field
  with eddies, bent to run round every knob), about 1,900 tapered strokes in three blues and white in locks, black ink under
  them, sparse orbits and about 110 hand-drawn stars, diamonds, rings and spirals; the dead star is a record (grooves, track
  gaps, sheen, crate label) with a bright ring; the wedge of light carries PRESETS and three lamps.
- Panel: OURS is a second calmer navy box with screws, far orbits, the crate constellation and our Greasy.wtf logo.

Look-and-fix rounds (4): took over a draft (flow-field art, record star) that had never been built; (1) thinner pointers, finer
strokes, fewer white strokes, an extra eddy behind FILTER, darker paint; (2) shorter strokes (more of them), darker top panel;
(3) Q-Link frame warnings fixed by giving the stomp buttons a taller transparent cell and shrinking the AUX/ON lamps; (4) final
check of every page.

Still different from the photo: no figure (ours is the star and record by design); the real big concentric rings behind
FILTER are only suggested by an eddy; second knob row is directly under the first, not staggered between (one tidy Q-Link
strip each); no real enclosure thickness on the sides; lettering is Rye, not the maker's hand-cut slab.

## 3D skin, 0.2.0 (2026-12-14)

Same route as Chirpz (handbook references/pedal-3d-process.md). `tools/face_geom.py` holds the positions (the 0.1.x flat layout times 0.625), `tools/face_paint.py` lays the old art (drawn by `tools/legacy_skin.py`, cached in `tools/chassis/art_layer.png`) on the box texture, `tools/render_pedal.py` (Blender) bakes `chassis/pedal.png` and `anchors.json`, `tools/make_skin.py` adds the live parts and the deck. The 0.1.3 flat tools and skins are in `briefs/DeadStarz-0.1.3-backup/`. The AUX switch has no Q-Link, so on the deck it sits in column B's third row outside the Q-Link frame. Choice parameters (Preset, Aux Function, Routing, Exp Target) are deck knobs with a menu overlay instead of rows of keys.
