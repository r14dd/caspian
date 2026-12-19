"""Lower the sea on a seabed map and see what the coast looks like.

Ground height comes from two sources: our own shoreline-derived map for the
shelf already uncovered (out/depth.npy, 60 m), and NOAA ETOPO 2022 (about
450 m, same EGM2008 height reference) for seabed still under water.
The year attached to each level assumes the sea keeps falling at its recent
rate; two rates give the early and late year.
"""

import csv
import json
import os

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT

from caspian.maps.frames import EXPOSED, LAND, REGIONS, WATER, window
from caspian.maps.series import CRS_UTM, H, PX_KM2, TRANSFORM, W, load, sea

FUTURE = (0xE3, 0xA0, 0x4F)  # seabed that would be uncovered
STEPS_M = [0.5, 1, 1.5, 2, 3, 4, 5, 7, 10]  # metres below today's level


def main():
    rows = list(csv.DictReader(open("data/level.csv")))
    yrs = np.array([int(r["year"]) for r in rows])
    lv = np.array([float(r["level_m_egm2008"]) for r in rows])
    now_year, now = int(yrs[-1]), float(lv[-1])
    slow = np.polyfit(yrs[yrs >= 2006], lv[yrs >= 2006], 1)[0]   # 20-year rate
    fast = np.polyfit(yrs[yrs >= 2019], lv[yrs >= 2019], 1)[0]   # recent rate
    lo, hi = sorted([abs(slow), abs(fast)])

    depth = np.load("out/depth.npy")
    with rasterio.open("data/etopo_caspian.tif") as src, WarpedVRT(
        src, crs=CRS_UTM, transform=TRANSFORM, width=W, height=H, resampling=Resampling.bilinear
    ) as vrt:
        etopo = vrt.read(1)
    under = np.isneginf(depth)            # still sea today
    ground = np.where(under, np.minimum(etopo, now - 0.15), depth)  # NaN stays land
    was_sea_1995 = sea(load(1995)[0])
    sea_now = np.nan_to_num(ground, nan=np.inf) < now

    out = []
    for step in STEPS_M:
        level = round(now - step, 2)
        water = np.nan_to_num(ground, nan=np.inf) < level
        newly = sea_now & ~water
        out.append({"level_m": level, "drop_m": step,
                    "more_seabed_km2": round(float(newly.sum()) * PX_KM2, 0),
                    "year_early": int(round(now_year + step / hi)),
                    "year_late": int(round(now_year + step / lo))})
        for rid, (name, bbox, st) in REGIONS.items():
            os.makedirs(f"site/future/{rid}", exist_ok=True)
            r, c = window(bbox, st)
            w, n, e = water[r, c], newly[r, c], (was_sea_1995 & ~sea_now)[r, c]
            rgb = np.empty((3, *w.shape), "u1")
            for b in range(3):
                rgb[b] = np.where(w, WATER[b], np.where(n, FUTURE[b], np.where(e, EXPOSED[b], LAND[b])))
            with rasterio.open(f"site/future/{rid}/{step}.png", "w", driver="PNG", width=w.shape[1],
                               height=w.shape[0], count=3, dtype="uint8") as dst:
                dst.write(rgb)
    json.dump({"now_year": now_year, "now_level_m": now, "rate_m_per_year": [round(lo, 3), round(hi, 3)],
               "steps": out}, open("site/future.json", "w"), indent=1)
    print(f"today {now_year}: {now} m; fall rate {lo:.3f} to {hi:.3f} m/year")
    for o in out:
        print(o)


if __name__ == "__main__":
    main()
