"""Water masks for the whole Caspian, every summer 1993-2026, one small file per scene.

Same scenes rule and water rule as series.py (summer, under 40% cloud, clearest
first, Landsat 7 last; MNDWI > 0 or the USGS water flag) at 60 m, on one
equal-area grid centred on the sea so areas add up across the three basins.

One addition: MNDWI > 0 at a green reflectance of BRIGHT or more is cloud the
quality flags missed, not water, so those pixels count as not seen.

Each scene is stored as packed water / clear bits with its grid window, so the
yearly vote can be rebuilt with another rule (calm days only, more scenes)
without downloading again. PER_TILE is higher in the shallow north, where wind
moves the waterline. Rerunning picks up where it stopped; scenes that failed are
listed in out/whole/failed.txt and tried again on the next run.

Run from the repo root: nice -n 19 uv run python -W ignore -m caspian.whole.whole [year ...]
"""

import csv
import os
import shutil
import sys
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

from caspian.maps.series import QA_BAD, BRIGHT

BBOX = (46.5, 36.5, 55.0, 47.2)
YEARS = range(1993, 2027)  # the altimeter record
CRS_EA = CRS.from_proj4("+proj=laea +lat_0=42 +lon_0=51 +datum=WGS84 +units=m")
RES = 60
NORTH_LAT = 44.0  # scene centres above this get more scenes
PER_TILE, PER_TILE_NORTH = 3, 6
THREADS = 4  # 12 was no faster on this line
MIN_FREE_GB = 40
OUT = "out/whole/scenes"

_l, _b, _r, _t = transform_bounds("EPSG:4326", CRS_EA, *BBOX, densify_pts=101)
LEFT, TOP = np.floor(_l / RES) * RES, np.ceil(_t / RES) * RES
W, H = int(np.ceil((_r - LEFT) / RES)), int(np.ceil((TOP - _b) / RES))
TRANSFORM = from_origin(LEFT, TOP, RES, RES)
PX_KM2 = RES * RES / 1e6


def scene_window(item):
    """Rows and columns of the grid this scene can touch."""
    l, b, r, t = transform_bounds("EPSG:4326", CRS_EA, *item.bbox, densify_pts=21)
    c0, c1 = max(int((l - LEFT) // RES), 0), min(int((r - LEFT) // RES) + 1, W)
    r0, r1 = max(int((TOP - t) // RES), 0), min(int((TOP - b) // RES) + 1, H)
    return r0, r1, c0, c1


def read(href, win):
    r0, r1, c0, c1 = win
    t = from_origin(LEFT + c0 * RES, TOP - r0 * RES, RES, RES)
    for attempt in range(5):
        try:
            # signed here, not when the list was made: the links expire within the hour
            with rasterio.open(planetary_computer.sign(href)) as src, WarpedVRT(
                    src, crs=CRS_EA, transform=t, width=c1 - c0, height=r1 - r0,
                    resampling=Resampling.nearest, nodata=0) as vrt:
                return vrt.read(1)
        except Exception as e:
            err = e
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f"unreadable after 5 tries: {err}")


def scene(item):
    path = f"{OUT}/{item.id}.npz"
    if os.path.exists(path):
        return 0.0
    t0, win = time.time(), scene_window(item)
    if win[1] <= win[0] or win[3] <= win[2]:
        return 0.0
    qa, g, s = (read(item.assets[b].href, win) for b in ("qa_pixel", "green", "swir16"))
    clear = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (s > 0)
    g, s = g.astype("f4") * 2.75e-5 - 0.2, s.astype("f4") * 2.75e-5 - 0.2
    flag = clear & ((qa & 128) != 0)
    index = clear & ((g - s) / np.maximum(g + s, 1e-6) > 0)
    cloud = index & (g >= BRIGHT)
    clear, index, flag = clear & ~cloud, index & ~cloud, flag & ~cloud
    tmp = f"{path}.tmp.npz"
    np.savez_compressed(tmp, index=np.packbits(index), flag=np.packbits(flag), clear=np.packbits(clear),
                        window=np.array(win), time=item.datetime.isoformat())
    os.replace(tmp, path)
    return time.time() - t0


def pick(catalog, year):
    tiles = defaultdict(list)
    for i in catalog.search(collections=["landsat-c2-l2"], bbox=BBOX, datetime=f"{year}-06-01/{year}-09-30",
                            query={"eo:cloud_cover": {"lt": 40}}).items():
        if "swir16" in i.assets and "green" in i.assets:
            tiles[i.properties["landsat:wrs_path"], i.properties["landsat:wrs_row"]].append(i)
    chosen = []
    for group in tiles.values():
        group.sort(key=lambda i: (i.properties["platform"] == "landsat-7", i.properties["eo:cloud_cover"], i.id))
        lat = (group[0].bbox[1] + group[0].bbox[3]) / 2
        chosen += group[:PER_TILE_NORTH if lat > NORTH_LAT else PER_TILE]
    return chosen


def main():
    years = [int(y) for y in sys.argv[1:]] or list(YEARS)
    os.makedirs(OUT, exist_ok=True)
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    print(f"grid {W} x {H}, {len(years)} years", flush=True)
    failed = []
    # both ends first, so the headline years exist even if the night is cut short
    for year in sorted(years, key=lambda y: (y not in (1995, 2021, 2026), y)):
        if shutil.disk_usage(".").free < MIN_FREE_GB * 1e9:
            sys.exit(f"stopped: under {MIN_FREE_GB} GB free")
        t0 = time.time()
        for attempt in range(4):
            try:
                items = pick(catalog, year)
                break
            except Exception as e:
                print(f"{year}: list failed: {e}", flush=True)
                time.sleep(30 * (attempt + 1))
        else:
            failed.append((year, "list"))
            continue
        os.makedirs("out/whole/lists", exist_ok=True)
        with open(f"out/whole/lists/{year}.csv", "w", newline="") as f:
            w = csv.writer(f)
            w.writerows((i.id, i.properties["landsat:wrs_path"], i.properties["landsat:wrs_row"],
                         i.properties["eo:cloud_cover"], i.datetime.isoformat()) for i in items)
        bad = 0
        with ThreadPoolExecutor(THREADS) as pool:
            jobs = {i.id: pool.submit(scene, i) for i in items}
            for sid, j in jobs.items():
                try:
                    j.result()
                except Exception as e:
                    bad += 1
                    failed.append((year, sid))
                    print(f"  {sid} failed: {e}", flush=True)
        print(f"{year}: {len(items) - bad}/{len(items)} scenes, {(time.time() - t0) / 60:.1f} min", flush=True)
    with open("out/whole/failed.txt", "w") as f:
        f.writelines(f"{y} {s}\n" for y, s in failed)
    print(f"finished, {len(failed)} failed", flush=True)


if __name__ == "__main__":
    main()
