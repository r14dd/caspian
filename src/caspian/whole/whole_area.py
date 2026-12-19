"""Seabed exposed around the whole Caspian between two summers, from the per-scene masks.

Vote and open sea as in series.py / frames.py. Exposed = open sea in the first
year, land in the second. frames.py also drops anything over 10 km from the first
year's shore as noise; in the flat north real retreat is wider than that, so both
figures are printed. The gate: inside the box of the Azerbaijani-coast map the
10 km figure must be within 2% of the published 644.0 km2.

Basins are split at 44.5 N and 40.3 N, plain lines of latitude near the two
underwater sills. Run from the repo root:
nice -n 19 uv run python -W ignore -m caspian.whole.whole_area SCENES_DIR 1995 2026
"""

import json
import sys

import numpy as np
from rasterio.warp import transform, transform_bounds
from scipy import ndimage

from caspian.maps.series import BBOX as COAST
from caspian.whole.whole import CRS_EA, H, LEFT, PX_KM2, RES, TOP, W

NEAR_KM = 10
PUBLISHED = 644.0


def vote(root, year):
    w, c = np.zeros((H, W), "u1"), np.zeros((H, W), "u1")
    for line in open(f"{root}/lists/{year}.csv"):
        z = np.load(f"{root}/scenes/{line.split(',')[0]}.npz")
        r0, r1, c0, c1 = z["window"]
        u = lambda k: np.unpackbits(z[k])[:(r1 - r0) * (c1 - c0)].reshape(r1 - r0, c1 - c0)
        w[r0:r1, c0:c1] += u("index") | u("flag")
        c[r0:r1, c0:c1] += u("clear")
    return w * 2 > c, c > 0


def open_sea(water):
    lab, _ = ndimage.label(water)
    return lab == np.bincount(lab.ravel())[1:].argmax() + 1


def rows_at(lat):
    """First grid row south of a latitude, per column (parallels curve on this grid)."""
    x = LEFT + (np.arange(W) + .5) * RES
    lon = np.linspace(40, 62, 2000)
    px, py = map(np.array, transform("EPSG:4326", CRS_EA, lon, np.full_like(lon, lat)))
    return ((TOP - np.interp(x, px, py)) / RES).astype(int)


def main():
    root, a, b = sys.argv[1], *map(int, sys.argv[2:4])
    (wa, sa), (wb, sb) = vote(root, a), vote(root, b)
    sea = open_sea(wa)
    both = sa & sb
    ex = sea & ~wb & both

    near = ndimage.distance_transform_edt(sea).astype("f4") <= NEAR_KM * 1000 / RES
    rr = np.arange(H)[:, None]
    n, m = rows_at(44.5), rows_at(40.3)
    basins = {"north": rr < n, "middle": (rr >= n) & (rr < m), "south": rr >= m}
    km = lambda x: round(float(x.sum() * PX_KM2), 1)
    out = {"years": [a, b], "open_sea_km2": {a: km(sea), b: km(open_sea(wb))},
           "sea_not_seen_in_one_year_km2": km(sea & ~both),
           "exposed_km2": km(ex), "exposed_within_10km_km2": km(ex & near),
           "by_basin": {k: {"sea": km(sea & v), "exposed": km(ex & v), "within_10km": km(ex & near & v)}
                        for k, v in basins.items()}}
    # the published box, corner by corner through its own lon/lat edges
    cols, rows = np.meshgrid(np.arange(0, W, 20), np.arange(0, H, 20))
    lon, lat = map(np.array, transform(CRS_EA, "EPSG:4326", (LEFT + (cols.ravel() + 10) * RES),
                                       (TOP - (rows.ravel() + 10) * RES)))
    box = ((lon > COAST[0]) & (lon < COAST[2]) & (lat > COAST[1]) & (lat < COAST[3])).reshape(cols.shape)
    box = np.repeat(np.repeat(box, 20, 0), 20, 1)[:H, :W]
    coast = km(ex & near & box)
    out["our_coast_km2"], out["published_km2"] = coast, PUBLISHED
    out["gate_2pct"] = abs(coast / PUBLISHED - 1) <= .02
    print(json.dumps(out, indent=1))
    json.dump(out, open(f"out/whole/area_{a}_{b}.json", "w"), indent=1)
    pic = np.full((H // 20, W // 20, 3), 235, "u1")
    f = lambda x: x[:H // 20 * 20, :W // 20 * 20].reshape(H // 20, 20, W // 20, 20).mean((1, 3))
    pic[f(sea) > .5] = (59, 111, 182)
    pic[f(ex) > .5] = (200, 85, 61)
    import rasterio
    with rasterio.open(f"out/whole/area_{a}_{b}.png", "w", driver="PNG", width=pic.shape[1], height=pic.shape[0],
                       count=3, dtype="uint8") as d:
        d.write(pic.transpose(2, 0, 1))


if __name__ == "__main__":
    main()
