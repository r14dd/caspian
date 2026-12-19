"""Per path/row: share of the coast box each footprint covers (one recent item each, metadata only),
weighted by scene counts per sensor family -> download estimate. Plus COG block shape of one asset."""
import collections, json
import planetary_computer, rasterio
from pystac_client import Client
import numpy as np
from rasterio.features import rasterize
from rasterio.warp import transform_bounds, transform_geom
from rasterio.transform import from_origin
D = "out/research/engine"
BB = (48.60, 38.45, 50.70, 41.85)
l, b, r, t = transform_bounds("EPSG:4326", "EPSG:32639", *BB); R = 500
GW, GH = int((r - l) // R), int((t - b) // R); GT = from_origin(l, t, R, R)
cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace)
fp = {}
for it in cat.search(collections=["landsat-c2-l2"], bbox=BB, datetime="2020-01-01/2020-12-31").items():
    k = (it.properties["landsat:wrs_path"], it.properties["landsat:wrs_row"])
    if k not in fp: fp[k] = float(rasterize([transform_geom("EPSG:4326", "EPSG:32639", it.geometry)], out_shape=(GH, GW), transform=GT).mean())
it0 = it
with rasterio.open(it0.assets["green"].href) as s:
    print("block", s.block_shapes, s.crs, s.res)
cnt = collections.Counter()
for l in open(f"{D}/items_coast_landsat-c2-l2.jsonl"):
    d = json.loads(l)
    if d.get("eo:cloud_cover", 101) >= 80: continue
    fam = "oli" if d["platform"] in ("landsat-8", "landsat-9") else "tm"
    cnt[(d["landsat:wrs_path"], d["landsat:wrs_row"], fam)] += 1
cov = {f"{p}/{r}": round(v, 3) for (p, r), v in sorted(fp.items())}
print(cov)
tot = {f: sum(n * fp.get((p, r), 0) for (p, r, ff), n in cnt.items() if ff == f) for f in ("tm", "oli")}
print("coverage-weighted scene units (cc<80):", {k: round(v) for k, v in tot.items()}, "missing pathrows", {(p, r) for (p, r, f) in cnt if (p, r) not in fp})
json.dump({"coverage": cov, "units": tot}, open(f"{D}/cover.json", "w"))
