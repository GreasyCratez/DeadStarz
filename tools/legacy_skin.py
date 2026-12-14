#!/usr/bin/env python3
"""Dead Starz skin: writes Plugin Skins (TUI.json, Q-Links.json, every PNG) from code, plus screen previews.

The face follows the Dark Star V3-style enclosure it is modelled on (photo studied part by part, see docs/DESIGN.md,
"Reskin 2026-12-08"): a deep navy folded-steel box seen from the front with its top panel and jack nuts, seven bright-blue
serrated knobs with a fat white pointer (FILTER / PITCH 1 / PITCH 2 / CRUSH across the top, LAG / MULTIPLY / DECAY staggered
below), three small grey knobs down the left (VOLUME / MIX / SPREAD), a pale wedge of light that holds the PRESETS button
and three lamps, two nickel footswitches in the bottom corners, and light-blue slab lettering printed straight on the face.

The artwork is ours and is drawn here, stroke by stroke (nothing is copied or traced from the real pedal's illustration):
the dead star is a record (black disc, fine grooves, a centre label with our crate, a bright ring round the rim) and its
light is pulled into a few thousand fine engraved strokes: evenly spaced streamlines of a spiral flow field that swirl
across the face, curl into eddies and part round every knob. A field of small hand-drawn stars, diamonds and spirals fills
the navy. No brand, logo or product name of the real pedal anywhere; our name and GreasyCratez only.

Everything solid (knobs, footswitches, lamps, button, screws, the box itself) is a height map shaded by one top-left light,
rendered at 4x and scaled down; the footswitches use a chrome environment ramp.

Three tabs (function keys):
  PEDAL   the pedal face as four vertical strips (each one Q-Link bank, a column of up to four):
            A: FILTER, VOLUME, MIX, SPREAD   B: PITCH 1, LAG   C: PITCH 2, MULTIPLY   D: CRUSH, DECAY, PRESETS, ON/OFF
          The AUX footswitch sits at the bottom of strip A (a touch key, not on a Q-Link). To the right, the OURS box
          (things the pedal does through gestures or not at all: AUX function, routing, trails, expression, MIDI channel, save).
  MORE    the same screen; the Q-Links now drive the OURS box's two columns.
  BENT    the circuit-bent reverb board (tools/bent_board.py, shared by the family; tools/bent_spec.py), two Q-Link
          columns: Wobble, Dust, Starve, Leak | Skip, Hum, RAM 16/12/8 bit, BEND.

One layout table drives both the TUI.json and the preview renders, so the previews show exactly the geometry the MPC
gets (text is approximate: the MPC draws values in Titillium Web).

Usage:  make_skin.py <build/params.json> <out skins dir> [--preview <dir>] [--marker-font <path, mock-ups only>]
"""
import argparse
import json
import math
import os
import random
import shutil
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.environ.get("MPC_SDK") or os.path.join(HERE, "..", "..", ".."), "tools"))
from gen_ui import (Obj, obj, dump_json, entry, component_definition, action, knob_filmstrip_data,  # noqa: E402
                    button_data, knob_overlay_data, overlay_component)
import bent_board  # noqa: E402  the BENT page, shared look across the GreasyCratez family
import bent_spec   # noqa: E402

FONT_SEMI = os.path.join(HERE, "fonts", "BarlowSemiCondensed-SemiBold.ttf")
FONT_MED = os.path.join(HERE, "fonts", "BarlowSemiCondensed-Medium.ttf")
FONT_RYE = os.path.join(HERE, "fonts", "Rye-Regular.ttf")                 # OFL (Rye, Sorkin Type): the western display letter

# ------------------------------------------------------------------------------------------------------------------
# Parameters: a mirror of src/ds_params.h (checked against build/params.json)
# ------------------------------------------------------------------------------------------------------------------
PARAMS = ["Volume", "Filter", "Pitch 1", "Pitch 2", "Crush", "Lag", "Multiply", "Decay", "Mix", "Spread", "On", "Aux", "Preset",
          "Aux Function", "Routing", "Trails", "Expression", "Exp Target", "Exp Toe", "MIDI Ch", "Save",
          "Wobble", "Dust", "Starve", "Leak", "Skip", "Hum", "RAM", "Bend"]
P = {n: i for i, n in enumerate(PARAMS)}
EXP_TARGETS = ["Off", "Filter", "Decay", "Mix", "Lag", "Crush", "Multiply", "Pitch"]
CHOICES = {"Preset": ["Live", "1", "2", "3"], "Aux Function": ["Filter", "Hold", "Pitch"],
           "Routing": ["Mono", "Mono In Stereo Out", "Stereo"], "Exp Target": EXP_TARGETS, "RAM": ["16 bit", "12 bit", "8 bit"]}
BOOLS = ["On", "Aux", "Trails", "Save", "Bend"]


def H(name):
    return "Parameter %d" % P[name]


# ------------------------------------------------------------------------------------------------------------------
# Palette (sampled from the reference photo, then pushed a little for a backlit screen)
# ------------------------------------------------------------------------------------------------------------------
NAVY_HI, NAVY, NAVY_LO = (12, 70, 104), (8, 58, 90), (5, 44, 72)   # the enclosure paint (photo: 7, 66, 95)
INK = (4, 12, 21)                 # the black of the print, under the strokes
C_WHITE = (238, 250, 255)         # the three blues of the line work, and white
C_PALE = (150, 228, 250)
C_CYAN = (60, 198, 236)
C_ROYAL = (24, 112, 204)
C_DEEP = (14, 76, 150)
PRINT = (108, 200, 230)           # label print on the navy (photo: 80, 168, 194; brighter here to stay readable)
BEAM = (64, 206, 234)             # the wedge of light
BEAM_INK = (7, 38, 64)
KNOB_CAP, KNOB_SKIRT = (14, 150, 214), (8, 112, 172)
GREY = (98, 122, 136)
POINTER = (250, 252, 255)
LED_ON, LED_OFF = (255, 246, 176), (168, 172, 132)
VALTXT = (232, 244, 255)
OB_HI, OB_LO = (10, 54, 84), (5, 36, 60)
BG_TOP, BG_BOT = (9, 14, 24), (3, 6, 12)
W, HT = 1280, 628
SS = 4                            # supersampling of every piece of hardware

# Geometry (screen pixels)
FACE_X, FACE_W, FACE_Y, FACE_H = 10, 640, 6, 616
TOP_H = 34                        # the box's top panel (jacks), seen foreshortened above the face
CX = [90, 250, 410, 570]          # top row: FILTER, PITCH 1, PITCH 2, CRUSH
CX2 = [196, 356, 516]             # second row, staggered to the left as on the pedal: LAG, MULTIPLY, DECAY
KB, KS = 84, 52                   # big / small knob (film strip cell)
PW_B, PW_S = 86, 80               # value slot widths
ROW1, ROW2 = 94, 230              # big knob centres
SMALL_Y = [216, 312, 408]         # VOLUME, MIX, SPREAD centres
VAL_H = 22
STOMP, STOMP_Y = 80, 548
LED_S, LED_Y = 22, 497
STOMP_PAD = 17
STAR = (300, 440)                 # the dead star (a record)
STAR_R = 62
PRE_BTN = (520, 424)
PRE_LED = [(596, 376), (596, 422), (596, 468)]
OB_X, OB_W = 664, 606
OB_CX = [OB_X + 152, OB_X + 455]     # outboard Q-Link columns E, F
OBK = 68                             # outboard knob size
AW = FACE_X + FACE_W + 4             # width of the art canvas


# ------------------------------------------------------------------------------------------------------------------
# Small helpers
# ------------------------------------------------------------------------------------------------------------------
def font(path, size):
    return ImageFont.truetype(path, size)


def rgba(rgb, a=255):
    return tuple(rgb) + (a,)


def argb(rgb, a=255):
    return "%02x%02x%02x%02x" % (a, rgb[0], rgb[1], rgb[2])


def mix(c1, c2, t):
    return tuple(int(round(c1[i] + (c2[i] - c1[i]) * t)) for i in range(3))


def tracked(d, xy, text, fnt, fill, track=1.5, anchor="mm"):
    """Text with letter spacing. anchor 'mm' = centred on xy."""
    widths = [d.textlength(ch, font=fnt) for ch in text]
    total = sum(widths) + track * (len(text) - 1)
    x = xy[0] - total / 2 if anchor[0] == "m" else (xy[0] - total if anchor[0] == "r" else xy[0])
    asc, desc = fnt.getmetrics()
    y = xy[1] - (asc + desc) / 2 + desc * 0.35 if anchor[1] == "m" else xy[1]
    for ch, w_ in zip(text, widths):
        d.text((x, y), ch, font=fnt, fill=fill)
        x += w_ + track
    return total


def text_width(text, fnt, track):
    tmp = ImageDraw.Draw(Image.new("L", (4, 4)))
    return sum(tmp.textlength(ch, font=fnt) for ch in text) + track * (len(text) - 1)


def print_text(im, xy, text, fnt, fill, track=1.2, anchor="mm", outline=None, ow=2, halo=None, halo_r=4, halo_a=200,
               shadow=None, alpha=255):
    """Print a legend on the RGBA image the way the pedal's print does: optional soft dark halo, outline, offset shadow."""
    m = Image.new("L", im.size, 0)
    tracked(ImageDraw.Draw(m), xy, text, fnt, 255, track, anchor)
    bb = m.getbbox()
    if not bb:
        return
    pad = 16
    box = (max(0, bb[0] - pad), max(0, bb[1] - pad), min(im.width, bb[2] + pad), min(im.height, bb[3] + pad))
    mc = m.crop(box)

    def comp(mask, col, a=255, off=(0, 0)):
        if a != 255:
            mask = mask.point(lambda v: v * a // 255)
        patch = Image.new("RGBA", mask.size, tuple(col) + (0,))
        patch.putalpha(mask)
        im.alpha_composite(patch, (box[0] + off[0], box[1] + off[1]))

    if halo is not None:
        mh = mc.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(halo_r)).point(lambda v: min(255, int(v * 2.2)))
        comp(mh, halo, halo_a)
    if shadow is not None:
        comp(mc.filter(ImageFilter.MaxFilter(2 * ow + 1)) if outline is not None else mc, shadow[0], 255, shadow[1])
    if outline is not None:
        comp(mc.filter(ImageFilter.MaxFilter(2 * ow + 1)).filter(ImageFilter.GaussianBlur(0.5)).point(lambda v: min(255, int(v * 1.5))),
             outline)
    comp(mc, fill, alpha)


_GREASY = None


def greasy_alpha(w=None, h=None):
    """The Greasy.wtf logo (dripping Greasy script and the .wtf crate) as an L mask, w pixels wide or h tall. It comes
    from greasy_wtf.png beside this file, so the panel shows through the crate's lattice."""
    global _GREASY
    if _GREASY is None:
        _GREASY = Image.open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "greasy_wtf.png")).convert("L")
    if h is None:
        h = w * _GREASY.height / _GREASY.width
    h = max(1, int(round(h)))
    w = max(1, int(round(_GREASY.width * h / _GREASY.height)))
    return _GREASY.resize((w, h), Image.LANCZOS)


def greasy_mark(im, x, y, h, col, a=255, anchor="lt"):
    """Our mark, the Greasy.wtf logo, h pixels tall in one ink col, laid on im (RGB or RGBA). anchor is two letters,
    l/m/r then t/m/b, for the point x, y. Returns the box it took (x0, y0, w, h)."""
    m = greasy_alpha(h=h)
    w, h = m.size
    if a < 255:
        m = m.point(lambda v: v * a // 255)
    x0 = int(round(x - {"l": 0, "m": w / 2, "r": w}[anchor[0]]))
    y0 = int(round(y - {"t": 0, "m": h / 2, "b": h}[anchor[1]]))
    if im.mode == "RGBA":
        lay = Image.new("RGBA", (w, h), tuple(col[:3]) + (0,))
        lay.putalpha(m)
        im.alpha_composite(lay, (x0, y0))
    else:
        im.paste(tuple(col[:3]), (x0, y0, x0 + w, y0 + h), m)
    return x0, y0, w, h


def downsample(im, w, h):
    return im.resize((w, h), Image.LANCZOS)


def linear(w, h, c1, c2):
    """Top-to-bottom gradient."""
    t = np.linspace(0.0, 1.0, h, dtype=np.float32)[:, None, None]
    a = np.asarray(c1, np.float32) * (1 - t) + np.asarray(c2, np.float32) * t
    return to_img(np.broadcast_to(a, (h, w, 3)))


def to_img(rgb, alpha=None):
    im = Image.fromarray(np.clip(rgb, 0, 255).astype(np.uint8))
    if alpha is not None:
        im = im.convert("RGBA")
        im.putalpha(Image.fromarray((np.clip(alpha, 0, 1) * 255).astype(np.uint8)))
    return im


def gblur(a, radius):
    """Gaussian blur of a float array (separable, edges repeated)."""
    a = a.astype(np.float32)
    if radius <= 0.05:
        return a
    k = max(1, int(math.ceil(radius * 3)))
    wts = np.exp(-0.5 * (np.arange(-k, k + 1) / float(radius)) ** 2)
    wts = (wts / wts.sum()).astype(np.float32)
    for axis in (0, 1):
        pad = [(0, 0)] * a.ndim
        pad[axis] = (k, k)
        p = np.pad(a, pad, mode="edge")
        out = np.zeros_like(a)
        n_ = a.shape[axis]
        for i, w_ in enumerate(wts):
            sl = [slice(None)] * a.ndim
            sl[axis] = slice(i, i + n_)
            out += w_ * p[tuple(sl)]
        a = out
    return a


def sstep(t):
    t = np.clip(t, 0.0, 1.0)
    return t * t * (3 - 2 * t)


def rb(t):
    """Rounded bevel profile: 0 at the edge, 1 once t >= 1."""
    t = np.clip(t, 0.0, 1.0)
    return np.sqrt(1.0 - (1.0 - t) ** 2)


def smooth_noise(rs, w, h, cell):
    """Smooth value noise 0..1 with features about `cell` pixels wide."""
    cell = max(2, int(cell))
    gw, gh = w // cell + 4, h // cell + 4
    g = rs.rand(gh, gw).astype(np.float32)
    im = Image.fromarray(g).resize((gw * cell, gh * cell), Image.BICUBIC)
    return np.clip(np.asarray(im, np.float32)[cell:cell + h, cell:cell + w], 0.0, 1.0)


def frame(img, k, frames):
    hh = img.height // frames
    return img.crop((0, k * hh, img.width, (k + 1) * hh))


def check_params(params_json):
    with open(params_json, encoding="utf-8") as f:
        params = json.load(f)["params"]
    names = [p["name"] for p in params]
    if names != PARAMS:
        for i, (a, b) in enumerate(zip(names, PARAMS)):
            if a != b:
                sys.exit('make_skin: parameter %d is "%s", the skin expects "%s"' % (i, a, b))
        sys.exit("make_skin: the plugin has %d parameters, the skin expects %d" % (len(names), len(PARAMS)))
    for p in params:
        if p["name"] in CHOICES and p.get("choices") and p["choices"] != CHOICES[p["name"]]:
            sys.exit("make_skin: choices of %s differ: %s" % (p["name"], p["choices"]))


# ------------------------------------------------------------------------------------------------------------------
# Relief shading: one top-left light over a height map (the recipe of the family's fs_art.lit, numpy only)
# ------------------------------------------------------------------------------------------------------------------
_L = np.array([-0.46, -0.62, 0.64])
_L /= np.linalg.norm(_L)
_HV = _L + np.array([0.0, 0.0, 1.0])
_HV /= np.linalg.norm(_HV)


def normals(Hm):
    gy, gx = np.gradient(Hm.astype(np.float32))
    inv = 1.0 / np.sqrt(gx * gx + gy * gy + 1.0)
    return -gx * inv, -gy * inv, inv


def shade(Hm, amb=0.55, gloss=0.12, shin=16):
    """(diffuse factor, specular add) of a height map; a flat surface gets (1, 0)."""
    nx, ny, nz = normals(Hm)
    diff = np.clip(nx * _L[0] + ny * _L[1] + nz * _L[2], 0.0, None)
    sh = (amb + (1.0 - amb) * diff) / (amb + (1.0 - amb) * _L[2])
    sp = np.clip(nx * _HV[0] + ny * _HV[1] + nz * _HV[2], 0.0, 1.0) ** shin - _HV[2] ** shin
    return sh.astype(np.float32), (255.0 * gloss * np.clip(sp, 0.0, None)).astype(np.float32)


def lit(A, Hm, amb=0.55, gloss=0.12, shin=16):
    sh, sp = shade(Hm, amb, gloss, shin)
    return np.clip(np.asarray(A, np.float32) * sh[..., None] + sp[..., None], 0, 255)


def cast(Hm, dist, soft=2.0, k=0.25):
    """Shadow thrown by higher parts onto lower ones, away from the light (0 = lit .. 1 = in shadow)."""
    out = np.zeros_like(Hm, dtype=np.float32)
    for f in (0.35, 0.7, 1.0):
        dx, dy = int(round(dist * 0.6 * f)), int(round(dist * 0.8 * f))
        sh = np.roll(np.roll(Hm, dy, axis=0), dx, axis=1)
        out = np.maximum(out, np.clip((sh - Hm) * k / max(1.0, dist * f) - 0.05, 0.0, 1.0))
    return np.clip(gblur(out, soft), 0.0, 1.0)


def chrome_lit(Hm, xx, yy, n, rs, tint=(1.0, 0.965, 0.90)):
    """Satin nickel: the surface normal looks up an environment ramp (bright sky, dark horizon band, warm floor)."""
    nx, ny, nz = normals(Hm)
    e = -(0.52 * nx + 0.80 * ny)
    lum = np.interp(e, [-1.0, -0.62, -0.36, -0.12, 0.0, 0.16, 0.40, 0.66, 1.0],
                    [104.0, 44.0, 30.0, 100.0, 150.0, 192.0, 250.0, 255.0, 184.0]).astype(np.float32)
    flat = nz > 0.985
    lum = lum + flat * (-26.0 * (xx - n / 2) / n - 34.0 * (yy - n / 2) / n)
    lum = lum + (rs.rand(*Hm.shape).astype(np.float32) - 0.5) * 9.0
    return np.clip(lum[..., None] * np.asarray(tint, np.float32), 0, 255)


def grid(n, cx, cy):
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32)
    dx, dy = xx + 0.5 - cx, yy + 0.5 - cy
    return xx, yy, dx, dy, np.hypot(dx, dy), np.arctan2(dy, dx)


def with_shadow(rgb, alpha, sh_alpha):
    """Composite an object (rgb, alpha) over its own soft black contact shadow; returns an RGBA image."""
    out_a = alpha + (1.0 - alpha) * sh_alpha
    out = rgb * (alpha / np.maximum(out_a, 1e-4))[..., None]
    return to_img(out, out_a)


def contact(dx, dy, R, n, strength=0.62, spread=0.17):
    """Soft contact shadow of a round thing of radius R, thrown down-right."""
    rs_ = np.hypot(dx - n * 0.018, dy - n * 0.036)
    return strength * sstep((R * 1.07 - rs_) / (spread * R)) ** 1.3


# ------------------------------------------------------------------------------------------------------------------
# Hardware
# ------------------------------------------------------------------------------------------------------------------
def knob_strip(size, frames=127, sweep=300.0, style="blue"):
    """The pedal's knobs from above. blue: a finely serrated skirt under a smooth, slightly domed cap, matte bright-blue
    plastic, fat white pointer bar. grey: a small matte knob with a knurled edge and a short white bar."""
    n = size * SS
    c, cy = n / 2, n * 0.475
    xx, yy, dx, dy, r, th = grid(n, c, cy)
    if style == "blue":
        R, teeth = n * 0.452, 40
        rim = R * (1.0 - 0.052 * (1.0 - np.abs(np.sin(teeth * th / 2))) ** 1.25)
        rc = R * 0.80
        d_edge = rim - r
        skirt = 0.10 * R * rb(d_edge / (0.075 * R)) - 0.016 * R * np.cos(teeth * th) * np.clip((r - rc) / (R - rc), 0, 1)
        cap = 0.10 * R + 0.24 * R * rb((rc - r) / (0.12 * R)) + 0.05 * R * (1 - (r / rc) ** 2)
        Hm = np.where(r < rc, cap, np.where(d_edge > 0, skirt, 0.0)).astype(np.float32)
        A = np.where((r < rc)[..., None], np.asarray(KNOB_CAP, np.float32), np.asarray(KNOB_SKIRT, np.float32))
        rgb = lit(A, Hm, amb=0.52, gloss=0.20, shin=9)
        rgb *= (1.0 - 0.42 * cast(Hm, 0.10 * R, soft=0.012 * n) * (r >= rc))[..., None]
        rgb *= (1.0 - 0.10 * sstep((r - rc * 0.55) / (rc * 0.45)) * (r < rc))[..., None]       # the cap rolls off to its edge
        p0, p1, hw = 0.16 * R, 0.78 * R, 0.058 * R
    else:
        R, teeth = n * 0.44, 46
        rim = R * (1.0 - 0.02 * (0.5 + 0.5 * np.cos(teeth * th)))
        d_edge = rim - r
        Hm = (0.34 * R * rb(d_edge / (0.24 * R)) + 0.03 * R * (1 - np.clip(r / R, 0, 1) ** 2)
              + 0.012 * R * np.cos(teeth * th) * np.clip((r - 0.70 * R) / (0.30 * R), 0, 1))
        Hm = np.where(d_edge > 0, Hm, 0.0).astype(np.float32)
        A = np.broadcast_to(np.asarray(GREY, np.float32), (n, n, 3))
        rgb = lit(A, Hm, amb=0.50, gloss=0.16, shin=10)
        p0, p1, hw = 0.30 * R, 0.82 * R, 0.07 * R
    alpha = np.clip(d_edge + 0.5, 0.0, 1.0)
    base = with_shadow(rgb, alpha, contact(dx, dy, R, n))
    edge = mix(KNOB_CAP if style == "blue" else GREY, (0, 0, 0), 0.45)
    strip = Image.new("RGBA", (size, size * frames), (0, 0, 0, 0))
    for fi in range(frames):
        ang = math.radians(-90 - sweep / 2 + sweep * fi / (frames - 1))
        ux, uy = math.cos(ang), math.sin(ang)
        im = base.copy()
        dd = ImageDraw.Draw(im)
        for grow, col in ((SS * 0.9, rgba(edge, 150)), (0.0, rgba(POINTER))):
            h_ = hw + grow
            a0, a1 = p0 - grow, p1 + grow
            dd.polygon([(c + ux * a0 - uy * h_, cy + uy * a0 + ux * h_), (c + ux * a1 - uy * h_, cy + uy * a1 + ux * h_),
                        (c + ux * a1 + uy * h_, cy + uy * a1 - ux * h_), (c + ux * a0 + uy * h_, cy + uy * a0 - ux * h_)], fill=col)
        strip.paste(downsample(im, size, size), (0, fi * size))
    return strip


def stomp(size, pressed=False):
    """Footswitch from above: washer, hex nut, threaded bushing and the round button, all satin nickel."""
    n = size * SS
    c, cy = n / 2, n * 0.47
    xx, yy, dx, dy, r, th = grid(n, c, cy)
    rs = np.random.RandomState(5)
    u = n * 0.445
    dmax = np.full_like(r, -1e9)
    for k in range(6):
        a = math.radians(14 + 60 * k)
        dmax = np.maximum(dmax, dx * math.cos(a) + dy * math.sin(a))
    d_hex = 0.86 * u - dmax
    rbush, rcap = 0.71 * u, 0.575 * u
    h_w = 0.03 * u * rb((u - r) / (0.03 * u))
    h_n = 0.03 * u + 0.15 * u * rb(d_hex / (0.05 * u))
    h_b = 0.18 * u + 0.15 * u * rb((rbush - r) / (0.05 * u)) - 0.02 * u * np.exp(-((r - 0.645 * u) / (0.012 * u)) ** 2)
    lift = 0.12 if pressed else 0.26
    h_c = 0.33 * u + lift * u * rb((rcap - r) / (0.10 * u)) + 0.03 * u * (1 - np.clip(r / rcap, 0, 1) ** 2)
    Hm = np.where(r < rcap, h_c, np.where(r < rbush, h_b, np.where(d_hex > 0, h_n, np.where(r < u, h_w, 0.0)))).astype(np.float32)
    rgb = chrome_lit(Hm, xx, yy, n, rs)
    rgb *= (1.0 - 0.55 * cast(Hm, (0.05 if pressed else 0.11) * u, soft=0.012 * n))[..., None]
    rgb *= np.where(r < rcap, 0.86 if pressed else 0.92, 1.0)[..., None]
    alpha = np.clip(u - r + 0.5, 0.0, 1.0)
    out = downsample(with_shadow(rgb, alpha, contact(dx, dy, u, n, 0.66, 0.15)), size, size)
    tall = Image.new("RGBA", (size, size + STOMP_PAD), (0, 0, 0, 0))     # transparent room under the switch for its printed legend
    tall.paste(out, (0, 0))
    return tall


def lamp(size, on):
    """An LED the pedal's way: a small milky dome flush in the face, pale yellow, glowing when lit."""
    n = size * SS
    c = n / 2
    xx, yy, dx, dy, r, th = grid(n, c, c)
    R, Rr = n * 0.25, n * 0.31
    dome = np.where(r < R, 0.55 * R * np.sqrt(np.clip(1 - (r / R) ** 2, 0, 1)), 0.0).astype(np.float32)
    if on:
        t = np.clip(r / R, 0, 1)[..., None]
        A = np.asarray((255, 255, 236), np.float32) * (1 - t ** 1.6) + np.asarray(LED_ON, np.float32) * t ** 1.6
        rgb = np.clip(A * (0.94 + 0.06 * shade(dome, 0.7, 0.3, 20)[0][..., None]), 0, 255)
    else:
        rgb = lit(np.broadcast_to(np.asarray(LED_OFF, np.float32), (n, n, 3)), dome, amb=0.62, gloss=0.55, shin=22)
    ring = (r >= R)[..., None]
    rgb = np.where(ring, np.asarray((6, 20, 34), np.float32), rgb)
    alpha = np.clip(Rr - r + 0.5, 0, 1)
    im = to_img(rgb, alpha)
    if on:
        g = np.clip(0.80 * np.exp(-np.clip((r - R) / (n * 0.12), 0, None) ** 1.25), 0, 1) * (r >= Rr - 1)
        glow = to_img(np.broadcast_to(np.asarray(LED_ON, np.float32), (n, n, 3)), g)
        glow.alpha_composite(im)
        im = glow
    return downsample(im, size, size)


def led_strip(size):
    strip = Image.new("RGBA", (size, size * 2), (0, 0, 0, 0))
    strip.paste(lamp(size, False), (0, 0))
    strip.paste(lamp(size, True), (0, size))
    return strip


def press_button(size, on):
    """The PRESETS switch: a small black tactile cap in a dark seat. Ours also means LIVE: a pale halo when LIVE is selected."""
    n = size * SS
    c = n / 2
    xx, yy, dx, dy, r, th = grid(n, c, c)
    Rs, Rc = n * 0.30, n * 0.235
    Hm = np.where(r < Rc, 0.10 * n + 0.10 * n * rb((Rc - r) / (0.06 * n)) + 0.02 * n * (1 - (r / Rc) ** 2),
                  np.where(r < Rs, 0.02 * n * rb((Rs - r) / (0.02 * n)), 0.0)).astype(np.float32)
    A = np.where((r < Rc)[..., None], np.asarray((30, 32, 38), np.float32), np.asarray((12, 30, 46), np.float32))
    rgb = lit(A, Hm, amb=0.45, gloss=0.75, shin=26)
    rgb *= (1.0 - 0.5 * cast(Hm, 0.04 * n, soft=0.01 * n))[..., None]
    alpha = np.clip(Rs - r + 0.5, 0, 1)
    im = with_shadow(rgb, alpha, contact(dx, dy, Rs, n, 0.5, 0.2))
    if on:
        g = 0.95 * np.exp(-((r - Rs - 0.035 * n) / (0.035 * n)) ** 2)
        halo = to_img(np.broadcast_to(np.asarray((250, 255, 255), np.float32), (n, n, 3)), g)
        halo.alpha_composite(im)
        im = halo
    return downsample(im, size, size)


def screw(size):
    """A small pan-head screw with a slot (the OURS box's corners)."""
    n = size * SS
    c = n / 2
    xx, yy, dx, dy, r, th = grid(n, c, c)
    R = n * 0.40
    a = math.radians(32)
    slot = np.abs(-dx * math.sin(a) + dy * math.cos(a))
    Hm = 0.22 * R * rb((R - r) / (0.5 * R)) - 0.10 * R * np.clip(1 - slot / (0.11 * R), 0, 1) * (r < R * 0.86)
    Hm = np.where(r < R, Hm, 0.0).astype(np.float32)
    rgb = chrome_lit(Hm, xx, yy, n, np.random.RandomState(9), tint=(0.86, 0.90, 0.96))
    alpha = np.clip(R - r + 0.5, 0, 1)
    return downsample(with_shadow(rgb, alpha, contact(dx, dy, R, n, 0.5, 0.25)), size, size)


def lamp_key(text, on, w, h, size=16):
    """OURS box: a printed legend with its own lamp, in a shallow engraved plate. Touch to select; the lit one is chosen."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS - 1, h * SS - SS - 1], radius=7 * SS,
                        fill=(2, 12, 24, 150) if not on else (10, 44, 70, 215),
                        outline=rgba(PRINT, 80) if not on else rgba(LED_ON, 235), width=int(SS * (1.2 if not on else 1.6)))
    im = downsample(big, w, h)
    ls = min(h - 8, 20)
    fnt = font(FONT_SEMI, size)
    tw = text_width(text, fnt, 0.8)
    x0 = (w - (ls + 2 + tw)) / 2
    im.alpha_composite(lamp(ls, on), (int(round(x0 - 2)), (h - ls) // 2))
    tracked(ImageDraw.Draw(im), (x0 + ls + 1, h / 2), text, fnt, rgba((255, 255, 255) if on else PRINT), track=0.8, anchor="lm")
    return im


def push_key(text, w, h, down):
    """OURS box: SAVE, a momentary black cap with its legend."""
    big = Image.new("RGBA", (w * SS, h * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([SS, SS, w * SS - SS - 1, h * SS - SS - 1], radius=7 * SS,
                        fill=(2, 12, 24, 150) if not down else (10, 44, 70, 215),
                        outline=rgba(PRINT, 80) if not down else rgba(C_WHITE, 235), width=int(SS * (1.2 if not down else 1.6)))
    im = downsample(big, w, h)
    bs = h - 6
    fnt = font(FONT_SEMI, 17)
    tw = text_width(text, fnt, 1.2)
    x0 = (w - (bs + 2 + tw)) / 2
    im.alpha_composite(press_button(bs, down), (int(round(x0 - 3)), 3))
    tracked(ImageDraw.Draw(im), (x0 + bs + 1, h / 2), text, fnt, rgba((255, 255, 255) if down else PRINT), track=1.2, anchor="lm")
    return im


def value_slot(pw):
    """The little window a live value sits in: an engraved dark slot with a fine pale keyline."""
    big = Image.new("RGBA", (pw * SS, VAL_H * SS), (0, 0, 0, 0))
    d = ImageDraw.Draw(big)
    d.rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=6 * SS, fill=(2, 10, 20, 205))
    d.rounded_rectangle([0, 0, pw * SS - 1, VAL_H * SS - 1], radius=6 * SS, outline=rgba(C_CYAN, 80), width=SS)
    d.line([(7 * SS, SS * 1.6), (pw * SS - 7 * SS, SS * 1.6)], fill=(0, 0, 0, 150), width=SS)
    return downsample(big, pw, VAL_H)


def draw_crate(d, cx, cy, s, col, k=1.0, records=True):
    """Our icon: a record crate, front view (slats, hand hole, a few records standing in it). s = width in pixels, k = scale."""
    w, h = s * k, s * 0.62 * k
    x0, y0 = cx * k - w / 2, cy * k - h / 2 + s * 0.10 * k
    lw = max(1, int(round(s * 0.055 * k)))
    if records:
        for i, f in enumerate((0.20, 0.40, 0.60, 0.80)):
            rx = x0 + w * f
            top = y0 - s * (0.26 if i % 2 == 0 else 0.20) * k
            d.rounded_rectangle([rx - s * 0.055 * k, top, rx + s * 0.055 * k, y0 + 1], radius=s * 0.04 * k, fill=col)
    slat = h / 3.0
    for j in range(3):
        d.rounded_rectangle([x0, y0 + j * slat + lw * 0.5, x0 + w, y0 + (j + 1) * slat - lw * 0.5], radius=lw, outline=col, width=lw)
    d.rounded_rectangle([cx * k - w * 0.17, y0 + slat * 0.30, cx * k + w * 0.17, y0 + slat * 0.70], radius=slat * 0.2, fill=col)


# ------------------------------------------------------------------------------------------------------------------
# The artwork (ours): the dead star's light pulled into engraved strokes. Evenly spaced streamlines of a flow field.
# ------------------------------------------------------------------------------------------------------------------
G = 2                    # flow / occupancy grid cells per pixel
PAD = 80                 # occupancy padding (cells)
STEP = 1.25              # streamline step (pixels)
EDDIES = [(92, 112, 78, 1, 0.9), (178, 368, 34, 1, 0.97), (208, 566, 30, 1, 0.97), (158, 150, 22, 1, 0.95), (36, 300, 26, 1, 0.9)]
MASS_EDGE = [(176, 30), (208, 96), (240, 168), (258, 250), (268, 318), (290, 358), (330, 378), (346, 398)]
MASS_TAIL = [(338, 490), (352, 522), (347, 574), (356, 640)]


def catmull(pts, n=12):
    Pn = [np.array(p, float) for p in pts]
    out = []
    for i in range(len(Pn) - 1):
        p0, p1, p2, p3 = Pn[max(i - 1, 0)], Pn[i], Pn[i + 1], Pn[min(i + 2, len(Pn) - 1)]
        for k in range(n):
            t = k / n
            out.append(0.5 * ((2 * p1) + (-p0 + p2) * t + (2 * p0 - 5 * p1 + 4 * p2 - p3) * t * t + (-p0 + 3 * p1 - 3 * p2 + p3) * t ** 3))
    out.append(Pn[-1])
    return [(float(p[0]), float(p[1])) for p in out]


def beam_poly(grow=0.0):
    sx, sy = STAR
    a0, a1 = math.radians(-17), math.radians(13)
    rr = STAR_R + 3
    ex = FACE_X + FACE_W + 6
    return [(sx + rr * math.cos(a0), sy + rr * math.sin(a0) - grow), (ex, 300 - grow), (ex, 492 + grow),
            (sx + rr * math.cos(a1), sy + rr * math.sin(a1) + grow)]


def mass_mask():
    """The silhouette of the dense stroke mass (L image, AW x HT): left and bottom of the face, hugging the star."""
    m = Image.new("L", (AW, HT), 0)
    poly = [(0, 30)] + catmull(MASS_EDGE) + catmull(MASS_TAIL) + [(0, 640)]
    ImageDraw.Draw(m).polygon(poly, fill=255)
    return m


def build_flow(obstacles, rs, wavy):
    """Unit direction field (U, V) and its confidence M on the G-times grid: a clockwise spiral into the star, made wavy
    by smooth noise, with small eddies, and bent so that it runs round every knob instead of into it."""
    gh, gw = HT * G, AW * G
    gy, gx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    X, Y = (gx + 0.5) / G, (gy + 0.5) / G
    dx, dy = X - STAR[0], Y - STAR[1]
    r = np.hypot(dx, dy) + 1e-3
    rx, ry = dx / r, dy / r
    tx, ty = -ry, rx
    al = np.radians(12.0 + 20.0 * np.exp(-r / 120.0))
    u, v = tx * np.cos(al) - rx * np.sin(al), ty * np.cos(al) - ry * np.sin(al)
    ph = (smooth_noise(rs, gw, gh, 150 * G) - 0.5) * 1.5 + (smooth_noise(rs, gw, gh, 64 * G) - 0.5) * 0.5
    ph *= np.clip((r - 84) / 150.0, 0, 1) * wavy
    cs, sn = np.cos(ph), np.sin(ph)
    u, v = u * cs - v * sn, u * sn + v * cs
    for (ex, ey, rho, spin, k) in EDDIES:
        ddx, ddy = X - ex, Y - ey
        rr = np.hypot(ddx, ddy) + 1e-3
        w = k * np.exp(-(rr / rho) ** 2)
        eu, ev = spin * (-ddy / rr) * 0.95 - (ddx / rr) * 0.30, spin * (ddx / rr) * 0.95 - (ddy / rr) * 0.30
        u, v = u * (1 - w) + eu * w, v * (1 - w) + ev * w
    for (ox, oy, a) in obstacles:
        ddx, ddy = X - ox, Y - oy
        rr = np.hypot(ddx, ddy) + 1e-3
        nx_, ny_ = ddx / rr, ddy / rr
        s = sstep((rr - a) / (0.85 * a))
        vr = u * nx_ + v * ny_
        u, v = u - vr * nx_ * (1 - s), v - vr * ny_ * (1 - s)
    m = np.hypot(u, v)
    return u / np.maximum(m, 1e-3), v / np.maximum(m, 1e-3), m, r


def star_art(obstacles, keep_rects, clear_rects):
    """The print of the face as an RGBA layer (AW x HT): black ink under a few thousand tapered strokes, sparse orbits and
    hand-drawn stars on the navy, the wedge of light, and the record that is the dead star.
    obstacles: (cx, cy, r) of knobs and footswitches; keep_rects: nothing at all is drawn there (value slots);
    clear_rects: no orbit lines or star glyphs there (legends on the navy)."""
    rs = np.random.RandomState(1208)
    rnd = random.Random(1208)
    gh, gw = HT * G, AW * G
    mass = np.asarray(mass_mask(), np.float32) / 255.0
    wavy = np.asarray(Image.fromarray(gblur(mass, 16)).resize((gw, gh), Image.BILINEAR), np.float32)
    U, V, M, RAD = build_flow(obstacles, rs, 0.12 + 0.88 * wavy)
    # --- where the strokes are dense, how far apart, how fat, how bright (all on the 1x grid) ---
    n_edge = smooth_noise(rs, AW, HT, 16)
    dense = (gblur(mass, 12) + (n_edge - 0.5) * 0.62) > 0.5
    yy, xx = np.mgrid[0:HT, 0:AW].astype(np.float32)
    dark = sstep((228 - yy + 0.10 * (xx - 100)) / 96.0)             # the upper left: thin lines on black
    n_sep = smooth_noise(rs, AW, HT, 46)
    sep_dense = ((2.35 + 0.85 * n_sep) * (1.0 + 0.40 * dark)).astype(np.float32)
    sep_sparse = 24.0 + 18.0 * smooth_noise(rs, AW, HT, 70)
    sep = np.where(dense, sep_dense, sep_sparse).astype(np.float32)
    u1, v1 = U[G // 2::G, G // 2::G], V[G // 2::G, G // 2::G]

    def along(f, hs=(9.0, 6.0, 4.0, 2.5), n_it=14):
        """Smear a field along the flow (and not across it), then spread it back to 0..1 by rank: locks of strokes."""
        for h_ in hs:
            xa = np.clip(np.rint(xx + h_ * u1), 0, AW - 1).astype(np.intp)
            ya = np.clip(np.rint(yy + h_ * v1), 0, HT - 1).astype(np.intp)
            xb = np.clip(np.rint(xx - h_ * u1), 0, AW - 1).astype(np.intp)
            yb = np.clip(np.rint(yy - h_ * v1), 0, HT - 1).astype(np.intp)
            for _ in range(n_it):
                f = 0.5 * f + 0.25 * (f[ya, xa] + f[yb, xb])
        order = np.argsort(f, axis=None)
        rank = np.empty(f.size, np.float32)
        rank[order] = np.linspace(0.0, 1.0, f.size, dtype=np.float32)
        return rank.reshape(f.shape)

    n_lock = along(smooth_noise(rs, AW, HT, 11))                    # which blue a lock of strokes is
    n_shade = along(smooth_noise(rs, AW, HT, 44), n_it=8)           # lit and shadowed zones of the mass
    # --- occupancy: A stops new seeds (full separation), B stops running lines (half separation) ---
    occA = np.zeros((gh + 2 * PAD, gw + 2 * PAD), np.uint8)
    occB = np.zeros_like(occA)
    discs = {}

    def disc(rad):
        if rad not in discs:
            y_, x_ = np.mgrid[-rad:rad + 1, -rad:rad + 1]
            discs[rad] = (x_ * x_ + y_ * y_ <= rad * rad).astype(np.uint8)
        return discs[rad]

    def stamp(arr, x, y, rad):
        ix, iy = int(x * G) + PAD, int(y * G) + PAD
        arr[iy - rad:iy + rad + 1, ix - rad:ix + rad + 1] |= disc(rad)

    def block(x0, y0, x1, y1, arrs=(occA, occB)):
        for arr in arrs:
            arr[max(0, int(y0 * G) + PAD):int(y1 * G) + PAD, max(0, int(x0 * G) + PAD):int(x1 * G) + PAD] = 1

    x_lo, x_hi, y_lo, y_hi = FACE_X + 1.0, FACE_X + FACE_W - 1.0, FACE_Y + TOP_H + 3.0, FACE_Y + FACE_H - 1.0
    block(-40, -40, x_lo, HT + 40)
    block(x_hi, -40, AW + 40, HT + 40)
    block(-40, -40, AW + 40, y_lo)
    block(-40, y_hi, AW + 40, HT + 40)
    for (ox, oy, a) in obstacles:
        stamp(occA, ox, oy, int((a - 1) * G))
        stamp(occB, ox, oy, int((a - 3) * G))
    stamp(occA, STAR[0], STAR[1], int((STAR_R + 9) * G))
    stamp(occB, STAR[0], STAR[1], int((STAR_R + 6) * G))
    bm = Image.new("L", (gw + 2 * PAD, gh + 2 * PAD), 0)
    ImageDraw.Draw(bm).polygon([(x * G + PAD, y * G + PAD) for x, y in beam_poly(3.0)], fill=1)
    bm = np.asarray(bm, np.uint8)
    occA |= bm
    occB |= bm
    for (x, y, w_, h_) in keep_rects:
        block(x - 2, y - 2, x + w_ + 2, y + h_ + 2)
    sparse_only = np.zeros_like(occA)                       # legends on the navy: no orbit lines through them
    for (x, y, w_, h_) in clear_rects:
        block(x - 3, y - 3, x + w_ + 3, y + h_ + 3, (sparse_only,))

    def free(arr, x, y):
        return not arr[int(y * G) + PAD, int(x * G) + PAD]

    def trace(x0, y0):
        s0 = float(sep[int(y0), int(x0)])
        is_dense = bool(dense[int(y0), int(x0)])
        own = {}
        cell = max(2.0, s0)
        lag = int(2.5 * s0 / STEP) + 3

        def run(sgn, idx0):
            pts, x, y, idx = [], x0, y0, idx0
            for _ in range(2600):
                iy, ix = int(y * G), int(x * G)
                if M[iy, ix] < 0.22:
                    break
                xm, ym = x + 0.5 * STEP * sgn * float(U[iy, ix]), y + 0.5 * STEP * sgn * float(V[iy, ix])
                iy, ix = int(ym * G), int(xm * G)
                if not (0 <= iy < gh and 0 <= ix < gw):
                    break
                x, y = x + STEP * sgn * float(U[iy, ix]), y + STEP * sgn * float(V[iy, ix])
                if not (x_lo < x < x_hi and y_lo < y < y_hi):
                    break
                gyi, gxi = int(y * G) + PAD, int(x * G) + PAD
                if occB[gyi, gxi]:
                    break
                d_here = bool(dense[int(y), int(x)])
                if not d_here and sparse_only[gyi, gxi]:
                    break
                if d_here and not is_dense:                              # an orbit stays out of the mass
                    break
                if is_dense and not d_here and rnd.random() < 0.10:      # leaving the mass: the lock frays out
                    break
                idx += sgn
                key = (int(x / cell), int(y / cell))
                hit = False
                lim = (0.55 * s0) ** 2
                for ky in (key[1] - 1, key[1], key[1] + 1):
                    for kx in (key[0] - 1, key[0], key[0] + 1):
                        for (j, px, py) in own.get((kx, ky), ()):
                            if abs(j - idx) > lag and (px - x) ** 2 + (py - y) ** 2 < lim:
                                hit = True
                if hit:
                    break
                own.setdefault(key, []).append((idx, x, y))
                pts.append((x, y))
            return pts

        own[(int(x0 / cell), int(y0 / cell))] = [(0, x0, y0)]
        fwd = run(1, 0)
        back = run(-1, 0)
        return back[::-1] + [(x0, y0)] + fwd, is_dense

    lines = []
    for spacing, lmin_d, lmin_s in ((9.0, 120.0, 170.0), (5.0, 60.0, 110.0), (3.2, 26.0, 70.0), (2.2, 12.0, 50.0), (1.6, 7.0, 50.0)):
        cand = []
        y = y_lo + 1
        while y < y_hi - 1:
            x = x_lo + 1
            while x < x_hi - 1:
                cand.append((x + rnd.uniform(0, spacing * 0.8), y + rnd.uniform(0, spacing * 0.8)))
                x += spacing
            y += spacing
        rnd.shuffle(cand)
        for (x0, y0) in cand:
            if not (x_lo < x0 < x_hi and y_lo < y0 < y_hi) or not free(occA, x0, y0):
                continue
            pts, is_dense = trace(x0, y0)
            if (len(pts) - 1) * STEP < (lmin_d if is_dense else lmin_s):
                continue
            lines.append((pts, is_dense))
            for k, (px, py) in enumerate(pts):
                s_ = float(sep[int(py), int(px)])
                if not is_dense:
                    s_ = max(s_, 14.0)
                    if k % 3:
                        continue
                stamp(occA, px, py, max(1, int(round((s_ if not is_dense else 0.82 * s_) * G))))
                stamp(occB, px, py, max(1, int(round(0.5 * s_ * G))))

    # --- ink: every streamline is cut into tapered strokes; a lock of neighbours shares a blue ---
    S = 3
    lay = Image.new("RGBA", (AW * S, HT * S), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    cov = Image.new("L", (AW * S, HT * S), 0)               # where the dense strokes are (for the black under them)
    dc = ImageDraw.Draw(cov)
    n_strokes = 0

    def ribbon(pts, wmax, col, ta, tb, mark):
        nonlocal n_strokes
        n_ = len(pts)
        if n_ < 3:
            return
        left, right = [], []
        for i, (x, y) in enumerate(pts):
            ax, ay = pts[max(i - 1, 0)]
            bx, by = pts[min(i + 1, n_ - 1)]
            tx_, ty_ = bx - ax, by - ay
            ln = math.hypot(tx_, ty_) or 1.0
            nx_, ny_ = -ty_ / ln, tx_ / ln
            t = i / (n_ - 1)
            w_ = wmax * min(1.0, (t / ta) ** 0.75 if ta > 0 else 1.0, ((1 - t) / tb) ** 0.75 if tb > 0 else 1.0)
            w_ = max(w_, 0.34) * 0.5 * S
            left.append((x * S + nx_ * w_, y * S + ny_ * w_))
            right.append((x * S - nx_ * w_, y * S - ny_ * w_))
        poly = left + right[::-1]
        d.polygon(poly, fill=col)
        if mark:
            dc.polygon(poly, fill=255)
        n_strokes += 1

    for pts, is_dense in lines:
        if not is_dense:                                    # an orbit on the navy: one thin line, some of them dashed
            col = rgba(mix(C_CYAN, PRINT, 0.5), rnd.randint(95, 150))
            if rnd.random() < 0.4:
                i, on_ = 0, True
                while i < len(pts) - 2:
                    ln_ = rnd.randint(4, 8) if on_ else rnd.randint(3, 5)
                    if on_:
                        ribbon(pts[i:i + ln_ + 1], 1.05, col, 0.0, 0.0, False)
                    i += ln_
                    on_ = not on_
            else:
                ribbon(pts, 1.15, col, 0.12, 0.12, False)
            continue
        i = 0
        whole = rnd.random() < 0.10
        while i < len(pts) - 3:
            ln_ = len(pts) - i if whole else int(min(300.0, max(12.0, rnd.lognormvariate(math.log(17.0), 0.6))) / STEP)
            seg = pts[i:i + ln_ + 1]
            i += ln_ + rnd.randint(1, 3)
            if len(seg) < 4:
                continue
            mx, my = seg[len(seg) // 2]
            ix, iy = int(mx), int(my)
            dk = float(dark[iy, ix])
            near = max(0.0, 1.0 - (math.hypot(mx - STAR[0], my - STAR[1]) - STAR_R) / 90.0)
            lock = float(n_lock[iy, ix]) + rnd.uniform(-0.05, 0.05) + 0.18 * near - 0.25 * dk
            shd = float(n_shade[iy, ix])
            if lock < 0.12:
                col, frac = (C_ROYAL if rnd.random() < 0.8 else C_DEEP), 0.60
            elif lock < 0.50:
                col, frac = C_CYAN, 0.62
            elif lock < 0.88:
                col, frac = C_PALE, 0.66
            else:
                col, frac = C_WHITE, 0.68
            frac *= (0.42 + 0.64 * float(sstep((shd - 0.15) / 0.55))) * (1.0 - 0.40 * dk) * rnd.uniform(0.9, 1.08)
            wmax = max(0.75, float(sep_dense[iy, ix]) * frac)
            ribbon(seg, wmax, rgba(col), rnd.uniform(0.12, 0.5), rnd.uniform(0.12, 0.5), True)

    # --- stars, diamonds, rings, spirals on the navy (and paler ones inside the beam) ---
    forb = Image.new("L", (AW, HT), 0)
    fd = ImageDraw.Draw(forb)
    for (ox, oy, a) in obstacles:
        fd.ellipse([ox - a - 9, oy - a - 9, ox + a + 9, oy + a + 9], fill=255)
    for (x, y, w_, h_) in list(keep_rects) + list(clear_rects):
        fd.rectangle([x - 9, y - 9, x + w_ + 9, y + h_ + 9], fill=255)
    fd.ellipse([STAR[0] - STAR_R - 16, STAR[1] - STAR_R - 16, STAR[0] + STAR_R + 16, STAR[1] + STAR_R + 16], fill=255)
    forb = np.asarray(forb) > 0
    forb |= gblur(dense.astype(np.float32), 5) > 0.04
    beam_m = Image.new("L", (AW, HT), 0)
    ImageDraw.Draw(beam_m).polygon(beam_poly(0.0), fill=255)
    beam_in = np.asarray(beam_m.filter(ImageFilter.MinFilter(15))) > 0
    beam_near = np.asarray(beam_m.filter(ImageFilter.MaxFilter(15))) > 0
    placed = []
    glyphs = []
    tries = 0
    while len(placed) < 128 and tries < 9000:
        tries += 1
        gx_, gy_ = rnd.uniform(x_lo + 12, x_hi - 12), rnd.uniform(y_lo + 8, y_hi - 10)
        ix, iy = int(gx_), int(gy_)
        if forb[iy, ix] or (beam_near[iy, ix] and not beam_in[iy, ix]):
            continue
        dmin = 25 if not beam_in[iy, ix] else 30
        if any((gx_ - px) ** 2 + (gy_ - py) ** 2 < dmin * dmin for px, py in placed):
            continue
        placed.append((gx_, gy_))
        glyphs.append((gx_, gy_, bool(beam_in[iy, ix])))
    for (gx_, gy_, in_beam) in glyphs:
        col = rgba((214, 246, 255), 215) if in_beam else rgba(mix(C_PALE, C_WHITE, rnd.random() * 0.5), rnd.randint(200, 255))
        lw = int(round(S * 1.25))
        x, y = gx_ * S, gy_ * S
        kind = rnd.choices(("dot", "spark", "dia", "ring", "dots", "spiral", "tee", "hatch"), (24, 20, 14, 12, 8, 6, 5, 11))[0]
        if kind == "dot":
            q = rnd.uniform(1.0, 1.9) * S
            d.ellipse([x - q, y - q, x + q, y + q], fill=col)
        elif kind == "spark":
            l0, l1 = 2.2 * S, rnd.uniform(5.0, 8.5) * S
            a0 = rnd.uniform(-0.12, 0.12)
            for k in range(4):
                a = a0 + k * math.pi / 2
                f = 1.0 if k % 2 == 0 else 0.72
                d.line([(x + math.cos(a) * l0, y + math.sin(a) * l0), (x + math.cos(a) * l1 * f, y + math.sin(a) * l1 * f)], fill=col, width=lw)
            if rnd.random() < 0.6:
                for k in range(4):
                    a = a0 + math.pi / 4 + k * math.pi / 2
                    q = 0.8 * S
                    px, py = x + math.cos(a) * l1 * 0.62, y + math.sin(a) * l1 * 0.62
                    d.ellipse([px - q, py - q, px + q, py + q], fill=col)
        elif kind in ("dia", "hatch"):
            hs = rnd.uniform(5.0, 8.5) * S
            a0 = rnd.uniform(-0.35, 0.35)
            pts_ = [(x + math.sin(a0 + k * math.pi / 2) * hs * (1.0 if k % 2 == 0 else 0.86),
                     y - math.cos(a0 + k * math.pi / 2) * hs * (1.0 if k % 2 == 0 else 0.86)) for k in range(4)]
            if in_beam and rnd.random() < 0.6:
                d.polygon(pts_, fill=rgba((176, 236, 252), 235))
            else:
                d.line(pts_ + [pts_[0]], fill=col, width=lw, joint="curve")
                if kind == "hatch":
                    for f in (0.3, 0.5, 0.7):
                        p_a = (pts_[0][0] + (pts_[3][0] - pts_[0][0]) * f, pts_[0][1] + (pts_[3][1] - pts_[0][1]) * f)
                        p_b = (pts_[1][0] + (pts_[2][0] - pts_[1][0]) * f, pts_[1][1] + (pts_[2][1] - pts_[1][1]) * f)
                        q_a = (p_a[0] + (p_b[0] - p_a[0]) * 0.22, p_a[1] + (p_b[1] - p_a[1]) * 0.22)
                        q_b = (p_a[0] + (p_b[0] - p_a[0]) * 0.78, p_a[1] + (p_b[1] - p_a[1]) * 0.78)
                        d.line([q_a, q_b], fill=col, width=lw)
        elif kind == "ring":
            q = rnd.uniform(2.8, 4.2) * S
            d.ellipse([x - q, y - q, x + q, y + q], outline=col, width=lw)
            if rnd.random() < 0.5:
                d.ellipse([x - S * 0.8, y - S * 0.8, x + S * 0.8, y + S * 0.8], fill=col)
        elif kind == "dots":
            a0 = rnd.uniform(0, 6.28)
            for k in range(3):
                q = rnd.uniform(0.8, 1.3) * S
                px, py = x + math.cos(a0 + k * 2.1) * 3.6 * S, y + math.sin(a0 + k * 2.1) * 3.6 * S
                d.ellipse([px - q, py - q, px + q, py + q], fill=col)
        elif kind == "spiral":
            a0, turns, rmax = rnd.uniform(0, 6.28), 2.3, rnd.uniform(5.5, 7.5) * S
            d.line([(x + math.cos(a0 + t / 40.0 * turns * 6.283) * rmax * t / 40.0, y + math.sin(a0 + t / 40.0 * turns * 6.283) * rmax * t / 40.0)
                    for t in range(3, 41)], fill=col, width=lw, joint="curve")
        else:
            q = rnd.uniform(3.5, 5.0) * S
            d.line([(x - q, y + q * 0.5), (x + q, y + q * 0.5)], fill=col, width=lw)
            d.line([(x, y + q * 0.5), (x, y - q)], fill=col, width=lw)

    strokes = downsample(lay, AW, HT)
    # --- the black of the print: wherever the dense strokes are, and the whole inside of the mass ---
    c1 = gblur(np.asarray(downsample(cov, AW, HT), np.float32) / 255.0, 2.4) * 2.6
    inner = np.asarray(Image.fromarray((mass * 255).astype(np.uint8)).filter(ImageFilter.MinFilter(9)).filter(ImageFilter.GaussianBlur(1.5)),
                       np.float32) / 255.0
    under = np.clip(np.maximum(sstep(c1), inner), 0, 1)
    out = to_img(np.broadcast_to(np.asarray(INK, np.float32), (HT, AW, 3)), under * 0.97)
    # --- the wedge of light ---
    S2 = 3
    bl = Image.new("L", (AW * S2, HT * S2), 0)
    ImageDraw.Draw(bl).polygon([(x * S2, y * S2) for x, y in beam_poly(0.0)], fill=255)
    ba = np.asarray(downsample(bl, AW, HT), np.float32) / 255.0
    t = np.clip((xx - STAR[0] - STAR_R) / (FACE_X + FACE_W - STAR[0] - STAR_R), 0, 1)[..., None]
    bc = np.asarray((150, 232, 250), np.float32) * (1 - t) ** 2.2 + np.asarray(BEAM, np.float32) * (1 - (1 - t) ** 2.2)
    bc = bc + (rs.rand(HT, AW, 1).astype(np.float32) - 0.5) * 7.0
    out.alpha_composite(to_img(bc, ba))
    out.alpha_composite(strokes)
    out.alpha_composite(record_star(), (STAR[0] - REC_HALF, STAR[1] - REC_HALF))
    print("make_skin: artwork: %d streamlines, %d strokes, %d stars" % (len(lines), n_strokes, len(glyphs)))
    return out


REC_HALF = STAR_R + 26


def record_star():
    """The dead star: a black disc with a bright ring round it. Look closer and it is a record: fine grooves with the two
    sheen wedges of pressed vinyl, three track gaps, and a pale centre label with our crate."""
    Sx = 4
    size = REC_HALF * 2
    n = size * Sx
    xx, yy, dx, dy, r, th = grid(n, n / 2, n / 2)
    r = r / Sx
    R, Rl = float(STAR_R), 20.0
    groove = (0.5 + 0.5 * np.cos(2 * math.pi * r / 2.05)) ** 2.2
    for f in (0.50, 0.68, 0.84):
        groove *= 1.0 - np.exp(-((r - R * f) / 1.3) ** 2)
    sheen = 0.14 + 0.86 * np.abs(np.cos(th - math.radians(-38))) ** 9
    sheen2 = 0.5 * np.abs(np.cos(th - math.radians(-38))) ** 60
    g = groove * sheen * ((r > Rl + 3.5) & (r < R - 2.5))
    rgb = (np.asarray(INK, np.float32)[None, None, :] * 0.6
           + g[..., None] * np.asarray((70, 190, 232), np.float32) + (g * sheen2)[..., None] * np.asarray((170, 60, 20), np.float32))
    # the centre label
    lab = np.clip(Rl - r + 0.5, 0, 1)[..., None]
    lcol = np.asarray(C_PALE, np.float32) * (0.92 + 0.08 * np.cos(th - 2.2))[..., None]
    lcol = np.where((np.abs(r - Rl * 0.86) < 0.45)[..., None], np.asarray(NAVY, np.float32), lcol)
    rgb = rgb * (1 - lab) + lcol * lab
    # the bright ring and its glow
    ring = np.exp(-((r - R - 0.6) / 1.45) ** 2)[..., None]
    rgb = rgb * (1 - ring) + np.asarray((255, 255, 255), np.float32) * ring
    disc = np.clip((R + 1.0 - r) * Sx + 0.5, 0, 1)
    glow = 0.78 * np.exp(-np.clip(r - R, 0, None) / 5.5) + 0.20 * np.exp(-np.clip(r - R, 0, None) / 15.0)
    orbit = 0.75 * np.exp(-((r - R - 8.5) / 0.75) ** 2) * (np.cos(11 * th + 0.6) > -0.25)
    orbit2 = 0.5 * np.exp(-((r - R - 13.5) / 0.6) ** 2) * (np.cos(5 * th + 2.0) > 0.2)
    a = np.clip(np.maximum(disc, np.maximum(glow * (r > R), np.maximum(orbit, orbit2))), 0, 1)
    halo_col = np.asarray((176, 236, 255), np.float32)
    rgb = np.where((r > R + 1.0)[..., None], halo_col, rgb)
    im = to_img(rgb, a)
    d = ImageDraw.Draw(im)
    c = n / 2
    draw_crate(d, c / Sx, c / Sx + 6.5, 17.0, rgba(NAVY_LO), k=Sx)
    draw_crate(d, c / Sx, c / Sx - 9.5, 0, rgba(NAVY_LO), k=Sx, records=False) if False else None
    q = 2.3 * Sx
    d.ellipse([c - q, c - q - 6.0 * Sx, c + q, c + q - 6.0 * Sx], fill=rgba(INK))
    return downsample(im, size, size)


# ------------------------------------------------------------------------------------------------------------------
# Layout table: every live control, shared by TUI.json and the previews
# ------------------------------------------------------------------------------------------------------------------
LABEL = {"Filter": "FILTER", "Pitch 1": "PITCH 1", "Pitch 2": "PITCH 2", "Crush": "CRUSH", "Lag": "LAG", "Multiply": "MULTIPLY",
         "Decay": "DECAY", "Volume": "VOLUME", "Mix": "MIX", "Spread": "SPREAD", "Expression": "EXPRESSION", "Exp Toe": "EXP TOE",
         "MIDI Ch": "MIDI CH"}
LAB_DY = 12                   # label centre below the knob cell


def kn(param, col, cx, cy, size, strip, pill, pw):
    return dict(kind="knob", param=param, col=col, cx=cx, cy=cy, size=size, strip=strip, pill=pill, pw=pw)


def btn(param, col, idx, n, x, y, w, h, img, style, text="", mom=False, noq=False):
    return dict(kind="btn", param=param, col=col, idx=idx, n=n, x=x, y=y, w=w, h=h, img=img, style=style, text=text, mom=mom, noq=noq)


def widgets_all():
    wg = []
    big, small = "knob_big.png", "knob_small.png"
    wg += [kn("Filter", "A", CX[0], ROW1, KB, big, 22, PW_B)]
    wg += [kn(p, "A", CX[0], y, KS, small, 20, PW_S) for p, y in zip(("Volume", "Mix", "Spread"), SMALL_Y)]
    wg += [kn("Pitch 1", "B", CX[1], ROW1, KB, big, 22, PW_B), kn("Lag", "B", CX2[0], ROW2, KB, big, 22, PW_B)]
    wg += [kn("Pitch 2", "C", CX[2], ROW1, KB, big, 22, PW_B), kn("Multiply", "C", CX2[1], ROW2, KB, big, 22, 90)]
    wg += [kn("Crush", "D", CX[3], ROW1, KB, big, 22, PW_B), kn("Decay", "D", CX2[2], ROW2, KB, big, 22, PW_B)]
    px, py = PRE_BTN
    wg.append(btn("Preset", "D", 0, 4, px - 22, py - 22, 44, 44, "pre_live", "press"))
    for k, (lx, ly) in enumerate(PRE_LED):
        wg.append(btn("Preset", "D", k + 1, 4, lx - 14, ly - 14, 28, 28, "pre_%d" % (k + 1), "lamp"))
    wg.append(dict(kind="led", param="On", col="D", cx=CX[3], cy=LED_Y, size=LED_S, strip="led_pale.png", frames=2))
    wg.append(dict(kind="stomp", param="On", col="D", cx=CX[3], cy=STOMP_Y, size=STOMP))
    wg.append(dict(kind="led", param="Aux", col="A", cx=CX[0], cy=LED_Y, size=LED_S, strip="led_pale.png", frames=2, noq=True))
    wg.append(dict(kind="stomp", param="Aux", col="A", cx=CX[0], cy=STOMP_Y, size=STOMP, noq=True))
    # the OURS box: column E and column F
    ex, fx = OB_CX
    wg += [kn("Expression", "E", ex, 104, OBK, "knob_ob.png", 22, PW_B), kn("Exp Toe", "E", ex, 240, OBK, "knob_ob.png", 22, PW_B)]
    for k, t in enumerate(("FILTER", "HOLD", "PITCH")):
        wg.append(btn("Aux Function", "E", k, 3, ex - 137 + k * 93, 362, 88, 38, "auxf_%d" % k, "key", t))
    for k, t in enumerate(("MONO", "M>ST", "STEREO")):
        wg.append(btn("Routing", "E", k, 3, ex - 137 + k * 93, 446, 88, 38, "rout_%d" % k, "key", t))
    wg.append(kn("MIDI Ch", "F", fx, 104, OBK, "knob_ob.png", 22, PW_B))
    for k, t in enumerate(("OFF", "FILTER", "DECAY", "MIX", "LAG", "CRUSH", "MULT", "PITCH")):
        wg.append(btn("Exp Target", "F", k, 8, fx - 142 + (k % 4) * 72, 226 + (k // 4) * 42, 68, 36, "expt_%d" % k, "key", t))
    wg.append(btn("Trails", "F", 1, 1, fx - 142, 330, 138, 42, "key_trails", "key", "TRAILS"))
    wg.append(btn("Save", "F", 1, 1, fx + 4, 330, 138, 42, "key_save", "push", "SAVE", mom=True))
    return wg


def cell_w(wd):
    return max(wd["size"], wd["pw"])


def widget_box(wd, legend=False):
    k = wd["kind"]
    if k == "knob":
        cw = cell_w(wd)
        return wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, wd["size"] + wd["pill"] + VAL_H
    if k in ("stomp", "led"):
        s = wd["size"]
        return wd["cx"] - s // 2, wd["cy"] - s // 2, s, s + (STOMP_PAD if k == "stomp" else 0)
    return wd["x"], wd["y"], wd["w"], wd["h"]


def column_qrect(cols):
    boxes = [widget_box(wd, legend=True) for wd in widgets_all() if wd["col"] in cols and not wd.get("noq")]
    m = 8
    l = min(b[0] for b in boxes) - m
    t = min(b[1] for b in boxes) - m
    r = max(b[0] + b[2] for b in boxes) + m
    btm = max(b[1] + b[3] for b in boxes) + m
    return "%d %d %d %d" % (l, t, r - l, btm - t)


def slot_rect(wd):
    return wd["cx"] - wd["pw"] // 2, wd["cy"] + wd["size"] // 2 + wd["pill"], wd["pw"], VAL_H


# ------------------------------------------------------------------------------------------------------------------
# Backgrounds
# ------------------------------------------------------------------------------------------------------------------
def rr_sdf(w, h, rad):
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    qx, qy = np.abs(xx + 0.5 - w / 2) - (w / 2 - rad), np.abs(yy + 0.5 - h / 2) - (h / 2 - rad)
    return np.hypot(np.maximum(qx, 0), np.maximum(qy, 0)) + np.minimum(np.maximum(qx, qy), 0) - rad


def paint(w, h, hi, mid, lo, rs):
    """Satin powder-coat: a soft diagonal fall of light and a fine grain."""
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    t = np.clip(0.30 * xx / w + 0.70 * yy / h, 0, 1)[..., None]
    a = np.where(t < 0.5, np.asarray(hi, np.float32) * (1 - 2 * t) + np.asarray(mid, np.float32) * 2 * t,
                 np.asarray(mid, np.float32) * (2 - 2 * t) + np.asarray(lo, np.float32) * (2 * t - 1))
    grain = (rs.rand(h, w, 1).astype(np.float32) - 0.5) * 6.5 + (gblur(rs.rand(h, w).astype(np.float32), 1.2)[..., None] - 0.5) * 16.0
    return a + grain


def box(im, x0, y0, w, h, albedo, radius=13, bevel=5.0, height=4.0):
    """Put a painted steel box on the page: drop shadow, rounded corners, a lit edge all round."""
    sd = rr_sdf(w, h, radius)
    sh = Image.new("RGBA", im.size, (0, 0, 0, 0))
    ImageDraw.Draw(sh).rounded_rectangle([x0 + 4, y0 + 7, x0 + w + 5, y0 + h + 8], radius=radius + 2, fill=(0, 0, 0, 170))
    im.alpha_composite(sh.filter(ImageFilter.GaussianBlur(7)))
    Hm = (height * rb(-sd / bevel)).astype(np.float32)
    s_, sp = shade(Hm, amb=0.50, gloss=0.5, shin=10)
    rgb = np.clip(albedo * s_[..., None] + sp[..., None], 0, 255)
    im.alpha_composite(to_img(rgb, np.clip(0.5 - sd, 0, 1)), (x0, y0))


def draw_jack(d, cx, y0, k):
    """A 1/4 inch jack on the top panel, seen from the front and a little from above: black washer, nickel hex nut, the hole."""
    def e(x, y, rx, ry, **kw):
        d.ellipse([(cx + x - rx) * k, (y0 + y - ry) * k, (cx + x + rx) * k, (y0 + y + ry) * k], **kw)
    e(0, 22, 29, 8.5, fill=(10, 14, 20, 255))
    e(0, 20.5, 28, 8, fill=(34, 40, 48, 255))
    e(0, 20, 24, 6.4, fill=(16, 20, 26, 255))
    top = [(cx + 20 * math.cos(math.radians(a)), y0 + 8.5 + 6.6 * math.sin(math.radians(a))) for a in range(0, 360, 60)]
    drop = 8.5
    faces = [((178, 172, 158), 2, 3), ((236, 234, 226), 1, 2), ((128, 122, 110), 0, 1)]
    for col, i, j in faces:
        pa, pb = top[i], top[j]
        d.polygon([(pa[0] * k, pa[1] * k), (pb[0] * k, pb[1] * k), (pb[0] * k, (pb[1] + drop) * k), (pa[0] * k, (pa[1] + drop) * k)], fill=rgba(col))
        d.line([(pa[0] * k, (pa[1] + drop) * k), (pb[0] * k, (pb[1] + drop) * k)], fill=(40, 38, 36, 255), width=max(1, k // 3))
    d.polygon([(x * k, y * k) for x, y in top], fill=(206, 202, 190, 255))
    d.line([(x * k, y * k) for x, y in top + [top[0]]], fill=(250, 250, 246, 255), width=max(1, k // 3))
    e(0, 8.5, 11, 3.7, fill=(120, 116, 106, 255))
    e(0, 8.9, 8.6, 2.8, fill=(12, 12, 14, 255))


def top_panel(alb, rs):
    """The box's top panel, foreshortened: lighter (it faces the light), with the bright fold where it meets the face."""
    w = alb.shape[1]
    t = np.linspace(0, 1, TOP_H, dtype=np.float32)[:, None, None]
    strip = np.asarray((18, 58, 88), np.float32) * (1 - t) + np.asarray((52, 104, 134), np.float32) * t
    strip = np.broadcast_to(strip, (TOP_H, w, 3)) + (rs.rand(TOP_H, w, 1).astype(np.float32) - 0.5) * 6.0
    alb[:TOP_H] = strip
    alb[TOP_H - 2:TOP_H] = np.asarray((176, 206, 220), np.float32)
    alb[TOP_H:TOP_H + 1] = alb[TOP_H:TOP_H + 1] * 0.55
    alb[TOP_H + 1:TOP_H + 3] = alb[TOP_H + 1:TOP_H + 3] * 0.85


def face_obstacles(widgets):
    obs = []
    for wd in widgets:
        if wd["col"] not in "ABCD":
            continue
        if wd["kind"] == "knob":
            obs.append((wd["cx"], wd["cy"] - wd["size"] * 0.025, wd["size"] * (0.452 if wd["size"] == KB else 0.44) + 2.0))
        elif wd["kind"] == "stomp":
            obs.append((wd["cx"], wd["cy"] - wd["size"] * 0.03, wd["size"] * 0.445 + 2.0))
    return obs


def face_legends(widgets):
    """(xy, text, font size, kind) of every legend printed on the face."""
    out = []
    for wd in widgets:
        if wd["kind"] == "knob" and wd["col"] in "ABCD":
            big = wd["size"] == KB
            out.append(((wd["cx"], wd["cy"] + wd["size"] // 2 + (11 if big else 10)), LABEL[wd["param"]], (16 if wd["param"] == "Multiply" else 18) if big else 16,
                        "big" if big else "small"))
    out.append(((PRE_BTN[0] + 6, PRE_BTN[1] - 36), "PRESETS", 16, "beam"))
    out.append(((PRE_BTN[0], PRE_BTN[1] + 30), "LIVE", 15, "beam"))
    for k, (lx, ly) in enumerate(PRE_LED):
        out.append(((lx - 21, ly), str(k + 1), 15, "beam"))
    out.append(((CX[0], STOMP_Y + STOMP // 2 + 11), "AUX", 16, "small"))
    out.append(((CX[3], STOMP_Y + STOMP // 2 + 11), "ON / OFF", 16, "big"))
    return out


WORDMARK = (428, 556)


def draw_face(im, widgets, art):
    x0, y0, w, h = FACE_X, FACE_Y, FACE_W, FACE_H
    rs = np.random.RandomState(31)
    alb = paint(w, h, NAVY_HI, NAVY, NAVY_LO, rs)
    base = alb.copy()
    a = np.asarray(art, np.float32)[y0:y0 + h, x0:x0 + w]
    al = a[..., 3:4] / 255.0
    alb = alb * (1 - al) + a[..., :3] * al
    # knock-out: a soft-edged patch of the bare navy ground under every legend that sits on the art
    ko = Image.new("L", (w, h), 0)
    kd = ImageDraw.Draw(ko)
    for (xy, text, size, kind) in face_legends(widgets):
        if kind in ("big", "small"):
            tracked(kd, (xy[0] - x0, xy[1] - y0), text, font(FONT_RYE, size), 255, 0.4 if len(text) > 7 else 1.0)
    ko = ko.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(4.5))
    km = np.clip(np.asarray(ko, np.float32) / 255.0 * 1.8, 0, 1)[..., None] * 0.93
    alb = alb * (1 - km) + base * km
    top_panel(alb, rs)
    box(im, x0, y0, w, h, alb)
    # jacks, power socket and the two small sockets on the top panel
    k = 4
    lay = Image.new("RGBA", (AW * k, 48 * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    for jx in (x0 + 146, x0 + 426, x0 + 562):
        draw_jack(d, jx, 0, k)
    d.rounded_rectangle([(x0 + 22) * k, 16 * k, (x0 + 58) * k, 30 * k], radius=2 * k, fill=(8, 10, 14, 255), outline=(60, 70, 80, 255), width=k // 2)
    d.rounded_rectangle([(x0 + 30) * k, 20 * k, (x0 + 50) * k, 28 * k], radius=2 * k, fill=(0, 0, 0, 255))
    for hx in (x0 + 244, x0 + 320):
        d.ellipse([(hx - 9) * k, 19 * k, (hx + 9) * k, 27 * k], fill=(120, 132, 140, 255))
        d.ellipse([(hx - 7) * k, 20.4 * k, (hx + 7) * k, 26.6 * k], fill=(6, 8, 12, 255))
    im.alpha_composite(downsample(lay, AW, 48), (0, 0))
    # value slots, then the print
    for wd in widgets:
        if wd["kind"] == "knob" and wd["col"] in "ABCD":
            sx, sy, sw, sh_ = slot_rect(wd)
            im.alpha_composite(value_slot(sw), (sx, sy))
    for (xy, text, size, kind) in face_legends(widgets):
        fnt = font(FONT_RYE, size)
        if kind == "big":
            print_text(im, xy, text, fnt, PRINT, track=0.4 if len(text) > 7 else 1.0, halo=INK, halo_r=2.5, halo_a=150)
        elif kind == "small":
            print_text(im, xy, text, fnt, C_WHITE, track=1.2, outline=INK, ow=2, halo=INK, halo_r=3, halo_a=150)
        else:
            print_text(im, xy, text, fnt, BEAM_INK, track=1.2 if len(text) > 1 else 0)
    wx, wy = WORDMARK
    print_text(im, (wx, wy), "DEAD STARZ", font(FONT_RYE, 25), C_PALE, track=2.5, outline=INK, ow=2, shadow=(INK, (2, 3)))
    greasy_mark(im, wx, wy + 32, 30, PRINT, anchor="mm")    # our Greasy.wtf logo under the name


def draw_outboard(im, active, widgets):
    """The OURS box: a second, plainer navy box bolted on beside the pedal. Same paint, same lettering, same knobs and lamps;
    the star's far orbits cross it faintly."""
    x0, y0, w, h = OB_X, FACE_Y, OB_W, FACE_H
    rs = np.random.RandomState(77)
    rnd = random.Random(77)
    alb = paint(w, h, OB_HI, mix(OB_HI, OB_LO, 0.5), OB_LO, rs)
    k = 3
    lay = Image.new("RGBA", (w * k, h * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(lay)
    sx, sy = (STAR[0] - x0) * k, (STAR[1] - y0) * k
    rad = 392.0
    while rad < 1020:                                          # far orbits of the star, very quiet
        r_ = rad * k
        a0 = rnd.uniform(-40, 10)
        if rnd.random() < 0.45:
            for a in np.arange(-50, 40, 1.6):
                d.arc([sx - r_, sy - r_, sx + r_, sy + r_], a, a + 0.9, fill=rgba(PRINT, 40), width=k)
        else:
            d.arc([sx - r_, sy - r_, sx + r_, sy + r_], a0 - 12, a0 + rnd.uniform(40, 62), fill=rgba(PRINT, 34), width=k)
        rad += rnd.uniform(17, 44)
    d.rounded_rectangle([9 * k, 9 * k, (w - 10) * k, (h - 10) * k], radius=8 * k, outline=rgba(PRINT, 80), width=k)
    al = np.asarray(downsample(lay, w, h), np.float32)
    a_ = al[..., 3:4] / 255.0
    alb = alb * (1 - a_) + al[..., :3] * a_
    box(im, x0, y0, w, h, alb)
    scr = screw(15)
    for (px, py) in ((x0 + 22, y0 + 22), (x0 + w - 22, y0 + 22), (x0 + 22, y0 + h - 22), (x0 + w - 22, y0 + h - 22)):
        im.alpha_composite(scr, (px - 7, py - 7))
    d = ImageDraw.Draw(im, "RGBA")
    ex, fx = OB_CX
    mid = x0 + w // 2
    # header
    head = C_WHITE if active else PRINT
    print_text(im, (mid, 27), "OURS", font(FONT_RYE, 24), head, track=6)
    for sgn in (-1, 1):
        cxh = mid + sgn * 74
        for k_ in range(4):
            a = k_ * math.pi / 2
            f = 9 if k_ % 2 == 0 else 6
            d.line([(cxh + math.cos(a) * 2.5, 26 + math.sin(a) * 2.5), (cxh + math.cos(a) * f, 26 + math.sin(a) * f)], fill=rgba(head, 230), width=2)
        d.line([(cxh + sgn * 18, 26), (cxh + sgn * 150, 26)], fill=rgba(head, 120), width=1)
    print_text(im, (mid, 49), "what the pedal does with gestures, as controls", font(FONT_MED, 15), PRINT, track=0.8, alpha=200)
    for yy in range(78, 496, 12):                             # the seam between the two columns: a row of tiny diamonds
        d.polygon([(mid, yy - 2.2), (mid + 2.2, yy), (mid, yy + 2.2), (mid - 2.2, yy)], fill=rgba(PRINT, 90))
    for wd in widgets:
        if wd["kind"] == "knob" and wd["col"] in "EF":
            sx_, sy_, sw, _ = slot_rect(wd)
            im.alpha_composite(value_slot(sw), (sx_, sy_))
            print_text(im, (wd["cx"], wd["cy"] + wd["size"] // 2 + 11), LABEL[wd["param"]], font(FONT_RYE, 18), PRINT, track=1.4)
    cap = font(FONT_RYE, 16)
    print_text(im, (ex, 346), "AUX FUNCTION", cap, PRINT, track=1.6)
    print_text(im, (ex, 430), "ROUTING", cap, PRINT, track=1.6)
    print_text(im, (fx, 210), "EXPRESSION TARGET", cap, PRINT, track=1.6)
    # the crate constellation (ours): seven stars joined into a record crate, our Greasy.wtf logo and the tag line
    ccx, ccy = fx, 424
    pts = [(-46, -6), (38, -16), (50, 22), (-34, 32), (-46, -6), (-30, -30), (52, -40), (38, -16)]
    pts = [(ccx + px_, ccy + py_) for px_, py_ in pts]
    d.line(pts, fill=rgba(PRINT, 120), width=1)
    d.line([pts[6], (ccx + 64, ccy - 2), pts[2]], fill=rgba(PRINT, 120), width=1)
    for i, (px_, py_) in enumerate(pts[:7] + [(ccx + 64, ccy - 2)]):
        q = 3.4 if i in (0, 2, 6) else 2.4
        d.polygon([(px_, py_ - q * 1.7), (px_ + q * 0.45, py_ - q * 0.45), (px_ + q * 1.7, py_), (px_ + q * 0.45, py_ + q * 0.45),
                   (px_, py_ + q * 1.7), (px_ - q * 0.45, py_ + q * 0.45), (px_ - q * 1.7, py_), (px_ - q * 0.45, py_ - q * 0.45)],
                  fill=rgba(C_WHITE, 240))
    greasy_mark(im, ccx, ccy + 60, 32, C_PALE, anchor="mm")
    d = ImageDraw.Draw(im, "RGBA")
    print_text(im, (ccx, ccy + 86), "CRATE-DUG FILTH  •  MADE FOR MPC", font(FONT_SEMI, 15), PRINT, track=1.6, alpha=215)
    note = font(FONT_MED, 16)
    for i, t in enumerate(("On the pedal AUX is a gesture: tap it for the chosen job,", "hold PRESETS for 5 s to save. Here they are controls.",
                           "Expression sweeps its target from the knob to EXP TOE.")):
        print_text(im, (mid, 544 + 22 * i), t, note, PRINT, track=0.5, alpha=205)


def draw_tab(active_more, widgets, art):
    im = Image.new("RGBA", (W, HT), BG_BOT + (255,))
    im.alpha_composite(linear(W, HT, BG_TOP, BG_BOT).convert("RGBA"))
    draw_face(im, widgets, art)
    draw_outboard(im, active_more, widgets)
    return im


# ------------------------------------------------------------------------------------------------------------------
# TUI
# ------------------------------------------------------------------------------------------------------------------
FONT_NAME = "Titillium Web"
cell_defs_size = {}


def label(kind, colour, height, just="horizontallyCentred verticallyCentred", style="SemiBold", text=None, handle="Data"):
    pairs = [("version", 1),
             ("textStyle", obj(("version", 1),
                               ("font", obj(("version", 1), ("name", FONT_NAME), ("style", style), ("height", float(height)))),
                               ("colour", colour), ("justification", just), ("case", "Original"))),
             ("type", kind), ("handleName", handle)]
    if text is not None:
        pairs.append(("text", text))
    return Obj(pairs)


def focus_child(w, h, accent=(255, 255, 255)):
    return entry("focus", "Focus", obj(("version", 1), ("backgroundColour", "18ffffff"), ("outlineColour", argb(accent)),
                                       ("backgroundInset", 2.0), ("outlineThickness", 1.0)),
                 "0 0 %d %d" % (w, h), "No", "Show", "WhenFocussed")


def acts(overlay, qlink=True, double_click=True):
    a = []
    if qlink:
        a.append(action("Mouse Down", "Q-Link", "Data", ""))
    if double_click:
        a.append(action("Double Click", "Show Overlay", "Data", overlay))
    a.append(action("Enter Pressed", "Show Overlay", "Data", overlay))
    return a


def knob_cell_def(strip, size, pill_dy, pw):
    w = max(size, pw)
    h = size + pill_dy + VAL_H
    kx = (w - size) // 2
    children = [focus_child(w, h),
                entry("knob", "Knob", knob_filmstrip_data(strip, 127), "%d 0 %d %d" % (kx, size, size), "No", "Show", "Always"),
                entry("value", "Label", label("Value", argb(VALTXT), 20.0), "%d %d %d %d" % ((w - pw) // 2, size + pill_dy - 1, pw, VAL_H),
                      "No", "Show", "Always")]
    return component_definition(acts("knob overlay"), children, "00000000"), w, h


def cell_name(wd):
    return "knob_%s_%d_%d_%d" % (wd["strip"].split(".")[0], wd["size"], wd["pill"], wd["pw"])


def build_tui(widgets, cell_defs, rects):
    defs = list(cell_defs.items())
    bgc = "ff0a1222"
    defs.append(("knob overlay", overlay_component("KnobOverlay", knob_overlay_data(False), bgc)))
    ch = []
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        remap = [("Data", H(p))]
        if k == "knob":
            name = cell_name(wd)
            cw, chh = cell_defs_size[name]
            ch.append(entry(p, name, obj(("version", 1), ("handleName", "Data")),
                            "%d %d %d %d" % (wd["cx"] - cw // 2, wd["cy"] - wd["size"] // 2, cw, chh), "Yes", "Hide", "Always", remap=remap))
        elif k == "btn":
            bid, n = (wd["idx"], wd["n"]) if wd["n"] > 1 else (1, 1)
            ch.append(entry("%s %d" % (p, wd["idx"]), "Button", button_data(wd["img"] + "_on.png", wd["img"] + "_off.png", bid, n),
                            "%d %d %d %d" % (wd["x"], wd["y"], wd["w"], wd["h"]), "No", "Hide", "Always", remap=remap))
        elif k == "stomp":
            s = wd["size"]
            ch.append(entry(p + " stomp", "Button", button_data("stomp_on.png", "stomp_off.png", 1, 1),
                            "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s + STOMP_PAD), "No", "Hide", "Always", remap=remap))
        elif k == "led":
            s = wd["size"]
            strip = obj(("version", 2), ("imageType", "FilmStrip"), ("colour", "0"), ("image", wd["strip"]),
                        ("numFrames", wd["frames"]), ("handleName", "Data"))
            ch.append(entry(p + " led", "Image", strip, "%d %d %d %d" % (wd["cx"] - s // 2, wd["cy"] - s // 2, s, s), "No", "Hide", "Always",
                            remap=remap))
    tabs = []
    for name, fk, bg, rs in (("PEDAL", 0, "bg_pedal.png", rects[0]), ("MORE", 1, "bg_more.png", rects[1])):
        tabs.append(obj(("version", 1), ("tabName", name), ("fnKeyIndex", fk), ("fnKeySubIndex", 0),
                        ("componentDefinition", component_definition([], ch, bgc, bg_image=bg)), ("qlinkBoundsData", rs)))
    bdefs, bchildren, brects = bent_board.tui_page(bent_spec.SPEC, H)
    defs.extend(bdefs.items())
    tabs.append(obj(("version", 1), ("tabName", "BENT"), ("fnKeyIndex", 2), ("fnKeySubIndex", 0),
                    ("componentDefinition", component_definition([], bchildren, bgc, bg_image="bg_bent.png")), ("qlinkBoundsData", brects)))
    replacements = [obj(("key", H(n)), ("value", list(c))) for n, c in CHOICES.items()]
    replacements += [obj(("key", H(n)), ("value", ["Off", "On"])) for n in BOOLS]
    page = obj(("version", 1),
               ("componentDefinitions", obj(("version", 2), ("importFiles", []),
                                            ("localComponentDefinitions", [obj(("key", k), ("value", v)) for k, v in defs]))),
               ("replacementStrings", replacements),
               ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("tabs", tabs))
    return obj(("pageData", page))


def build_qlinks():
    def qmap(groups):
        m = {}
        for c, params in enumerate(groups):
            for r, p in enumerate(params):
                m[13 + c - 4 * r] = P[p]
        return Obj(("Q-Link %d" % q, m.get(q, -1)) for q in range(1, 17))

    pedal = [["Filter", "Volume", "Mix", "Spread"], ["Pitch 1", "Lag"], ["Pitch 2", "Multiply"], ["Crush", "Decay", "Preset", "On"]]
    more = [["Expression", "Exp Toe", "Aux Function", "Routing"], ["MIDI Ch", "Exp Target", "Trails", "Save"]]
    entries = [obj(("Tab", 1), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(pedal))),
               obj(("Tab", 2), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(more))),
               obj(("Tab", 3), ("SubTab", 1), ("Bank Direction", "Column"), ("Q-Links", qmap(bent_spec.qlink_columns(bent_spec.SPEC))))]
    prog = qmap([["Decay", "Mix", "Filter", "Volume"], ["Pitch 1", "Pitch 2", "Crush", "Lag"],
                 ["Multiply", "Spread", "Expression", "Exp Toe"], ["Aux Function", "Routing", "Preset", "Trails"]])
    return obj(("version", 4), ("info", obj(("version", 1), ("type", "CompleteDescription"))),
               ("Screen Mode Q-Links", obj(("version", 4), ("map", entries))), ("Program Mode Q-Links", prog))


# ------------------------------------------------------------------------------------------------------------------
# Previews
# ------------------------------------------------------------------------------------------------------------------
DEMO = {"Volume": 64, "Filter": 64, "Pitch 1": 101, "Pitch 2": 6, "Crush": 64, "Lag": 20, "Multiply": 30, "Decay": 80, "Mix": 50,
        "Spread": 127, "On": 1, "Aux": 0, "Preset": 2, "Aux Function": 1, "Routing": 2, "Trails": 1, "Expression": 0, "Exp Target": 1,
        "Exp Toe": 127, "MIDI Ch": 1, "Save": 0}
KNOB_RANGE = {"MIDI Ch": (1, 16)}
DEMO_TEXT = {"Volume": "0.0 dB", "Filter": "Flat", "Pitch 1": "+7 st", "Pitch 2": "-12 st", "Crush": "Off", "Lag": "31 ms",
             "Multiply": "24 %", "Decay": "7.0 s", "Mix": "39 %", "Spread": "Wide", "Expression": "0", "Exp Toe": "127", "MIDI Ch": "1"}


def norm_of(p):
    v = DEMO.get(p, 0)
    if p in CHOICES:
        return v / max(1, len(CHOICES[p]) - 1)
    if p in BOOLS:
        return float(v)
    lo, hi = KNOB_RANGE.get(p, (0, 127))
    return (v - lo) / (hi - lo)


def render_preview(bg, widgets, assets, qrects=()):
    im = bg.copy()
    d = ImageDraw.Draw(im, "RGBA")
    vf = font(FONT_SEMI, 17)
    for wd in widgets:
        p, k = wd["param"], wd["kind"]
        if k == "knob":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(round(norm_of(p) * 126)), 127), (wd["cx"] - s // 2, wd["cy"] - s // 2))
            tracked(d, (wd["cx"], wd["cy"] + s // 2 + wd["pill"] + VAL_H / 2 - 1), DEMO_TEXT.get(p, str(DEMO.get(p, ""))), vf, rgba(VALTXT), track=0.5)
        elif k == "btn":
            on = (int(round(norm_of(p) * (wd["n"] - 1))) == wd["idx"]) if wd["n"] > 1 else norm_of(p) >= 0.5
            im.alpha_composite(assets[wd["img"] + ("_on.png" if on else "_off.png")], (wd["x"], wd["y"]))
        elif k == "stomp":
            s = wd["size"]
            im.alpha_composite(assets["stomp_on.png" if norm_of(p) >= 0.5 else "stomp_off.png"], (wd["cx"] - s // 2, wd["cy"] - s // 2))
        elif k == "led":
            s = wd["size"]
            im.alpha_composite(frame(assets[wd["strip"]], int(DEMO.get(p, 0)), wd["frames"]), (wd["cx"] - s // 2, wd["cy"] - s // 2))
    for q in qrects:
        x, y, w_, h_ = map(int, q.split())
        d.rounded_rectangle([x, y, x + w_, y + h_], radius=10, outline=(255, 162, 26, 255), width=3)
    return im


# ------------------------------------------------------------------------------------------------------------------
def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("params")
    ap.add_argument("out")
    ap.add_argument("--preview")
    ap.add_argument("--marker-font", default="sedgwick", help="sedgwick (ships) or a path to a font for mock-ups only")
    a = ap.parse_args()
    if a.marker_font != "sedgwick":
        bent_board.set_marker_font("slopdogz", a.marker_font)
    check_params(a.params)
    if os.path.isdir(a.out):
        shutil.rmtree(a.out)
    os.makedirs(a.out)
    assets = {}

    def save(name, im):
        assets[name] = im
        im.save(os.path.join(a.out, name), optimize=True)

    widgets = widgets_all()
    save("knob_big.png", knob_strip(KB))
    save("knob_small.png", knob_strip(KS, style="grey"))
    save("knob_ob.png", knob_strip(OBK))
    save("stomp_off.png", stomp(STOMP))
    save("stomp_on.png", stomp(STOMP, pressed=True))
    save("led_pale.png", led_strip(LED_S))
    for wd in widgets:
        if wd["kind"] != "btn":
            continue
        for on in (0, 1):
            nm = wd["img"] + ("_on.png" if on else "_off.png")
            if wd["style"] == "press":
                save(nm, press_button(wd["w"], bool(on)))
            elif wd["style"] == "lamp":
                save(nm, lamp(wd["w"], bool(on)))
            elif wd["style"] == "push":
                save(nm, push_key(wd["text"], wd["w"], wd["h"], bool(on)))
            else:
                save(nm, lamp_key(wd["text"], bool(on), wd["w"], wd["h"], 17 if wd["w"] > 100 else (16 if wd["w"] > 80 else 15)))

    face_w = [wd for wd in widgets if wd["col"] in "ABCD"]
    keep = [slot_rect(wd) for wd in face_w if wd["kind"] == "knob"]
    clear = []
    for (xy, text, size, kind) in face_legends(widgets):
        tw = text_width(text, font(FONT_RYE, size), 1.4)
        clear.append((xy[0] - tw / 2, xy[1] - size * 0.55, tw, size * 1.1))
    clear.append((WORDMARK[0] - 108, WORDMARK[1] - 18, 216, 62))
    art = star_art(face_obstacles(widgets), keep, clear)
    bg_pedal, bg_more = draw_tab(False, widgets, art), draw_tab(True, widgets, art)
    bg_pedal.convert("RGB").save(os.path.join(a.out, "bg_pedal.png"), optimize=True)
    bg_more.convert("RGB").save(os.path.join(a.out, "bg_more.png"), optimize=True)
    bg_bent = bent_board.render_page(bent_spec.SPEC)
    bg_bent.save(os.path.join(a.out, "bg_bent.png"), optimize=True)
    for n, im in bent_board.make_assets(bent_spec.SPEC).items():
        save(n, im)

    cell_defs = {}
    for wd in widgets:
        if wd["kind"] == "knob":
            name = cell_name(wd)
            if name not in cell_defs:
                cd, cw, chh = knob_cell_def(wd["strip"], wd["size"], wd["pill"], wd["pw"])
                cell_defs[name] = cd
                cell_defs_size[name] = (cw, chh)
    rects_pedal = [column_qrect(c) for c in "ABCD"]
    rects_more = [column_qrect(c) for c in "EF"]
    tui = build_tui(widgets, cell_defs, (rects_pedal, rects_more))
    with open(os.path.join(a.out, "TUI.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(tui) + "\n")
    with open(os.path.join(a.out, "Q-Links.json"), "w", encoding="utf-8", newline="\n") as f:
        f.write(dump_json(build_qlinks()) + "\n")

    if a.preview:
        os.makedirs(a.preview, exist_ok=True)
        render_preview(bg_pedal, widgets, assets, rects_pedal).convert("RGB").save(os.path.join(a.preview, "Dead Starz - PEDAL.png"))
        render_preview(bg_more, widgets, assets, rects_more).convert("RGB").save(os.path.join(a.preview, "Dead Starz - MORE.png"))
        render_preview(bg_pedal, widgets, assets, ()).convert("RGB").save(os.path.join(a.preview, "Dead Starz - PEDAL (clean).png"))
        bent_board.page_with_widgets(bg_bent, bent_spec.SPEC, assets, bent_spec.DEMO).convert("RGB").save(
            os.path.join(a.preview, "Dead Starz - BENT.png"))
    total = sum(os.path.getsize(os.path.join(a.out, n)) for n in os.listdir(a.out))
    print("make_skin: %d files, %.1f KB" % (len(os.listdir(a.out)), total / 1024))


if __name__ == "__main__":
    main()
