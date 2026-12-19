"""Turn the cached yearly masks into the site's map frames and data.json."""

import csv
import json
import os

import numpy as np
import rasterio
from scipy import ndimage
from rasterio.transform import rowcol
from rasterio.warp import transform_bounds

from caspian.maps.series import CRS_UTM, H, MASKS, PX_KM2, RES, TRANSFORM, W, YEARS, load, sea

REGIONS = {  # id: (name, lon/lat bbox or None for the whole frame, downsample step)
    "coast": ("Whole coast", None, 4),
    "absheron": ("Absheron", (49.40, 40.20, 50.40, 40.65), 1),
    "kura": ("Kura delta", (49.10, 39.10, 49.70, 39.60), 1),
    "gizil": ("Gizil-Aghaj bay", (48.80, 38.85, 49.40, 39.15), 1),
}
BASELINE = 1995  # year the sea level peaked in the altimetry record
NEAR_KM = 10  # exposure is only counted this close to the 1995 shoreline
UNCERTAINTY_KM2 = 150  # one-pixel bias along the 1995 sea edge, see LIMITS.md
WATER, LAND, EXPOSED = (0x3B, 0x6F, 0xB6), (0xE9, 0xE6, 0xDF), (0xC8, 0x55, 0x3D)


def window(bbox, step):
    if bbox is None:
        return slice(0, H, step), slice(0, W, step)
    left, bottom, right, top = transform_bounds("EPSG:4326", CRS_UTM, *bbox)
    r0, c0 = rowcol(TRANSFORM, left, top)
    r1, c1 = rowcol(TRANSFORM, right, bottom)
    return slice(max(r0, 0), min(r1, H), step), slice(max(c0, 0), min(c1, W), step)


def main():
    years = [y for y in YEARS if os.path.exists(f"{MASKS}/{y}.npz")]
    water, seen_pct, prev = {}, {}, None
    for y in years:
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        water[y], seen_pct[y], prev = w, round(100 * seen.mean(), 1), w
    seas = {y: sea(water[y]) for y in years}
    base = BASELINE

    level = {}
    if os.path.exists("data/level.csv"):
        for r in csv.DictReader(open("data/level.csv")):
            level[int(r["year"])] = float(r["level_m_egm2008"])

    # open-sea pixels far from the 1995 shore that read as land are sensor noise
    near = ndimage.distance_transform_edt(seas[base]) <= NEAR_KM * 1000 / RES
    series, regions = [], []
    for rid, (name, bbox, step) in REGIONS.items():
        os.makedirs(f"site/frames/{rid}", exist_ok=True)
        rows, cols = window(bbox, step)
        shape = water[base][rows, cols].shape
        regions.append({"id": rid, "name": name, "width": shape[1], "height": shape[0],
                        "x0": int(cols.start), "y0": int(rows.start), "step": step})
    for y in years:
        exposed = seas[base] & near & ~water[y]
        series.append({"year": y, "open_sea_km2": round(seas[y].sum() * PX_KM2, 1),
                       "land_gained_km2": round(exposed.sum() * PX_KM2, 1),
                       "by_region": {rid: round(float(exposed[window(b, 1)].sum()) * PX_KM2, 1)
                                     for rid, (_, b, _) in REGIONS.items()},
                       "level_m": level.get(y),
                       "level_change_m": None if y not in level else round(level[y] - level[base], 2),
                       "seen_pct": seen_pct[y]})
        for rid, (name, bbox, step) in REGIONS.items():
            rows, cols = window(bbox, step)
            w, e = water[y][rows, cols], exposed[rows, cols]
            rgb = np.empty((3, *w.shape), "u1")
            for b in range(3):
                rgb[b] = np.where(w, WATER[b], np.where(e, EXPOSED[b], LAND[b]))
            with rasterio.open(f"site/frames/{rid}/{y}.png", "w", driver="PNG", width=w.shape[1],
                               height=w.shape[0], count=3, dtype="uint8") as dst:
                dst.write(rgb)
    data = {"years": years, "baseline_year": base, "uncertainty_km2": UNCERTAINTY_KM2,
            "near_shore_km": NEAR_KM, "regions": regions, "series": series}
    if os.path.isdir("site/photos"):
        data["photos"] = True
    if os.path.exists("site/rings.json"):
        data["rings"] = json.load(open("site/rings.json"))
    json.dump(data, open("site/data.json", "w"), indent=1)
    print("baseline", base)
    for s in series:
        print(s["year"], s["land_gained_km2"], s["by_region"], s["level_change_m"])


if __name__ == "__main__":
    main()
