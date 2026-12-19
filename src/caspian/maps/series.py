"""Open-sea area along the whole Azerbaijani coast, every year 1990-2026.

Per year: every clear summer Landsat scene votes water / not water per pixel
(MNDWI > 0); majority wins. Open sea = largest connected water body.
Per-year masks are cached in out/masks/ so reruns only compute the stats.
"""

import csv
import os
import sys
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
from scipy import ndimage

BBOX = (48.60, 38.45, 50.70, 41.85)  # Astara to the Samur mouth
YEARS = range(1990, 2027)
CRS_UTM = CRS.from_epsg(32639)
RES = 60
PER_TILE = 3  # scenes per Landsat path/row per year
QA_BAD = 0b11111  # fill, dilated cloud, cirrus, cloud, shadow
BRIGHT = 0.3  # green reflectance; water is darker, so index > 0 above this is missed cloud
MASKS = "out/masks"

left, bottom, right, top = transform_bounds("EPSG:4326", CRS_UTM, *BBOX)
W, H = int((right - left) // RES), int((top - bottom) // RES)
TRANSFORM = from_origin(left, top, RES, RES)
PX_KM2 = RES * RES / 1e6


def read(href):
    with rasterio.open(href) as src, WarpedVRT(
        src, crs=CRS_UTM, transform=TRANSFORM, width=W, height=H,
        resampling=Resampling.nearest, nodata=0,
    ) as vrt:
        return vrt.read(1)


def scene(item):
    qa = read(item.assets["qa_pixel"].href)
    g = read(item.assets["green"].href).astype("f4")
    s = read(item.assets["swir16"].href).astype("f4")
    clear = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (s > 0)
    g, s = g * 2.75e-5 - 0.2, s * 2.75e-5 - 0.2
    # Landsat 8/9 reflectance is unreliable over dark deep water (SWIR can exceed
    # green), so the USGS water flag (QA bit 7) also counts as a water vote.
    water = clear & (((g - s) / np.maximum(g + s, 1e-6) > 0) | ((qa & 128) != 0))
    return water, clear


def pick(catalog, year):
    items = catalog.search(
        collections=["landsat-c2-l2"], bbox=BBOX,
        datetime=f"{year}-06-01/{year}-09-30",
        query={"eo:cloud_cover": {"lt": 40}},
    ).item_collection()
    tiles = defaultdict(list)
    for i in items:
        if "swir16" in i.assets and "green" in i.assets:
            tiles[(i.properties["landsat:wrs_path"], i.properties["landsat:wrs_row"])].append(i)
    chosen = []
    for group in tiles.values():
        # Landsat 7 last: its post-2003 scenes are striped
        group.sort(key=lambda i: (i.properties["platform"] == "landsat-7", i.properties["eo:cloud_cover"]))
        chosen += group[:PER_TILE]
    return chosen


def build(catalog, year):
    path = f"{MASKS}/{year}.npz"
    if os.path.exists(path):
        return
    items = pick(catalog, year)
    wsum = np.zeros((H, W), "u1")
    csum = np.zeros((H, W), "u1")
    failed = 0
    with ThreadPoolExecutor(4) as pool:
        futures = [pool.submit(scene, i) for i in items]
        for f in futures:
            try:
                water, clear = f.result()
            except Exception as e:  # one bad scene must not sink the year
                failed += 1
                print(f"  {year}: scene failed: {e}", flush=True)
                continue
            wsum += water
            csum += clear
    np.savez_compressed(path, water=np.packbits(wsum * 2 > csum), seen=np.packbits(csum > 0),
                        scenes=len(items) - failed)
    print(f"{year}: {len(items) - failed} scenes, {failed} failed, seen {(csum > 0).mean():.0%}", flush=True)


def load(year):
    z = np.load(f"{MASKS}/{year}.npz")
    unpack = lambda a: np.unpackbits(a)[: H * W].reshape(H, W).astype(bool)
    return unpack(z["water"]), unpack(z["seen"]), int(z["scenes"])


def sea(water):
    labels, n = ndimage.label(water)
    if n == 0:
        return water
    return labels == (np.bincount(labels.ravel())[1:].argmax() + 1)


def main():
    os.makedirs(MASKS, exist_ok=True)
    catalog = Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
    )
    for year in YEARS:
        try:
            build(catalog, year)
        except Exception as e:
            print(f"{year}: FAILED {e}", flush=True)

    rows, prev = [], None
    for year in YEARS:
        if not os.path.exists(f"{MASKS}/{year}.npz"):
            continue
        water, seen, scenes = load(year)
        if prev is not None:  # unseen pixels keep last year's value
            water = np.where(seen, water, prev)
        prev = water
        s = sea(water)
        rows.append({"year": year, "scenes": scenes, "seen_pct": round(100 * seen.mean(), 1),
                     "open_sea_km2": round(s.sum() * PX_KM2, 1),
                     "inland_water_km2": round((water & ~s).sum() * PX_KM2, 1)})
    with open("out/series.csv", "w", newline="") as f:
        wr = csv.DictWriter(f, fieldnames=rows[0].keys())
        wr.writeheader()
        wr.writerows(rows)
    for r in rows:
        print(r)


if __name__ == "__main__":
    sys.exit(main())
