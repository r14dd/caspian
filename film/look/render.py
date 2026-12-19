"""Frame composition for the look proof: camera crop, shoreline lines, scrim, type, grain.
Everything is drawn at final 1920x1080 resolution so lines and type stay sharp."""
import os

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from skimage import measure
from scipy import ndimage

import common as c
import fonts
import grade

FW, FH = 1920, 1080
MX, MY = 120, 80                      # title-safe margins
TEXT = np.array([0xf4, 0xf1, 0xea], "f4") / 255
YELLOW = np.array([0xf0, 0xbe, 0x00], "f4") / 255
COVER = FW / grade.W2                 # photo scale that fills the frame width
SS = 3                                # line supersampling
BIG_PX = 160                          # the peak number (640 km2): used once in the film
TITLE_PX = 64                         # the closing title: long line, so one step below the year
YEAR_PX, LABEL_PX, SLOT = 96, 24, 60  # one type scale for every frame; SLOT = tabular digit advance
YEAR_BASE = FH - MY                   # baseline of the year (and of a lone label line)
LABEL_BASE = YEAR_BASE - 71 - 26      # label sits on the line above the year


# ---------------------------------------------------------------- easing
def ease(u, x1=0.4, y1=0.0, x2=0.2, y2=1.0):
    """cubic-bezier(0.4, 0, 0.2, 1): the film's one easing curve."""
    u = min(max(float(u), 0.0), 1.0)
    lo, hi = 0.0, 1.0
    for _ in range(40):
        t = (lo + hi) / 2
        x = 3 * (1 - t) ** 2 * t * x1 + 3 * (1 - t) * t * t * x2 + t ** 3
        lo, hi = (t, hi) if x < u else (lo, t)
    t = (lo + hi) / 2
    return 3 * (1 - t) ** 2 * t * y1 + 3 * (1 - t) * t * t * y2 + t ** 3


# ---------------------------------------------------------------- shorelines
def _chaikin(p, closed, passes=2):
    for _ in range(passes):
        a, b = (p[:-1], np.roll(p[:-1], -1, 0)) if closed else (p[:-1], p[1:])
        n = np.empty((2 * len(a), 2), p.dtype)
        n[0::2] = 0.75 * a + 0.25 * b
        n[1::2] = 0.25 * a + 0.75 * b
        p = np.vstack([n, n[:1]]) if closed else np.vstack([p[:1], n, p[-1:]])
    return p


def contours(mask60, min_perimeter=36.0, k=2):
    """Smooth shoreline polylines in photo pixels (edge coordinates) from a 60 m sea mask.
    Blurred mask re-thresholded at 0.5, then two Chaikin passes; closed loops shorter than
    about 40 output px (36 photo px) are dropped. `k` is image pixels per 60 m pixel: 2 for the 30 m photo,
    1 for out/rgb (coordinates are then in 60 m pixels)."""
    f = ndimage.gaussian_filter(mask60.astype("f4"), 1.3)
    f = np.pad(f, 1, mode="edge")                  # the window edge is not a shore
    out = []
    for p in measure.find_contours(f, 0.5):
        pts = np.stack([k * (p[:, 1] - 1) + k / 2, k * (p[:, 0] - 1) + k / 2], 1).astype("f4")
        closed = bool(np.allclose(pts[0], pts[-1]))
        if closed and np.hypot(*np.diff(pts, axis=0).T).sum() < min_perimeter:
            continue
        if len(pts) < 6:
            continue
        out.append(_chaikin(pts, closed))
    return out


def line_alpha(polys, box, scale, width, size=(FW, FH)):
    """Antialiased alpha (0..1) of polylines for a camera box."""
    im = Image.new("L", (size[0] * SS, size[1] * SS), 0)
    d = ImageDraw.Draw(im)
    x0, y0 = box[0], box[1]
    for p in polys:
        pts = (p - [x0, y0]) * scale * SS
        if pts[:, 0].max() < -10 or pts[:, 0].min() > size[0] * SS + 10:
            continue
        if pts[:, 1].max() < -10 or pts[:, 1].min() > size[1] * SS + 10:
            continue
        d.line([tuple(v) for v in pts.tolist()], fill=255, width=int(round(width * SS)), joint="curve")
    return np.asarray(im.resize(size, Image.BOX), dtype="f4") / 255


def knockout(x0, y0, x1, y1, feather=34):
    """1 outside, 0 inside a soft box: lines step back from the type block."""
    m = np.zeros((FH, FW), "f4")
    m[int(y0):int(y1), int(x0):int(x1)] = 1
    m = ndimage.gaussian_filter(m, feather)
    return 1 - np.clip(m / 0.85, 0, 1)


# ---------------------------------------------------------------- type
def mono_width(text, size=LABEL_PX):
    f = ImageFont.truetype(fonts.path("JetBrainsMono-400"), size)
    return len(text) * (f.getlength("M") + size * 0.10) - size * 0.10


def _mono(d, x, y, text, size=LABEL_PX, upper=True):
    f = ImageFont.truetype(fonts.path("JetBrainsMono-400"), size)
    fx = ImageFont.truetype(fonts.path("JetBrainsMono-400-ext"), size)   # latin-ext glyphs (schwa)
    adv = f.getlength("M") + size * 0.10               # letter-spacing 10%
    for ch in (text.upper() if upper else text):
        d.text((x, y), ch, font=fx if ord(ch) > 0x17f else f, fill=255, anchor="ls")
        x += adv


def text_layer(items):
    """items: ('mono', x, baseline, text) | ('year', x, baseline, '2026') | ('title', x, baseline, text).
    Returns an L-mode alpha at frame size."""
    im = Image.new("L", (FW, FH), 0)
    d = ImageDraw.Draw(im)
    for kind, x, y, t in items:
        if kind == "mono":
            _mono(d, x, y, t)
        elif kind == "monol":                         # mono, case kept (units: "1.4 km")
            _mono(d, x, y, t, upper=False)
        elif kind == "big":                           # the film's one peak number
            f = ImageFont.truetype(fonts.path("Manrope-600-prop"), BIG_PX)
            d.text((x, y), t, font=f, fill=255, anchor="ls")
        elif kind == "year":
            f = ImageFont.truetype(fonts.path("Manrope-600"), YEAR_PX)
            for i, ch in enumerate(t):               # fixed slots: tabular, no jitter
                d.text((x + i * SLOT, y), ch, font=f, fill=255, anchor="ls")
        elif kind == "title":
            f = ImageFont.truetype(fonts.path("Manrope-600"), TITLE_PX)
            d.text((x, y), t, font=f, fill=255, anchor="ls")
    return np.asarray(im, dtype="f4") / 255


def scrim():
    """Transparent to 50% black over the bottom 24% of the frame."""
    h = int(FH * 0.24)
    t = np.clip((np.arange(FH) - (FH - h)) / h, 0, 1)
    return (0.5 * t * t * (3 - 2 * t))[:, None, None].astype("f4")


GRAIN_STRENGTH = float(os.environ.get("FILM_GRAIN", 0.02))
GRAIN_SOFT = float(os.environ.get("FILM_GRAIN_SOFT", 0.6))   # px; clumps the noise the way film grain clumps


def grain(rng, strength=None, soft=None):
    strength = GRAIN_STRENGTH if strength is None else strength
    soft = GRAIN_SOFT if soft is None else soft
    g = rng.standard_normal((FH, FW)).astype("f4")
    if soft:
        g = ndimage.gaussian_filter(g, soft)
    return (g / g.std() * strength)[..., None]


# ---------------------------------------------------------------- camera
def camera(zoom, cy=None, cx=None):
    s = COVER * zoom
    w, h = FW / s, FH / s
    cx = grade.W2 / 2 if cx is None else cx
    cy = grade.H2 / 2 if cy is None else cy
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2), s


def crop(plate, box):
    return np.asarray(Image.fromarray(plate).resize((FW, FH), Image.BICUBIC, box=box), dtype="f4") / 255


def over(base, layer_alpha, rgb, opacity=1.0):
    a = (layer_alpha * opacity)[..., None]
    return base * (1 - a) + np.asarray(rgb, "f4") * a


def to8(img):
    return np.clip(img * 255 + 0.5, 0, 255).astype("u1")


def ramp(year):
    h = c.RINGS["colors"][str(year)]
    return np.array([int(h[i:i + 2], 16) for i in (1, 3, 5)], "f4") / 255
