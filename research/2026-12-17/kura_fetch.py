"""Every Landsat Collection 2 Level 2 image of the Kura window, 1993-2026, under 80% cloud:
one small packed file per image in out/kura_scenes/ (index, flag, clear, snow bits).

Same grid as the yearly masks (series.py, UTM 39N, 60 m, Kura window of frames.py), same
water rule as whole.py (MNDWI > 0 or the USGS water flag; index > 0 at green >= BRIGHT is
missed cloud and counts as not seen). Windowed ranged reads only, 4 threads. Resumable:
finished images are skipped, broken ones go to out/kura_scenes/failed.txt and the run
goes on.

Run from the repo root: nice -n 19 uv run --frozen python -W ignore research/2026-12-17/kura_fetch.py
"""

import json
import os
import shutil
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import BRIGHT, CRS_UTM, QA_BAD, RES, TRANSFORM

OUT = "out/kura_scenes"
BBOX = REGIONS["kura"][1]
THREADS = 4
MIN_FREE_GB = 100
ROWS, COLS = window(BBOX, 1)
R0, C0 = ROWS.start, COLS.start
HH, WW = ROWS.stop - R0, COLS.stop - C0
WIN_T = from_origin(TRANSFORM.c + C0 * RES, TRANSFORM.f - R0 * RES, RES, RES)
BANDS = ("qa_pixel", "green", "swir16")


def read(href):
    err = None
    for attempt in range(3):
        try:
            # signed here, not when the list was made: the links expire within the hour
            with rasterio.open(planetary_computer.sign(href)) as src, WarpedVRT(
                    src, crs=CRS_UTM, transform=WIN_T, width=WW, height=HH,
                    resampling=Resampling.nearest, nodata=0) as vrt:
                return vrt.read(1)
        except Exception as e:
            err = e
            time.sleep(3 * 2 ** attempt)
    raise RuntimeError(f"unreadable after 3 tries: {err}")


def scene(rec):
    path = f"{OUT}/{rec['id']}.npz"
    if os.path.exists(path):
        return 0
    qa, g, s = (read(rec["hrefs"][b]) for b in BANDS)
    clear = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (s > 0)
    g, s = g.astype("f4") * 2.75e-5 - 0.2, s.astype("f4") * 2.75e-5 - 0.2
    flag = clear & ((qa & 128) != 0)
    index = clear & ((g - s) / np.maximum(g + s, 1e-6) > 0)
    cloud = index & (g >= BRIGHT)
    snow = clear & ((qa & 32) != 0)
    clear, index, flag = clear & ~cloud, index & ~cloud, flag & ~cloud
    tmp = f"{path}.tmp.npz"
    np.savez_compressed(tmp, index=np.packbits(index), flag=np.packbits(flag), clear=np.packbits(clear),
                        snow=np.packbits(snow), time=rec["time"], cloud=rec["cloud"], platform=rec["platform"])
    os.replace(tmp, path)
    return 1


def listing():
    path = f"{OUT}/list.json"
    if os.path.exists(path):
        return json.load(open(path))
    cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    recs = []
    for y in range(1993, 2027):
        for attempt in range(4):
            try:
                items = list(cat.search(collections=["landsat-c2-l2"], bbox=BBOX, datetime=f"{y}-01-01/{y}-12-31",
                                        query={"eo:cloud_cover": {"lt": 80}}, limit=500).items())
                break
            except Exception as e:
                print(f"{y}: list failed: {e}", flush=True)
                time.sleep(20 * (attempt + 1))
        else:
            sys.exit(f"{y}: could not list")
        for i in items:
            if all(b in i.assets for b in BANDS):
                recs.append({"id": i.id, "time": i.datetime.isoformat(), "cloud": i.properties["eo:cloud_cover"],
                             "platform": i.properties["platform"],
                             "pathrow": f"{i.properties['landsat:wrs_path']}{i.properties['landsat:wrs_row']}",
                             "hrefs": {b: i.assets[b].href for b in BANDS}})
        print(f"{y}: {len(items)} listed", flush=True)
    recs.sort(key=lambda r: r["time"])
    json.dump(recs, open(path, "w"))
    return recs


def main():
    os.makedirs(OUT, exist_ok=True)
    recs = listing()
    todo = [r for r in recs if not os.path.exists(f"{OUT}/{r['id']}.npz")]
    if len(sys.argv) > 1:
        todo = todo[: int(sys.argv[1])]
    print(f"{len(recs)} listed, {len(todo)} to read, window {HH} x {WW}", flush=True)
    failed, t0 = [], time.time()
    with ThreadPoolExecutor(THREADS) as pool:
        jobs = []
        for r in todo:
            jobs.append((r, pool.submit(scene, r)))
        for n, (r, j) in enumerate(jobs, 1):
            if shutil.disk_usage(".").free < MIN_FREE_GB * 1e9:
                pool.shutdown(cancel_futures=True)
                sys.exit(f"stopped: under {MIN_FREE_GB} GB free")
            try:
                j.result()
            except Exception as e:
                failed.append(r["id"])
                print(f"  {r['id']} failed: {e}", flush=True)
            if n % 50 == 0:
                print(f"{n}/{len(todo)} done, {len(failed)} failed, {(time.time() - t0) / 60:.1f} min", flush=True)
    with open(f"{OUT}/failed.txt", "w") as f:
        f.writelines(f"{i}\n" for i in failed)
    print(f"finished, {len(failed)} failed, {(time.time() - t0) / 60:.1f} min", flush=True)


if __name__ == "__main__":
    main()
