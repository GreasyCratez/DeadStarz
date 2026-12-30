"""The Dead Starz face print (0.2.0): the flat artwork that is laid on the 3D box by tools/render_pedal.py.

    python tools/face_paint.py            writes tools/chassis/face.png (the texture)

The art is the 0.1.x face, unchanged: the dead star that is a record, its light pulled into about 1,900 fine flowing
strokes that swirl round every knob, the pale wedge of light with PRESETS and its three lamps, the field of small stars
and the slab lettering. It is drawn by tools/legacy_skin.py (the old flat skin script, kept for exactly this) in its
own pixels and cropped to the face, so the knobs, lamps and footswitches that Blender stands on it sit where the old
live widgets were. The first run builds the stroke layer (about a minute) and keeps it in tools/chassis/art_layer.png.
Everything is ours, drawn from code with fixed seeds. MIT, (c) 2026 GreasyCratez.
"""
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import face_geom as G  # noqa: E402
import legacy_skin as L  # noqa: E402

OUT = os.path.join(HERE, "chassis")
CACHE = os.path.join(OUT, "art_layer.png")
X0, Y0 = L.FACE_X, L.FACE_Y + L.TOP_H          # the face's top left in legacy pixels
FWP, FHP = L.FACE_W, L.FACE_H - L.TOP_H        # 640 x 582


def art_layer(widgets):
    if os.path.isfile(CACHE):
        return Image.open(CACHE).convert("RGBA")
    keep = []
    clear = []
    for (xy, text, size, kind) in L.face_legends(widgets):
        tw = L.text_width(text, L.font(L.FONT_RYE, size), 1.4)
        clear.append((xy[0] - tw / 2, xy[1] - size * 0.55, tw, size * 1.1))
    clear.append((L.WORDMARK[0] - 108, L.WORDMARK[1] - 18, 216, 62))
    art = L.star_art(L.face_obstacles(widgets), keep, clear)
    os.makedirs(OUT, exist_ok=True)
    art.save(CACHE, optimize=True)
    return art


def paint():
    widgets = [w for w in L.widgets_all() if w["col"] in "ABCD"]
    art = art_layer(widgets)
    x0, y0, w, h = L.FACE_X, L.FACE_Y, L.FACE_W, L.FACE_H
    rs = np.random.RandomState(31)
    alb = L.paint(w, h, L.NAVY_HI, L.NAVY, L.NAVY_LO, rs)
    base = alb.copy()
    a = np.asarray(art, np.float32)[y0:y0 + h, x0:x0 + w]
    al = a[..., 3:4] / 255.0
    alb = alb * (1 - al) + a[..., :3] * al
    ko = Image.new("L", (w, h), 0)                      # bare navy under every legend that sits on the strokes
    kd = ImageDraw.Draw(ko)
    for (xy, text, size, kind) in L.face_legends(widgets):
        if kind in ("big", "small"):
            L.tracked(kd, (xy[0] - x0, xy[1] - y0), text, L.font(L.FONT_RYE, size), 255, 0.4 if len(text) > 7 else 1.0)
    ko = ko.filter(ImageFilter.MaxFilter(11)).filter(ImageFilter.GaussianBlur(4.5))
    km = np.clip(np.asarray(ko, np.float32) / 255.0 * 1.8, 0, 1)[..., None] * 0.93
    alb = alb * (1 - km) + base * km
    im = Image.new("RGBA", (L.W, L.HT), (0, 0, 0, 255))
    im.alpha_composite(L.to_img(alb, None).convert("RGBA"), (x0, y0))
    for (xy, text, size, kind) in L.face_legends(widgets):
        fnt = L.font(L.FONT_RYE, size)
        if kind == "big":
            L.print_text(im, xy, text, fnt, L.PRINT, track=0.4 if len(text) > 7 else 1.0, halo=L.INK, halo_r=2.5, halo_a=150)
        elif kind == "small":
            L.print_text(im, xy, text, fnt, L.C_WHITE, track=1.2, outline=L.INK, ow=2, halo=L.INK, halo_r=3, halo_a=150)
        else:
            L.print_text(im, xy, text, fnt, L.BEAM_INK, track=1.2 if len(text) > 1 else 0)
    wx, wy = L.WORDMARK[0] - 18, L.WORDMARK[1] - 6
    L.print_text(im, (wx, wy), "DEAD STARZ", L.font(L.FONT_RYE, 25), L.C_PALE, track=2.5, outline=L.INK, ow=2, shadow=(L.INK, (2, 3)))
    L.greasy_mark(im, wx, wy + 30, 30, L.PRINT, anchor="mm")
    face = im.crop((x0, Y0, x0 + FWP, Y0 + FHP)).convert("RGB")
    return face.resize((FWP * 2, FHP * 2), Image.LANCZOS)


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    im = paint()
    im.save(os.path.join(OUT, "face.png"), optimize=True)
    print("face_paint: %dx%d -> %s" % (im.width, im.height, os.path.join(OUT, "face.png")))
