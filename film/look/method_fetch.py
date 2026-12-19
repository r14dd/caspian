"""Raw green, SWIR1 and QA bands of the three Kura scenes the method stills use (1995, path/row 166033),
read through the same warp as research/2026-12-17/kura_fetch.py (60 m grid, Kura window, nearest).
Reads out/kura_scenes/list.json for the file links, writes out/film/look_cache/gs_<id>.npz (uint16 DN).
Run with the repo's root environment (rasterio):  nice -n 19 .venv/bin/python film/look/method_fetch.py"""
import json
import os
import sys

import numpy as np
import planetary_computer
import rasterio
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
sys.path.insert(0, f"{ROOT}/src")
from caspian.maps.frames import REGIONS, window  # noqa: E402
from caspian.maps.series import CRS_UTM, RES, TRANSFORM  # noqa: E402

CACHE = f"{ROOT}/out/film/look_cache"
IDS = ["LT05_L2SP_166033_19950625_02_T1", "LT05_L2SP_166033_19950727_02_T1", "LT05_L2SP_166033_19950828_02_T1"]
ROWS, COLS = window(REGIONS["kura"][1], 1)
HH, WW = ROWS.stop - ROWS.start, COLS.stop - COLS.start
WIN_T = from_origin(TRANSFORM.c + COLS.start * RES, TRANSFORM.f - ROWS.start * RES, RES, RES)


def read(href):
    with rasterio.open(planetary_computer.sign(href)) as src, WarpedVRT(
            src, crs=CRS_UTM, transform=WIN_T, width=WW, height=HH,
            resampling=Resampling.nearest, nodata=0) as vrt:
        return vrt.read(1)


def main():
    os.makedirs(CACHE, exist_ok=True)
    recs = {r["id"]: r for r in json.load(open(f"{ROOT}/out/kura_scenes/list.json"))}
    for i in IDS:
        path = f"{CACHE}/gs_{i}.npz"
        if os.path.exists(path):
            continue
        h = recs[i]["hrefs"]
        np.savez_compressed(path, qa=read(h["qa_pixel"]), green=read(h["green"]), swir=read(h["swir16"]))
        print("wrote", path, flush=True)


if __name__ == "__main__":
    main()
