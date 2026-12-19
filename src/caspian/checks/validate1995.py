"""Outside check of the 1995 shoreline against the JRC Global Surface Water
yearly maps (Pekel et al. 2016, Nature 540; EC Joint Research Centre; CC BY 4.0).

The JRC map for a year gives each 30 m pixel: 0 no data, 1 not water,
2 seasonal water, 3 permanent water. In these files ground that was never
water is 0 as well, so 0 counts as "not water" wherever the 3 km block around
it has any JRC value that year, and as "no data" elsewhere. Each map is warped
onto the project grid and compared inside a 5 km band around the project's
open-sea edge, the same way validate.py does for the land-cover products.

JRC has no observations for 1995, 1996 or 1997 on most of this coast (Kura and
Gizil-Aghaj are empty), so 1994 and 1998 are run as the nearest years on both
sides of the baseline, and 2019 (the last year on the server) as a control.

Both maps come from the same Landsat scenes, so this checks the method, not
the satellite. Positive net = the project has more water than JRC.

Run from the repo root: uv run python -W ignore -m caspian.checks.validate1995
"""

import json
import os

import numpy as np

from caspian.maps.frames import REGIONS, window
from caspian.checks.validate import CACHE, band_and_edge, compare, project_maps, read_tile
from caspian.maps.series import H, W

URL = ("/vsicurl/https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/YearlyClassification/LATEST/tiles/"
       "yearlyClassification{y}/yearlyClassification{y}-{r:010d}-{c:010d}.tif")
TILES = [(r, c) for r in (120000, 160000) for c in (880000, 920000)]  # 30-50N, 40-60E
YEARS = (1994, 1995, 1998, 2019)
BLOCK = 50  # px, 3 km
OUT = "out/validate1995.json"


def jrc(year):
    path = f"{CACHE}/jrc_{year}.npy"
    if os.path.exists(path):
        return np.load(path)
    mosaic = np.zeros((H, W), "u1")
    for r, c in TILES:
        tile = read_tile(URL.format(y=year, r=r, c=c), 0)
        fresh = (mosaic == 0) & (tile != 0)
        mosaic[fresh] = tile[fresh]
        print(f"  {year} tile {r}-{c} read", flush=True)
    os.makedirs(CACHE, exist_ok=True)
    np.save(path, mosaic)
    return mosaic


def main():
    proj, seen = project_maps(YEARS)
    regions = {k: window(REGIONS[k][1], 1) for k in ("kura", "absheron", "gizil")}
    rows = []
    for y in YEARS:
        try:
            m = jrc(y)
        except Exception as e:
            print(f"{y}: JRC map not read: {e}", flush=True)
            continue
        s, band, edge = band_and_edge(proj[y], seen[y])
        hb, wb = -(-H // BLOCK), -(-W // BLOCK)
        pad = np.zeros((hb * BLOCK, wb * BLOCK), bool)
        pad[:H, :W] = m != 0
        has = pad.reshape(hb, BLOCK, wb, BLOCK).any(axis=(1, 3))
        valid = np.repeat(np.repeat(has, BLOCK, 0), BLOCK, 1)[:H, :W]
        for label, water in (("seasonal or permanent", m >= 2), ("permanent only", m == 3)):
            row = compare(s, water, valid, band, edge, regions)
            row.update({"year": y, "jrc_water": label})
            rows.append(row)
            print(y, label, "net", row["net_km2"], "km2  offset", row["offset_m"], "m  IoU", row["iou"],
                  "valid", row["band_valid_frac"], row["region_net_km2"], flush=True)
    json.dump({"band_km": 5, "sign": "net = project water minus JRC water", "rows": rows}, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
