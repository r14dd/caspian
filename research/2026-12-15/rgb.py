"""True-colour satellite picture of the coast for every year.

Per year: the least-cloudy summer scene of each Landsat path/row, laid down
clearest-first; later scenes only fill pixels still empty or cloudy.
Cached as out/rgb/<year>.npy (uint8, 3 x H x W).
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer
from pystac_client import Client

from caspian.maps.series import H, QA_BAD, W, YEARS, pick, read

OUT = "out/rgb"
LO, HI, GAMMA = 0.0, 0.30, 1 / 1.8  # reflectance stretch


def scene(item):
    qa = read(item.assets["qa_pixel"].href)
    clear = (qa != 0) & ((qa & QA_BAD) == 0)
    bands = []
    for name in ("red", "green", "blue"):
        v = read(item.assets[name].href).astype("f4") * 2.75e-5 - 0.2
        v = np.clip((v - LO) / (HI - LO), 0, 1) ** GAMMA
        bands.append((v * 254 + 1).astype("u1"))  # 0 is kept for "empty"
    return np.stack(bands), clear, qa != 0


def build(catalog, year):
    path = f"{OUT}/{year}.npy"
    if os.path.exists(path):
        return
    items = pick(catalog, year)
    items.sort(key=lambda i: (i.properties["platform"] == "landsat-7", i.properties["eo:cloud_cover"]))
    seen_tiles, first, fillers = set(), [], []
    for i in items:  # clearest scene per path/row first, the rest as fillers
        key = (i.properties["landsat:wrs_path"], i.properties["landsat:wrs_row"])
        (fillers if key in seen_tiles else first).append(i)
        seen_tiles.add(key)
    chosen = first + fillers[:6]
    out = np.zeros((3, H, W), "u1")
    filled = np.zeros((H, W), bool)   # has a clear pixel
    any_px = np.zeros((H, W), bool)   # has any pixel, even cloudy
    with ThreadPoolExecutor(4) as pool:
        for f in [pool.submit(scene, i) for i in chosen]:
            try:
                rgb, clear, valid = f.result()
            except Exception as e:
                print(f"  {year}: scene failed: {e}", flush=True)
                continue
            take = (clear & ~filled) | (valid & ~any_px)
            out[:, take] = rgb[:, take]
            filled |= clear
            any_px |= valid
    np.save(path, out)
    print(f"{year}: {len(chosen)} scenes, clear {filled.mean():.0%}", flush=True)


def main():
    os.makedirs(OUT, exist_ok=True)
    catalog = Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
    )
    for year in YEARS:
        try:
            build(catalog, year)
        except Exception as e:
            print(f"{year}: FAILED {e}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
