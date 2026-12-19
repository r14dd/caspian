"""Data for the whole-sea exhibit (site/lab/whole.js): seabed exposed from 1995 to 2026 around the Caspian.

Reads out/whole_cloud through whole_area.vote and open_sea (never writes there). Exposed = open sea in
1995, no water in 2026, seen in both (whole_area.py), so the first thing this does is reproduce the
published 22,636 km2 and its split by basin and stop if it does not. The numbers and their ranges are
copied, rounded, from research/2026-12-17/range_1995_2026.json; the middle basin gets none.

The picture is one 8-bit palette PNG, BLOCK x BLOCK pixels (600 m) per picture pixel, no text in it:
  0 land  1 water in both years  2 seabed exposed  3 not seen in one of the years
  4 Kara-Bogaz-Gol, left out  5 and 6 the stripes of "not seen" (5 is the stripe, 6 the gap)
A block takes the class that fills most of it among exposed, still water and Kara-Bogaz-Gol (one that fills
under a fifth is land), so the thin strips of the middle and south keep their colour. "Not seen" is decided
on its own: over half the block unseen in either year, within 40 km of the sea, in a patch of 300 blocks or more. The basin lines at 44.5 N and 40.3 N and the
outline of the window behind the coast figure are drawn by the page from the points in whole.json.

Run from the repo root: nice -n 19 uv run --frozen python -W ignore -m caspian.lab.lab_whole
"""

import json

import numpy as np
import rasterio
from rasterio.warp import transform
from scipy import ndimage

from caspian.maps.series import BBOX as COAST
from caspian.whole.whole import CRS_EA, H, LEFT, PX_KM2, RES, TOP, W
from caspian.whole.whole_area import open_sea, rows_at, vote
from caspian.whole.whole_check import KBG, in_box

ROOT, A, B = "out/whole_cloud", 1995, 2026
RANGE = "research/2026-12-17/range_1995_2026.json"
BLOCK, MIN_SHARE, NEAR_KM, MIN_UNSEEN = 10, 0.2, 40, 300  # 300 blocks = 108 km2: gaps smaller than that are specks
PALETTE = {0: (233, 230, 223), 1: (59, 111, 182), 2: (200, 85, 61), 3: (180, 178, 170), 4: (155, 180, 214),
           5: (180, 178, 170), 6: (244, 242, 236)}


def counts(sea, wb, both, kbg):
    """Per picture pixel: how many full-size pixels are exposed, still water, left out, not seen."""
    h, w = H // BLOCK, W // BLOCK
    out = np.zeros((4, h, w), "i2")
    step = BLOCK * 50
    for r in range(0, h * BLOCK, step):
        s = np.s_[r:min(r + step, h * BLOCK), :w * BLOCK]
        n = s[0].stop - s[0].start
        red = lambda m: m.reshape(n // BLOCK, BLOCK, w, BLOCK).sum((1, 3))
        i = slice(r // BLOCK, r // BLOCK + n // BLOCK)
        out[0, i] = red(sea[s] & ~wb[s] & both[s])
        out[1, i] = red(sea[s] & wb[s] & both[s])
        out[2, i] = red(wb[s] & ~sea[s] & kbg[s])
        out[3, i] = red(~both[s])
    return out


def main():
    wa, sa = vote(ROOT, A)
    sea = open_sea(wa)
    del wa
    wb, sb = vote(ROOT, B)
    both = sa & sb
    del sa, sb
    ex = sea & ~wb & both
    km = lambda m: round(float(m.sum() * PX_KM2), 1)
    rng = json.load(open(RANGE))["range"]
    nr, mr = rows_at(44.5), rows_at(40.3)
    rr = np.arange(H)[:, None]
    for name, v in (("north", rr < nr), ("middle", (rr >= nr) & (rr < mr)), ("south", rr >= mr)):
        got, want = km(ex & v), rng[name]["exposed_km2"]
        assert abs(got - want) < 0.15, f"{name}: {got} km2 against the published {want}"
    got = km(ex)
    assert abs(got - rng["whole"]["exposed_km2"]) < 0.15, got
    print("gate: exposed", got, "km2, as published", flush=True)

    kbg = in_box(KBG, (0, H, 0, W))
    c = counts(sea, wb, both, kbg)
    del sea, wb, kbg, ex, both
    frac = c / BLOCK ** 2
    cls = np.zeros(frac.shape[1:], "u1")
    best = frac[:3].argmax(0)
    ok = frac[:3].max(0) >= MIN_SHARE
    for k, src in ((2, 0), (1, 1), (4, 2)):
        cls[ok & (best == src)] = k
    # not seen: more than half the block, and near the sea (a gap in the footprint inland is not the story)
    near = ndimage.distance_transform_edt(~(cls > 0)) * BLOCK * RES / 1000 <= NEAR_KM
    unseen = (frac[3] > .5) & near & (cls != 2)
    lab, n = ndimage.label(unseen)
    big = np.bincount(lab.ravel(), minlength=n + 1) >= MIN_UNSEEN
    big[0] = False
    cls[big[lab]] = 3
    rows, cols = np.nonzero(cls > 0)
    pad = 6
    y0, y1, x0, x1 = max(rows.min() - pad, 0), min(rows.max() + pad + 1, cls.shape[0]), max(cols.min() - pad, 0), min(cols.max() + pad + 1, cls.shape[1])
    cls = cls[y0:y1, x0:x1]
    yy, xx = np.mgrid[0:cls.shape[0], 0:cls.shape[1]]
    cls = np.where((cls == 3) & ((xx + yy) % 8 >= 3), 6, np.where(cls == 3, 5, cls)).astype("u1")
    with rasterio.open("site/lab/whole.png", "w", driver="PNG", width=cls.shape[1], height=cls.shape[0], count=1, dtype="uint8") as d:
        d.write(cls, 1)
        d.write_colormap(1, {k: v + (255,) for k, v in PALETTE.items()})

    px = lambda col, row: [round(col / BLOCK - x0, 1), round(row / BLOCK - y0, 1)]
    cols_px = np.linspace(0, W - 1, 7).astype(int)
    lines = {k: [px(c_, int(v[c_])) for c_ in cols_px] for k, v in (("north_middle", nr), ("middle_south", mr))}
    lon, lat = np.array([COAST[0], COAST[2], COAST[2], COAST[0]]), np.array([COAST[3], COAST[3], COAST[1], COAST[1]])
    ex_, ey_ = transform("EPSG:4326", CRS_EA, lon.tolist(), lat.tolist())
    box = [px((x - LEFT) / RES, (TOP - y) / RES) for x, y in zip(ex_, ey_)]
    rd = lambda v, q: int(round(v / q) * q)
    site = json.load(open("site/data.json"))  # the coast figure the page already shows, rounded as its headline is
    coast = {"value": rd(site["series"][-1]["by_region"]["coast"], 10), "half": int(site["uncertainty_km2"])}
    out = {"width": int(cls.shape[1]), "height": int(cls.shape[0]), "lines": lines, "coast_box": box,
           "coast_km2": coast,
           "km2": {k: {"value": rd(rng[k]["exposed_km2"], 100), "half": rd(rng[k]["half_range_km2"], 100)}
                   for k in ("whole", "north", "south")}}
    json.dump(out, open("site/lab/whole.json", "w"), separators=(",", ":"))
    print(json.dumps(out["km2"]), cls.shape, flush=True)


if __name__ == "__main__":
    main()
