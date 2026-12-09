"""bent_spec.py - Dead Starz's BENT page: the reverb board after a circuit bender got to it (drawn by
tools/bent_board.py, the family's shared board; this file only says what is on Dead Starz's board).

The board: U1 the codec (ADC / DAC), U2 the reverb DSP, U3 the delay RAM, Y1 the clock crystal, C9 the modulation cap,
a supply trimmer and the 9 V battery. The bends:
  WOBBLE  a wet finger on the tank's modulation cap (C9)       -> the tail warbles, the allpasses swim
  DUST    a dirty contact on a RAM data line (bodge tap)       -> hiss and pops in the tank
  STARVE  a trimmer in the supply line                         -> starved rails: fewer bits, sag, dull
  LEAK    a lead from the DSP's output back to its input       -> the wet bleeds into the tank again
  SKIP    a jumper across two RAM address pins                 -> the pre-delay jumps about
  HUM     two body contacts on the input                       -> mains hum in the wet
  RAM     three jumpers on the RAM's word size                 -> 16 / 12 / 8 bit tank memory
  BEND    the toggle that switches all of it in (down = the stock reverb)
Periwinkle solder mask, a black hole in the copper (everything falls in and comes back round), REV GC-44.

Q-Links in COLUMNS (the house direction): left column (bank 1) Wobble, Dust, Starve, Leak; right column (bank 2)
Skip, Hum, RAM, BEND. The two-column layout is registered here at import (the Lost Hertz way), so bent_board.py stays
identical to MoodRing's master. The periwinkle mask and the black hole are registered here too.
"""

import math

import bent_board as bb

# ---- Dead Starz's own mask and mascot (added to the shared board's tables at import)
bb.MASKS.setdefault("periwinkle", dict(sub=(34, 36, 84), pour=(96, 104, 196), hi=(116, 124, 214), hi2=(150, 158, 236),
                                       hatch=(142, 150, 230), panel=(16, 17, 46), line=(236, 238, 255),
                                       dim=(214, 218, 250), edge=(18, 19, 52), bevel=(128, 136, 220)))

_mascot_mask = bb.mascot_mask


def _blackhole_mask(kind, x, y, s=1.0):
    """A black hole: a dark disc, a tilted accretion ring cut round it, three spiral arms and a few stars."""
    if kind != "blackhole":
        return _mascot_mask(kind, x, y, s)
    from PIL import Image, ImageDraw
    m = Image.new("L", (bb.W * bb.K, bb.H * bb.K), 0)
    d = ImageDraw.Draw(m)
    extras, dots = [], []

    def T(px, py):
        return (x + px * s, y + py * s)

    def ring(cx, cy, rx, ry, ang, fill):
        a = math.radians(ang)
        pts_ = []
        for k in range(72):
            t = 2 * math.pi * k / 72
            ex, ey = rx * math.cos(t), ry * math.sin(t)
            pts_.append(T(cx + ex * math.cos(a) - ey * math.sin(a), cy + ex * math.sin(a) + ey * math.cos(a)))
        d.polygon(bb.pts(pts_), fill=fill)

    ring(110, 100, 112, 30, -20, 255)            # the accretion ring (outer edge)
    ring(110, 100, 98, 21, -20, 0)               # ... hollowed out
    ax, ay = T(110, 100)
    bb._ell(d, ax, ay, 62 * s, 62 * s, 0)        # a clear moat round the hole
    bb._ell(d, ax, ay, 50 * s, 50 * s, 255)      # the hole
    for k in range(3):                           # spiral arms falling in, as gold line work
        pts_ = []
        for i in range(40):
            t = i / 39
            r = 128 - 70 * t
            th = math.radians(k * 120 + 160 * t - 20)
            pts_.append(T(110 + r * math.cos(th), 100 + r * 0.55 * math.sin(th)))
        extras.append((pts_, 1.6))
    for px_, py_, r_ in ((12, 30, 2.4), (214, 168, 2.2), (30, 176, 1.8), (200, 22, 1.8), (120, 12, 1.4)):
        q = T(px_, py_)
        dots.append((q[0], q[1], r_ * s))
    return m, extras, dots


bb.mascot_mask = _blackhole_mask

# ---- the two-column layout (registered into the shared board at import) --------------------------------------
COL_X = (40, 962)                 # left / right column of panels
ROW_Y = (44, 186, 328, 470)       # the four panels of a column, top to bottom


def _slot_box(row, col):
    """row 0 = the left column (spec "top"), row 1 = the right column (spec "bottom"); col = place, top to bottom."""
    return COL_X[row], ROW_Y[col], bb.SLOT_W, bb.SLOT_H


def _qlink_rects():
    """One tall rectangle per Q-Link bank (each column of four panels)."""
    return ["%d %d %d %d" % (x - 6, ROW_Y[0] - 6, bb.SLOT_W + 12, ROW_Y[3] + bb.SLOT_H - ROW_Y[0] + 12) for x in COL_X]


bb.slot_box = _slot_box
bb.qlink_rects = _qlink_rects
bb.SLOT_X = list(COL_X)


def qlink_columns(spec):
    """The two Q-Link banks as columns, top to bottom (parameter names)."""
    return [[c["param"] for c in spec["top"]], [c["param"] for c in spec["bottom"]]]


LPAD = bb.SLOT_W + 14             # left column: gold pads at x = 332, 14 px under each panel
RPAD = -14                        # right column: gold pads at x = 948, 14 px over each panel


def lpad(k):
    return (COL_X[0] + LPAD, ROW_Y[k] + bb.SLOT_H + 14)


def rpad(k):
    return (COL_X[1] + RPAD, ROW_Y[k] - 14)


# ---- the parts -------------------------------------------------------------------------------------------------
U1 = (470, 112)          # codec
U2 = (790, 112)          # the reverb DSP
U3 = (790, 214)          # the delay RAM
Y1 = (480, 300)          # clock crystal
C9 = (600, 330)          # the modulation cap (WOBBLE)
TRIM = (440, 440)        # the supply trimmer (STARVE)
BATT = (770, 462)        # 9 V battery
CONTACTS = ((868, 330), (916, 330))   # body contacts (HUM)
JMP = (700, 330)         # the word-size jumpers (RAM)


def parts(d, lyr):
    _ = lyr
    bb.dip(d, U1[0], U1[1], 8, 112, 58, ["CODEC", "ADC/DAC"], print_size=14)
    bb.silk_text(d, (U1[0] - 90, U1[1] + 20), "U1", 14)
    bb.dip(d, U2[0], U2[1], 16, 150, 58, ["DSP", "REVERB"], print_size=14)
    bb.silk_text(d, (U2[0] - 110, U2[1] + 20), "U2", 14)
    bb.dip(d, U3[0], U3[1], 8, 112, 58, ["SRAM", "1M x 16"], print_size=14)
    bb.silk_text(d, (U3[0] - 90, U3[1] + 20), "U3", 14)
    bb.crystal(d, Y1[0], Y1[1], "24.576")
    bb.silk_text(d, (Y1[0] - 10, Y1[1] - 32), "Y1", 13)
    bb.ceramic(d, C9[0], C9[1], 11, "C9")
    bb.silk_text(d, (C9[0] - 12, C9[1] + 20), "C9  MOD", 12)
    bb.trimpot(d, TRIM[0], TRIM[1], 28, 60)
    bb.silk_text(d, (TRIM[0] - 12, TRIM[1] + 22), "RV1", 13)
    bb.battery_9v(d, BATT[0], BATT[1], 150, 84)
    bb.silk_text(d, (BATT[0] + 40, BATT[1] - 22), "BT1  9V", 14, bold=True)
    for c in CONTACTS:
        bb.body_contact(d, c[0], c[1])
    for k in range(3):
        bb.silk_rect(d, (JMP[0] - 30 + k * 34 - 12, JMP[1] - 10, JMP[0] - 30 + k * 34 + 12, JMP[1] + 10), r=3)
    bb.silk_text(d, (JMP[0] - 40, JMP[1] + 16), "JP1  16 12 8", 12)
    bb.film_box(d, 560, 520, 34, 18, "100n")
    bb.silk_text(d, (556, 544), "C7", 12)
    bb.resistor(d, 440, 520, 520)
    bb.silk_text(d, (470, 496), "R9", 13)
    bb.resistor(d, 380, 450, 300)


SPEC = dict(
    mask="periwinkle",
    title="DEAD STARZ",
    rev="REV GC-44",
    mascot=("blackhole", 560, 190, 0.8),
    seed=44,
    top=[
        dict(kind="knob", param="Wobble", name="Wobble", pad_dx=LPAD, to=(C9[0] - 12, C9[1] - 12),
             path=bb.route_hv(lpad(0), (C9[0] - 12, C9[1] - 12))),
        dict(kind="knob", param="Dust", name="Dust", pad_dx=LPAD, to=(U3[0] - 40, U3[1] + 36),
             path=bb.route_hv(lpad(1), (U3[0] - 40, U3[1] + 36))),
        dict(kind="knob", param="Starve", name="Starve", pad_dx=LPAD, to=(TRIM[0] + 14, TRIM[1] + 6),
             path=bb.route_hv(lpad(2), (TRIM[0] + 14, TRIM[1] + 6))),
        dict(kind="knob", param="Leak", name="Leak", pad_dx=LPAD, to=(U2[0] - 40, U2[1] - 40),
             path=bb.route_hv(lpad(3), (U2[0] - 40, U2[1] - 40))),
    ],
    bottom=[
        dict(kind="knob", param="Skip", name="Skip", pad_dx=RPAD, to=(U3[0] + 40, U3[1] + 36),
             path=bb.route_hv(rpad(0), (U3[0] + 40, U3[1] + 36))),
        dict(kind="knob", param="Hum", name="Hum", pad_dx=RPAD, to=(CONTACTS[1][0], CONTACTS[1][1] - 12),
             path=bb.route_hv(rpad(1), (CONTACTS[1][0], CONTACTS[1][1] - 12))),
        dict(kind="seg", param="RAM", name="RAM", options=["16 bit", "12 bit", "8 bit"]),
        dict(kind="toggle", param="Bend", name="BEND"),
    ],
    traces=[
        [(U1[0] + 64, U1[1]), (U2[0] - 80, U2[1])],                              # codec -> DSP
        [(U2[0], U2[1] + 36), (U2[0], U3[1] - 36)],                              # DSP <-> RAM
        [(U1[0], U1[1] + 36), (U1[0], 250), (Y1[0] + 30, Y1[1])],                # codec <- clock
        [(Y1[0] + 30, Y1[1] + 6), (C9[0] - 20, C9[1])],                          # clock -> mod cap
        [(BATT[0] + 70, BATT[1]), (BATT[0] + 70, 400), (TRIM[0], 400), (TRIM[0], TRIM[1] - 14)],   # supply
    ],
    parts=parts,
    tape=[(520, 380, 70, 20, -8, 44)],
    wires=[
        ((U3[0] - 50, U3[1] + 30), (U3[0] - 70, U3[1] + 80), (U3[0] + 10, U3[1] + 80), (U3[0] + 20, U3[1] + 34), (240, 200, 40)),   # DUST tap
        ((U3[0] + 46, U3[1] + 30), (U3[0] + 80, U3[1] + 80), (U3[0] + 80, U3[1] + 10), (U3[0] + 56, U3[1] - 30), (60, 160, 236)),    # SKIP jumper
    ],
    leads=[((U2[0] + 70, U2[1] + 4), (U1[0] - 70, U1[1] - 14), -20, 160, (220, 40, 40), 50)],                 # LEAK: out -> in
    glue=[(TRIM[0] + 18, TRIM[1] + 8, 18, 12)],
    kapton=[(JMP[0] + 6, JMP[1] - 30, 56, 14, 8, 21)],
    sticker=(1190, 396),
    notes=[
        (404, 168, "all falls in", 19, -3),
        (610, 160, "round again", 19, 3),
        (330, 340, "wet finger here", 19, -4),
        (370, 488, "starve it", 19, 4),
        (860, 290, "lick here", 19, -3),
        (712, 372, "less bits", 19, 4),
        (560, 60, "no way out", 19, -3),
        (1130, 548, "flip it", 20, -5),
    ],
    arrows=[[(900, 560), (920, 552), (944, 540)]],
    skulls=[(1150, 120, 10)],
    stars=[(360, 250), (944, 500)],
    tag=(840, 395),
    legend=(360, 560),
)

PRODUCT = "Dead Starz"
TABS = ["PEDAL", "MORE", "BENT"]
ACTIVE = 2
DEMO = {"Wobble": (0.4, "40 %"), "Dust": (0.25, "25 %"), "Starve": (0.0, "Off"), "Leak": (0.35, "35 %"),
        "Skip": (0.5, "50 %"), "Hum": (0.15, "15 %"), "RAM": (1, ""), "Bend": (1, "")}
