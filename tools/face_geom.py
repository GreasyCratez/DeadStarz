"""Dead Starz face geometry, shared by the painter (face_paint.py) and the 3D bake (render_pedal.py). No dependencies.

Face units: 400 wide x 364 tall, origin top left. The layout is the 0.1.x flat face (legacy_skin.py, which was laid out
from the reference photo in briefs/DeadStarz-ref, never shipped) scaled by 0.625: u = (x - 10) * 0.625, v = (y - 40) * 0.625.
The pedal is seen from above, a little in front: the jack panel of the flat face is gone, the jacks are on the side walls.
Model space (Blender): inches, x to the right, y to the back (top of the pedal), z up, origin under the box's centre.
"""
FW, FH = 400, 364
PED_W = 4.60                         # inches across
PED_L = PED_W * FH / FW              # 4.19 long
PED_H = 1.55                         # box height
UNIT = PED_W / FW                    # inches per face unit
SCALE = 0.625                        # legacy pixels -> face units

BIG_R, SMALL_R = 25.0, 15.0          # knob radii, face units
BIG_H, SMALL_H = 0.40, 0.30          # knob heights, inches
# name -> (u, v)
BIG = {"Filter": (50.0, 33.75), "Pitch 1": (150.0, 33.75), "Pitch 2": (250.0, 33.75), "Crush": (350.0, 33.75),
       "Lag": (116.25, 118.75), "Multiply": (216.25, 118.75), "Decay": (316.25, 118.75)}
SMALL = {"Volume": (50.0, 110.0), "Mix": (50.0, 170.0), "Spread": (50.0, 230.0)}
KNOBS = dict(BIG, **SMALL)
FS = {"Aux": (50.0, 313.0), "On": (350.0, 313.0)}                    # footswitches
LEDS = {"Aux": (92.0, 298.0), "On": (308.0, 296.0),                  # their lamps ...
        "Pre1": (366.0, 210.0), "Pre2": (366.0, 239.0), "Pre3": (366.0, 267.5)}   # ... and the three preset lamps
LED_RS = {"Aux": 6.4, "On": 6.4, "Pre1": 5.0, "Pre2": 5.0, "Pre3": 5.0}
PRE_BTN = (318.75, 240.0)            # the PRESETS push button
PRE_R = 7.2
JACK_V = 150                         # the side jacks, face units from the top


def model_xy(u, v):
    """Face units -> model x, y."""
    return (u - FW / 2.0) * UNIT, (FH / 2.0 - v) * UNIT
