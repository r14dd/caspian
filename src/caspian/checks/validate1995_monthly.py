"""Outside check of the 1995 shoreline against the JRC Global Surface Water MONTHLY history.

Same server and tile grid as validate1995.py. Each monthly pixel is 0 no data,
1 not water, 2 water (checked on the control months: see "histogram" in the
JSON). Unlike the yearly maps, a 0 here is a gap, so valid = (value != 0) and a
gap can never count as land.

A month is "sound" only if it meets the bar the two sound yearly maps met
(1998: band coverage 0.94, 2019: 0.97), fixed before any net or IoU was read:
valid fraction of the 5 km band >= 0.90 AND valid fraction of the band inside
each of the three close-up windows >= 0.90. Control months (July 1998 and July
2019) run through the same code give the yardstick. Months June-September match
the project's summer vote; other months are flagged as a seasonal mismatch.

Order: controls, then 1995. 1994 and 1996 are read only if no 1995 month is sound.
Positive net = the project has more water than JRC.

Run from the repo root: nice -n 19 uv run python -W ignore -m caspian.checks.validate1995_monthly
"""

import json
import os
import time

import numpy as np
import rasterio

from caspian.maps.frames import REGIONS, window
from caspian.checks.validate import CACHE, band_and_edge, compare, project_maps, read_tile
from caspian.maps.series import H, PX_KM2, W

URL = ("/vsicurl/https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GSWE/MonthlyHistory/LATEST/tiles/"
       "{y}/{y}_{m:02d}/{y}_{m:02d}-{r:010d}-{c:010d}.tif")
TILES = [(r, c) for r in (120000, 160000) for c in (880000, 920000)]  # 30-50N, 40-60E
BAR = 0.90
OUT = "out/validate1995_monthly.json"


def month_map(y, m):
    path = f"{CACHE}/jrcm_{y}_{m:02d}.npy"
    if os.path.exists(path):
        return np.load(path)
    mosaic = np.zeros((H, W), "u1")
    for r, c in TILES:
        t0 = time.time()
        tile = read_tile(URL.format(y=y, m=m, r=r, c=c), 0)
        fresh = (mosaic == 0) & (tile != 0)
        mosaic[fresh] = tile[fresh]
        print(f"  {y}-{m:02d} tile {r}-{c} read in {time.time() - t0:.0f}s", flush=True)
    os.makedirs(CACHE, exist_ok=True)
    np.save(path, mosaic)
    return mosaic


def score(m, s, band, edge, regions, name, y, mo):
    valid, water = m != 0, m == 2
    row = compare(s, water, valid, band, edge, regions)
    cover = {}
    for key, sl in regions.items():
        b = band[sl]
        cover[key] = round(float((valid[sl] & b).sum() / max(b.sum(), 1)), 4)
    sound = row["band_valid_frac"] >= BAR and min(cover.values()) >= BAR
    row.update({"year": y, "month": mo, "label": name, "region_band_valid_frac": cover,
                "summer": 6 <= mo <= 9 if mo else None, "sound": bool(sound),
                "jrc_water_km2_in_band": round(float((water & band).sum() * PX_KM2), 1)})
    print(f"{name}: band valid {row['band_valid_frac']:.3f} windows {cover} net {row['net_km2']:+.1f} km2 "
          f"IoU {row['iou']} sound={sound}", flush=True)
    return row


def run_year(y, mo_list, geo, regions, rows, hist):
    s, band, edge = geo
    maps = {}
    for mo in mo_list:
        try:
            m = month_map(y, mo)
        except Exception as e:
            print(f"{y}-{mo:02d}: not read: {e}", flush=True)
            continue
        maps[mo] = m
        vals = np.bincount(m.ravel(), minlength=3)[:3]
        hist[f"{y}-{mo:02d}"] = {"gap_0": int(vals[0]), "not_water_1": int(vals[1]), "water_2": int(vals[2])}
        rows.append(score(m, s, band, edge, regions, f"{y}-{mo:02d}", y, mo))
    # extra, not a single month: June-September vote over the months that have data per pixel
    summer = [maps[mo] for mo in (6, 7, 8, 9) if mo in maps]
    if len(summer) > 1:
        v = np.stack([x != 0 for x in summer]).sum(0)
        w = np.stack([x == 2 for x in summer]).sum(0)
        comp = np.where(v == 0, 0, np.where(w * 2 > v, 2, 1)).astype("u1")
        rows.append(score(comp, s, band, edge, regions, f"{y} Jun-Sep vote", y, 0))


def main():
    years = (1994, 1995, 1996, 1998, 2019)
    proj, seen = project_maps(years)
    regions = {k: window(REGIONS[k][1], 1) for k in ("kura", "absheron", "gizil")}
    geo = {y: band_and_edge(proj[y], seen[y]) for y in years}
    rows, hist = [], {}
    run_year(1998, [7], geo[1998], regions, rows, hist)  # controls
    run_year(2019, [7], geo[2019], regions, rows, hist)
    run_year(1995, range(1, 13), geo[1995], regions, rows, hist)
    ok = [r for r in rows if r["year"] == 1995 and r["month"] and r["sound"]]
    if not ok:
        for y in (1994, 1996):
            run_year(y, range(1, 13), geo[y], regions, rows, hist)
    json.dump({"band_km": 5, "bar": BAR, "coding": "0 gap, 1 not water, 2 water (see histogram)",
               "sign": "net = project water minus JRC water", "histogram": hist, "rows": rows,
               "sound_1995_months": [r["month"] for r in ok]}, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    # the server answers 502 for stretches: fail a read after 30 s and retry rather than hang
    with rasterio.Env(GDAL_HTTP_TIMEOUT="30", GDAL_HTTP_RETRY_DELAY="3"):
        main()
