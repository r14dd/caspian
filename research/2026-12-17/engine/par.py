"""Four scenes, 3 bands each, read concurrently with 4 threads at 30 m over the coast box: wall time and bytes."""
import json, logging, re, time
from concurrent.futures import ThreadPoolExecutor
import planetary_computer, rasterio
from pystac_client import Client
from rasterio.crs import CRS
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds
BBOX = (48.60, 38.45, 50.70, 41.85); RES = 30; CRS_UTM = CRS.from_epsg(32639)
l, b, r, t = transform_bounds("EPSG:4326", CRS_UTM, *BBOX)
W, H = int((r - l) // RES), int((t - b) // RES); TR = from_origin(l, t, RES, RES)
got = []
class Grab(logging.Handler):
    def emit(self, rec):
        m = re.search(r"Downloading (\d+)-(\d+)", rec.getMessage())
        if m: got.append(int(m.group(2)) - int(m.group(1)) + 1)
lg = logging.getLogger("rasterio"); lg.setLevel(logging.DEBUG); lg.addHandler(Grab())
cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1", modifier=planetary_computer.sign_inplace)
its = list(cat.search(collections=["landsat-c2-l2"], bbox=BBOX, datetime="2023-06-01/2023-09-30",
           query={"eo:cloud_cover": {"lt": 10}}).items())
its = [i for i in its if (i.properties["landsat:wrs_path"], i.properties["landsat:wrs_row"]) in
       {("166", "032"), ("166", "033"), ("167", "032"), ("167", "033"), ("166", "034")}][:4]
def rd(href):
    with rasterio.open(href) as src, WarpedVRT(src, crs=CRS_UTM, transform=TR, width=W, height=H,
                                              resampling=Resampling.nearest, nodata=0) as vrt:
        a = vrt.read(1)
    return float((a != 0).mean())
jobs = [i.assets[a].href for i in its for a in ("qa_pixel", "green", "swir16")]
with rasterio.Env(CPL_DEBUG=True, GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", GDAL_CACHEMAX=256):
    t0 = time.time()
    with ThreadPoolExecutor(4) as p:
        cov = list(p.map(rd, jobs))
    dt = time.time() - t0
res = {"ids": [i.id for i in its], "wall_s": round(dt, 1), "mb": round(sum(got) / 1e6, 1),
       "mb_s": round(sum(got) / 1e6 / dt, 2), "coverage": [round(c, 3) for c in cov[::3]]}
print(res)
json.dump(res, open("out/research/engine/par.json", "w"))
