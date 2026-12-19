"""Second opinion on the water map: an independent deep-learning model reads the same picture.

OmniWaterMask (MIT licence, pretrained, not trained by me) is run on the 2026 composite
(blue, green, red, near-infrared reflectance, out/refl/2026.npy) for the three close-up
windows. Its water / not-water answer per 60 m pixel is saved as site/second/<region>_2026.png
(white = water); the page compares it with my own map pixel by pixel.

The model's OpenStreetMap helper layers are switched off, so its answer comes from the
picture alone. Its documentation gives a working range of 0.2 to 50 m per pixel; it is fed
60 m pixels here, just outside that range.

Needs its own environment (torch 2.2.2 is the last build for Intel Macs and wants numpy 1.x):
    uv venv --python 3.12 <dir> && VIRTUAL_ENV=<dir> uv pip install --only-binary :all: omniwatermask "numpy<2"
    nice -n 19 <dir>/bin/python -W ignore ml/second.py
About 80 seconds per window on four CPU threads.
"""

import json
import os
from pathlib import Path

import numpy as np
import rasterio
import torch
from omniwatermask import make_water_mask
from rasterio.crs import CRS
from rasterio.transform import from_origin
from rasterio.warp import transform_bounds

ROOT = Path(__file__).resolve().parent.parent
YEAR = 2026
RES = 60
BBOX = (48.60, 38.45, 50.70, 41.85)   # same frame as series.py
CRS_UTM = CRS.from_epsg(32639)
torch.set_num_threads(4)

left, _, _, top = transform_bounds("EPSG:4326", CRS_UTM, *BBOX)
work = ROOT / "out/second"
os.makedirs(work, exist_ok=True)
os.makedirs(ROOT / "site/second", exist_ok=True)
refl = np.load(ROOT / f"out/refl/{YEAR}.npy", mmap_mode="r")

for r in json.load(open(ROOT / "site/data.json"))["regions"]:
    if r["step"] != 1:
        continue   # the whole-coast picture is a 4x reduction; not run
    x0, y0, w, h = r["x0"], r["y0"], r["width"], r["height"]
    tif = work / f"{r['id']}_{YEAR}.tif"
    with rasterio.open(tif, "w", driver="GTiff", width=w, height=h, count=4, dtype="uint16", crs=CRS_UTM,
                       transform=from_origin(left + x0 * RES, top - y0 * RES, RES, RES), nodata=0) as d:
        d.write(np.asarray(refl[:, y0:y0 + h, x0:x0 + w]))
    out = make_water_mask(scene_paths=[tif], band_order=[3, 2, 1, 4], output_dir=work, cache_dir=work / "cache",
                          mosaic_device="cpu", inference_device="cpu",
                          use_osm_water=False, use_osm_building=False, use_osm_roads=False)
    with rasterio.open(out[0]) as d:
        m = d.read(1)
    with rasterio.open(ROOT / f"site/second/{r['id']}_{YEAR}.png", "w", driver="PNG", width=w, height=h, count=1, dtype="uint8") as d:
        d.write((m > 0).astype("u1") * 255, 1)
    print(r["id"], "model water px", int((m > 0).sum()), flush=True)

json.dump({"year": YEAR, "regions": [r["id"] for r in json.load(open(ROOT / "site/data.json"))["regions"] if r["step"] == 1],
           "model": "OmniWaterMask 0.3.0"}, open(ROOT / "site/second.json", "w"))
