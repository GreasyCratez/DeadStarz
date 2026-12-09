# MIDI CC map (the pedal's chart, as our plugin sees it)

The plugin's parameters are the pedal's own values (0..127). Hardware knobs reach them through Q-Links; the CC numbers
below are the pedal's and are kept for reference and for the shared `mpc_cc_map` conventions.

| Parameter | CC | Notes |
|---|---|---|
| Volume | 7 | |
| Filter | 20 | |
| Pitch 1 | 16 | |
| Pitch 2 | 17 | |
| Crush | 19 | |
| Lag | 18 | |
| Multiply | 21 | called Feedback in the manual |
| Decay | 15 | |
| Mix | 14 | |
| Spread | 22 | |
| On (bypass) | 23 | CC value inverts: bypass in the chart is On here |
| Aux | 24 | |
| Aux Function | 80 | choice 0/1/2 on ranges 0-42 / 43-85 / 86-127 |
| Routing | 82 | choice 0/1/2 on the same ranges |
| Trails | 81 | |
| Expression | 11 | |
| MIDI Ch | 102 | |
| Save | 25 | |
| Preset, Exp Target, Exp Toe | none | no CC on the pedal |
| BENT parameters | none | ours |
