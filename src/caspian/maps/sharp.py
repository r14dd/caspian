"""Sharper site photos: the same Landsat scenes at their native 30 m, for the three close-up windows.

composite.py reads everything on the 60 m grid the water maps use. This reads only red, green,
blue and the quality band, on a grid exactly twice as fine with the same origin, so each 60 m
pixel of the maps covers 2 x 2 photo pixels. Same scene choice (series.pick), same median of up
to three clear summer views, same colour stretch. Saved as site/photos/<region>/<year>@2x.jpg;
the 60 m photos stay for small screens. Years already on disk are skipped. site/sharp.json lists
the years that have all three regions; the page uses only those.

    nice -n 19 uv run python -W ignore -m caspian.maps.sharp [year ...]
"""

import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

from caspian.maps.composite import GAMMA, HI, LO, SLOTS, median
from caspian.maps.series import CRS_UTM, QA_BAD, RES, YEARS, left, pick, top

FINE = RES // 2
REGIONS = [r for r in json.load(open("site/data.json"))["regions"] if r["step"] == 1]


def read(href, r):
    tf = from_origin(left + r["x0"] * RES, top - r["y0"] * RES, FINE, FINE)
    with rasterio.open(href) as src, WarpedVRT(src, crs=CRS_UTM, transform=tf, width=r["width"] * 2,
                                               height=r["height"] * 2, resampling=Resampling.nearest, nodata=0) as vrt:
        return vrt.read(1)


def scene(item, r):
    qa = read(item.assets["qa_pixel"].href, r)
    clear = (qa != 0) & ((qa & QA_BAD) == 0)
    out = []
    for name in ("red", "green", "blue"):
        dn = read(item.assets[name].href, r)
        v = (np.clip(dn.astype("f4") * 2.75e-5 - 0.2, 0, 1) * 10000 + 1).astype("u2")
        v[~clear | (dn == 0)] = 0
        out.append(v)
    return np.stack(out)


def overlaps(item, r):
    from rasterio.warp import transform_bounds
    x0, y1 = left + r["x0"] * RES, top - r["y0"] * RES
    w, s, e, n = transform_bounds(CRS_UTM, "EPSG:4326", x0, y1 - r["height"] * RES, x0 + r["width"] * RES, y1)
    b = item.bbox
    return not (b[2] < w or b[0] > e or b[3] < s or b[1] > n)


def build(catalog, year):
    todo = [r for r in REGIONS if not os.path.exists(f"site/photos/{r['id']}/{year}@2x.jpg")]
    if not todo:
        return
    items = pick(catalog, year)
    for r in todo:
        h, w = r["height"] * 2, r["width"] * 2
        slots = np.zeros((3, SLOTS, h, w), "u2")
        used = failed = 0
        with ThreadPoolExecutor(4) as pool:
            for f in [pool.submit(scene, i, r) for i in items if overlaps(i, r)]:
                try:
                    v = f.result()
                except Exception as e:
                    failed += 1
                    print(f"  {year} {r['id']}: scene failed: {str(e)[:80]}", flush=True)
                    continue
                used += 1
                new = v[0] > 0
                for k in range(SLOTS):
                    take = new & (slots[0, k] == 0)
                    slots[:, k][:, take] = v[:, take]
                    new &= ~take
        if failed or not used:
            print(f"  {year} {r['id']}: not written, {failed} scenes failed, {used} read; run again", flush=True)
            continue
        rgb = np.zeros((3, h, w), "u1")
        for b in range(3):
            m = median(slots[b])
            v = np.clip(((m.astype("f4") - 1) / 10000 - LO) / (HI - LO), 0, 1) ** GAMMA
            rgb[b] = np.where(m > 0, (v * 254 + 1).astype("u1"), 0)
        path = f"site/photos/{r['id']}/{year}@2x.jpg"
        with rasterio.open(path + ".part", "w", driver="JPEG", width=w, height=h, count=3, dtype="uint8", QUALITY=82) as dst:
            dst.write(rgb)
        os.replace(path + ".part", path)
        if os.path.exists(path + ".part.aux.xml"):
            os.remove(path + ".part.aux.xml")
        print(f"{year} {r['id']}: {used} scenes, clear {(rgb[0] > 0).mean():.0%}", flush=True)


def main():
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace)
    for year in [int(a) for a in sys.argv[1:]] or list(YEARS):
        build(catalog, year)
    done = [y for y in YEARS if all(os.path.exists(f"site/photos/{r['id']}/{y}@2x.jpg") for r in REGIONS)]
    json.dump({"years": done}, open("site/sharp.json", "w"))


if __name__ == "__main__":
    main()
