"""Shared paths and loaders for the look-proof film. Everything reads the site's own
photographs and the same yearly water masks that site/rings/ was drawn from."""
import json
import os

import numpy as np
from PIL import Image
from scipy import ndimage

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
SITE = f"{ROOT}/site"
OUT = f"{ROOT}/out/film"
CACHE = f"{OUT}/look_cache"
W_FRAME, H_FRAME = 3075, 6335          # the study window of src/caspian/maps/series.py
GIZIL = dict(x0=308, y0=5002, w=878, h=573)
COAST = dict(x0=0, y0=0, w=W_FRAME, h=H_FRAME)
BASELINE = 1995
RINGS = json.load(open(f"{SITE}/rings.json"))
YEARS = list(range(1990, 2027))


def photo(region, year):
    return np.asarray(Image.open(f"{SITE}/photos/{region}/{year}@2x.jpg").convert("RGB"))


def _sea(w):
    lab, n = ndimage.label(w)
    return lab == (np.bincount(lab.ravel())[1:].argmax() + 1)


def _fill_specks(s, min_px=60):
    lab, n = ndimage.label(~s)
    small = np.bincount(lab.ravel()) < min_px
    small[0] = False
    return s | small[lab]


def sea_masks(reg=GIZIL, name="gizil", years=None, keep=None):
    """Open-sea mask per year on the 60 m grid, built the way src/caspian/maps/rings.py builds it.
    `years` limits the chain (the unseen-pixel fill runs through the listed years only); `keep` limits
    which years are labelled and returned (the chain still runs through every year). Any window works."""
    path = f"{CACHE}/sea_{name}.npz"
    if os.path.exists(path):
        z = np.load(path)
        return {int(k): z[k] for k in z.files}
    os.makedirs(CACHE, exist_ok=True)
    prev, seas = None, {}
    for y in years or YEARS:
        z = np.load(f"{ROOT}/out/masks/{y}.npz")
        un = lambda a: np.unpackbits(a)[: H_FRAME * W_FRAME].reshape(H_FRAME, W_FRAME).astype(bool)
        w, seen = un(z["water"]), un(z["seen"])
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        if y >= BASELINE and (keep is None or y in keep):
            seas[y] = _fill_specks(_sea(w))[reg["y0"]:reg["y0"] + reg["h"], reg["x0"]:reg["x0"] + reg["w"]]
    ys = sorted(seas)
    seas = {y: (seas[y] | (seas[y - 1] & seas[y + 1])) if 0 < ys.index(y) < len(ys) - 1 else seas[y] for y in ys}
    np.savez_compressed(path, **{str(k): v for k, v in seas.items()})
    return seas


def absheron_sea():
    """2026 only: Absheron's sea mask (no later year exists for the one-year noise filter)."""
    reg = dict(x0=1220, y0=2246, w=1425, h=850)
    return sea_masks(reg, "absheron", [2023, 2024, 2025, 2026])[2026]
