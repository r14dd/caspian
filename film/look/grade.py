"""Grade for the look proof. Land: per-channel histogram match to 2026, fitted on land that is land in
1995 and in that year. Sea: luminance matched to 2026's sea, then chroma pulled to one calm tone.
Then a gentle S-curve and saturation 0.85. Seabed tint and plate caching live here too."""
import os

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage import color

import common as c

SEA_TONE = np.array([0x2f, 0x5f, 0x66]) / 255.0
SEABED = np.array([0xc8, 0x55, 0x3d]) / 255.0
REF = 2026
W2, H2 = 1756, 1146


def up(mask60, sigma=0.8, size=(W2, H2)):
    """60 m boolean mask to a soft 0..1 alpha at photo resolution (about 2 px feather)."""
    f = ndimage.gaussian_filter(mask60.astype("f4"), sigma)
    im = Image.fromarray(f, "F").resize(size, Image.BILINEAR)
    return np.clip((np.asarray(im) - 0.5) * 1.6 + 0.5, 0, 1)


def _map_from(src, ref, bins=256):
    qs = np.linspace(0, 1, bins)
    return np.quantile(src, qs), np.quantile(ref, qs)


def _match(x, src, ref):
    s, r = _map_from(src, ref)
    return np.interp(x, s, r)


def sea_tone_lab():
    lab = color.rgb2lab(SEA_TONE.reshape(1, 1, 3))[0, 0]
    ch = np.hypot(lab[1], lab[2]) * (2 / 3)          # desaturated by a third
    ang = np.arctan2(lab[2], lab[1])
    return lab[0], ch * np.cos(ang), ch * np.sin(ang)


def scurve(x, a=0.35):
    s = x * x * (3 - 2 * x)
    return x + a * (s - x)


def finish(rgb):
    """Gentle S-curve, then saturation 0.85. rgb float 0..1."""
    rgb = scurve(np.clip(rgb, 0, 1))
    g = rgb @ np.array([0.2126, 0.7152, 0.0722], "f4")
    return np.clip(g[..., None] + (rgb - g[..., None]) * 0.85, 0, 1)


class Refs:
    """Statistics of the reference year (land pixels and sea luminance), measured once.
    Default: the Gizil 2026 photograph. Pass `img` (HxWx3 uint8) and `sea` (its 60 m sea mask) for another
    reference, e.g. a whole-coast plate."""
    def __init__(self, seas=None, img=None, sea=None):
        if img is None:
            img, sea = c.photo("gizil", REF), seas[REF]
        size = (img.shape[1], img.shape[0])
        a = up(sea, size=size) > 0.5
        land = ~a & ~ndimage.binary_dilation(a, iterations=6)
        self.land = [img[..., k][land].astype("f4") / 255 for k in range(3)]
        core = ndimage.binary_erosion(a, iterations=8)
        lab = color.rgb2lab((img[core].astype("f4") / 255).reshape(-1, 1, 3))[:, 0]
        self.sea_L = lab[:, 0]
        self.sea_L_med = np.median(self.sea_L)


def grade_single(rgb8, sea60):
    """One photograph with no year to match against (Absheron): sea pulled to the tone, no seabed tint."""
    p = rgb8.astype("f4") / 255
    size = (p.shape[1], p.shape[0])
    sa = up(sea60, size=size)
    core = ndimage.binary_erosion(sa > 0.5, iterations=8)
    lab = color.rgb2lab(p)
    Lt, at, bt = sea_tone_lab()
    L = Lt + (lab[..., 0] - np.median(lab[..., 0][core])) * 0.8
    a_ = at + (lab[..., 1] - np.median(lab[..., 1][core])) * 0.35
    b_ = bt + (lab[..., 2] - np.median(lab[..., 2][core])) * 0.35
    sea = color.lab2rgb(np.stack([np.clip(L, 4, 90), a_, b_], -1).astype("f8")).astype("f4")
    return finish(p * (1 - sa[..., None]) + sea * sa[..., None])


class Fit:
    """What one year's grade measures on its own picture: land maps per channel, sea luminance map, sea chroma centre."""


def _extend(m):
    """Maps end at the first and last quantile; beyond them continue with slope 1 instead of going flat."""
    s, r = m
    return np.r_[s[0] - 1, s, s[-1] + 1], np.r_[r[0] - 1, r, r[-1] + 1]


def fit(rgb8, sea60, sea95_60, refs, extend=False):
    """Measure the year against the reference. Statistics only, no pixel work beyond the masks.
    Fit on a window (e.g. the Gizil one) and apply to a bigger picture with extend=True."""
    size = (rgb8.shape[1], rgb8.shape[0])
    hard = up(sea60, size=size) > 0.5
    # land: fit on stable land only (land in 1995 and now), away from the shore
    stable = up(sea60 | sea95_60, size=size) < 0.5
    stable = ndimage.binary_erosion(stable, iterations=6) & (rgb8.max(-1) > 15)    # 15/255 < 0.06 < 16/255
    f = Fit()
    f.land = [_map_from(rgb8[..., k][stable].astype("f4") / 255, refs.land[k]) for k in range(3)]
    if extend:
        f.land = [_extend(m) for m in f.land]
    # sea: luminance to the reference sea, centred on the tone; chroma pulled to the tone
    core = ndimage.binary_erosion(hard, iterations=8)
    lab = color.rgb2lab((rgb8[core].astype("f4") / 255).reshape(-1, 1, 3))[:, 0]
    f.L_map = _map_from(lab[:, 0], refs.sea_L)
    if extend:
        f.L_map = _extend(f.L_map)
    f.a_med, f.b_med = np.median(lab[:, 1]), np.median(lab[:, 2])
    f.L_ref_med = refs.sea_L_med
    return f


def apply(rgb8, sa, f, seabed_m=None):
    """Grade a picture (or a strip of rows) with a Fit. sa: soft sea alpha for the same rows, seabed_m: seabed alpha."""
    p = rgb8.astype("f4") / 255
    land = np.empty_like(p)
    for k in range(3):
        land[..., k] = np.interp(p[..., k], *f.land[k])
    lab = color.rgb2lab(p)
    Lm = np.interp(lab[..., 0], *f.L_map)
    Lt, at, bt = sea_tone_lab()
    L = Lt + (Lm - f.L_ref_med) * 0.8
    a_ = at + (lab[..., 1] - f.a_med) * 0.35
    b_ = bt + (lab[..., 2] - f.b_med) * 0.35
    sea = color.lab2rgb(np.stack([np.clip(L, 4, 90), a_, b_], -1).astype("f8")).astype("f4")
    out = land * (1 - sa[..., None]) + sea * sa[..., None]
    out = finish(out)
    if seabed_m is not None:
        out = out * (1 - 0.4 * seabed_m[..., None]) + out * SEABED * 0.4 * seabed_m[..., None]
    return out


def grade(rgb8, sea60, sea95_60, refs, tint_mask=None, seabed=True, min_px=130):
    """rgb8: photo; sea60: that year's sea mask on the 60 m grid. Returns float 0..1 image."""
    size = (rgb8.shape[1], rgb8.shape[0])
    m = seabed_alpha(sea60, sea95_60, min_px, size) if seabed else None
    return apply(rgb8, up(sea60, size=size), fit(rgb8, sea60, sea95_60, refs), m)


def seabed_alpha(sea60, sea95_60, min_px=130, size=(W2, H2)):
    """Sea in 1995, land now. Thin streaks and patches under about 150 output px are dropped (min_px counts
    pixels of the grid `size`: 130 at the 30 m photo, 32 on the 60 m grid), the edge is feathered about 1.5 px."""
    hard = (up(sea95_60, size=size) > 0.5) & (up(sea60, size=size) < 0.5)
    hard = ndimage.binary_opening(hard, structure=ndimage.generate_binary_structure(2, 1))
    lab, n = ndimage.label(hard)
    keep = np.bincount(lab.ravel(), minlength=n + 1) >= min_px
    keep[0] = False
    return ndimage.gaussian_filter(keep[lab].astype("f4"), 0.8)


def plate_path(region, year):
    return f"{c.CACHE}/plate_{region}_{year}.png"


def plates(years, force=False):
    """Graded plates as uint8 arrays {year: HxWx3}, cached on disk."""
    seas = c.sea_masks()
    refs = None
    out = {}
    for y in years:
        pth = plate_path("gizil", y)
        if not force and os.path.exists(pth):
            out[y] = np.asarray(Image.open(pth))
            continue
        refs = refs or Refs(seas)
        g = grade(c.photo("gizil", y), seas[y], seas[c.BASELINE], refs)
        Image.fromarray((g * 255 + 0.5).astype("u1")).save(pth)
        out[y] = np.asarray(Image.open(pth))
    return out


if __name__ == "__main__":
    import sys
    ys = [int(a) for a in sys.argv[1:]] or list(range(1995, 2027))
    seas = c.sea_masks()
    P = plates(ys, force=True)
    for y in ys:
        a = up(seas[y]) > 0.5
        core = ndimage.binary_erosion(a, iterations=8)
        lab = color.rgb2lab(P[y].astype("f4") / 255)
        print(y, "sea L %.1f  a %.1f  b %.1f  Lstd %.1f" % (np.mean(lab[..., 0][core]), np.mean(lab[..., 1][core]),
                                                          np.mean(lab[..., 2][core]), np.std(lab[..., 0][core])))
