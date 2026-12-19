"""Time reading green, swir16, qa_pixel at 30 m over the coast box for one L5, L7, L8/9 scene.
Bytes fetched are summed from GDAL's /vsicurl range-request debug lines. Usage: timing.py [kura]"""
import json, logging, re, sys, time, urllib.request
import numpy as np, planetary_computer, rasterio
from pystac_client import Client
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
OUT = "out/research/engine"
KURA = len(sys.argv) > 1
BBOX = (49.0, 39.0, 49.6, 39.6) if KURA else (48.60, 38.45, 50.70, 41.85)
RES, CRS_UTM = 30, CRS.from_epsg(32639)
l, b, r, t = transform_bounds("EPSG:4326", CRS_UTM, *BBOX)
W, H = int((r - l) // RES), int((t - b) // RES)
TR = from_origin(l, t, RES, RES)
got = []
class Grab(logging.Handler):
    def emit(self, rec):
        m = re.search(r"Downloading (\d+)-(\d+)", rec.getMessage())
        if m: got.append(int(m.group(2)) - int(m.group(1)) + 1)
lg = logging.getLogger("rasterio"); lg.setLevel(logging.DEBUG); lg.addHandler(Grab())
cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace)
import os
picks = {"landsat-5": ("2009-07-01/2009-08-31"), "landsat-7": ("2002-07-01/2002-08-31"), "landsat-8": ("2020-07-01/2020-08-31")}
rows = []
if os.environ.get("ONLY"): picks = {k: v for k, v in picks.items() if k == os.environ["ONLY"]}
for plat, dt in picks.items():
    its = [i for i in cat.search(collections=["landsat-c2-l2"], bbox=BBOX, datetime=dt,
           query={"eo:cloud_cover": {"lt": 10}, "platform": {"eq": plat}, **({"landsat:wrs_path": {"eq": os.environ["PATH_"]}} if os.environ.get("PATH_") else {})}).items()]
    its.sort(key=lambda i: i.properties["eo:cloud_cover"]); it = its[0]
    size = {}
    for a in ("green", "swir16", "qa_pixel"):
        req = urllib.request.Request(it.assets[a].href, method="HEAD")
        size[a] = int(urllib.request.urlopen(req, timeout=30).headers["Content-Length"])
    row = {"id": it.id, "full_file_mb": {a: round(v / 1e6, 1) for a, v in size.items()}, "bands": {}}
    arrs = {}
    with rasterio.Env(CPL_DEBUG=True, GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_CACHEMAX=256):
        for a in ("qa_pixel", "green", "swir16"):
            got.clear(); t0 = time.time()
            with rasterio.open(it.assets[a].href) as src, WarpedVRT(src, crs=CRS_UTM, transform=TR, width=W,
                    height=H, resampling=Resampling.nearest, nodata=0) as vrt:
                arrs[a] = vrt.read(1)
            dt_ = time.time() - t0
            row["bands"][a] = {"s": round(dt_, 1), "mb": round(sum(got) / 1e6, 1),
                               "mb_s": round(sum(got) / 1e6 / max(dt_, 1e-3), 1)}
            print(plat, a, row["bands"][a], flush=True)
    t0 = time.time()
    qa, g, s = arrs["qa_pixel"], arrs["green"].astype("f4"), arrs["swir16"].astype("f4")
    clear = (qa != 0) & ((qa & 0b11111) == 0) & (g > 0) & (s > 0)
    g, s = g * 2.75e-5 - 0.2, s * 2.75e-5 - 0.2
    wet = clear & (((g - s) / np.maximum(g + s, 1e-6) > 0) | ((qa & 128) != 0))
    row["mask_s"] = round(time.time() - t0, 2)
    row["grid"] = [H, W]; row["valid_frac"] = round(float((qa != 0).mean()), 3)
    row["clear_frac"] = round(float(clear.mean()), 3)
    rows.append(row)
    json.dump(rows, open(f"{OUT}/timing{'_kura' if KURA else ''}{os.environ.get('ONLY','')}.json", "w"), indent=1)
print(json.dumps(rows, indent=1))
