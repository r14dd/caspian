"""Per-scene MNDWI / QA for 1995 and 2026 in the three close-up windows (60 m) and Kura at 30 m.
Run from caspian repo root; writes to out/research only."""
import sys, time, os
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
import numpy as np, planetary_computer, rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from caspian.maps.series import BBOX, CRS_UTM, TRANSFORM, W, H, QA_BAD
from caspian.maps.frames import REGIONS, window

OUT = "out/research/errbudget"
year = int(sys.argv[1])
WINS = {k: window(REGIONS[k][1], 1) for k in ("kura", "gizil", "absheron")}
left, top = TRANSFORM.c, TRANSFORM.f
k = WINS["kura"]; T30 = from_origin(left + k[1].start * 60, top - k[0].start * 60, 30, 30)
K30 = ((k[0].stop - k[0].start) * 2, (k[1].stop - k[1].start) * 2)

def rd(href, which):
    for a in range(3):
        try:
            with rasterio.Env(GDAL_HTTP_MAX_RETRY="3"), rasterio.open(href) as src:
                out = {}
                with WarpedVRT(src, crs=CRS_UTM, transform=TRANSFORM, width=W, height=H, resampling=Resampling.nearest, nodata=0) as vrt:
                    for n, (r, c) in WINS.items():
                        out[n] = vrt.read(1, window=Window(c.start, r.start, c.stop - c.start, r.stop - r.start))
                if which:
                    with WarpedVRT(src, crs=CRS_UTM, transform=T30, width=K30[1], height=K30[0], resampling=Resampling.nearest, nodata=0) as vrt:
                        out["kura30"] = vrt.read(1)
                return out
        except Exception as e:
            last = e; time.sleep(3)
    raise last

def scene(item):
    qa = rd(item.assets["qa_pixel"].href, True)
    g = rd(item.assets["green"].href, True)
    s = rd(item.assets["swir16"].href, True)
    res = {}
    for n in qa:
        q, gg, ss = qa[n], g[n].astype("f4"), s[n].astype("f4")
        clear = (q != 0) & ((q & QA_BAD) == 0) & (gg > 0) & (ss > 0)
        gr, sr = gg * 2.75e-5 - 0.2, ss * 2.75e-5 - 0.2
        m = ((gr - sr) / np.maximum(gr + sr, 1e-6)).astype("f2")
        res[n] = (m, (q & 128) != 0, clear)
    return res

cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace)
items = cat.search(collections=["landsat-c2-l2"], bbox=BBOX, datetime=f"{year}-06-01/{year}-09-30",
                   query={"eo:cloud_cover": {"lt": 40}}).item_collection()
tiles = defaultdict(list)
for i in items:
    if "swir16" in i.assets and "green" in i.assets:
        tiles[(i.properties["landsat:wrs_path"], i.properties["landsat:wrs_row"])].append(i)
allitems, rank = [], {}
for t, group in tiles.items():
    group.sort(key=lambda i: (i.properties["platform"] == "landsat-7", i.properties["eo:cloud_cover"]))
    for r, i in enumerate(group):
        allitems.append(i); rank[i.id] = (t, r)
# only scenes touching a window matter: test on qa read result (cheap filter by bbox first)
def hit(a, b): return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]
keep = [i for i in allitems if any(hit(i.bbox, REGIONS[n][1]) for n in WINS)]
print(year, len(allitems), "items,", len(keep), "touch windows", flush=True)
data, meta = {}, []
t0 = time.time()
with ThreadPoolExecutor(4) as pool:
    futs = {i.id: pool.submit(scene, i) for i in keep}
    for i in keep:
        try:
            r = futs[i.id].result()
        except Exception as e:
            print("fail", i.id, e, flush=True); continue
        idx = len(meta)
        meta.append((i.id, i.properties["datetime"][:10], i.properties["platform"], rank[i.id][0][0], rank[i.id][0][1],
                     rank[i.id][1], i.properties["eo:cloud_cover"]))
        for n, (m, f, c) in r.items():
            data[f"{n}_m_{idx}"], data[f"{n}_f_{idx}"], data[f"{n}_c_{idx}"] = m, f, c
        print(idx, meta[-1], "%.0fs" % (time.time() - t0), flush=True)
np.savez_compressed(f"{OUT}/scenes_{year}.npz", meta=np.array(meta, dtype=object), **data)
print("done", time.time() - t0)
