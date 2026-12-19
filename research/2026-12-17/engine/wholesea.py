# Cost of the CURRENT recipe (<=3 clearest summer scenes per path/row, 60 m read) for the whole sea.
import time, os, random, collections
import planetary_computer, rasterio
from pystac_client import Client
BB=(46.5,36.5,55.0,47.2)
cat=Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",modifier=planetary_computer.sign_inplace)
random.seed(1)
for y in (1995,2010,2026):
    t=time.time()
    it=cat.search(collections=["landsat-c2-l2"],bbox=BB,datetime=f"{y}-06-01/{y}-09-30",query={"eo:cloud_cover":{"lt":40}}).item_collection()
    g=collections.defaultdict(list)
    for i in it:
        if "swir16" in i.assets and "green" in i.assets: g[(i.properties["landsat:wrs_path"],i.properties["landsat:wrs_row"])].append(i)
    ch=[]
    for v in g.values():
        v.sort(key=lambda i:(i.properties["platform"]=="landsat-7",i.properties["eo:cloud_cover"])); ch+=v[:3]
    print(y,"scenes found",len(it),"path/rows",len(g),"picked",len(ch),f"query {time.time()-t:.0f}s",flush=True)
    for i in random.sample(ch,3):
        t=time.time(); n=0
        for b in ("green","swir16","qa_pixel"):
            with rasterio.open(i.assets[b].href) as s: n+=s.read(1,out_shape=(s.height//2,s.width//2)).size; ov=s.overviews(1)
        print("  ",i.id,f"{time.time()-t:.1f}s one thread, 60 m, {n/1e6:.0f} Mpx, overviews {ov}",flush=True)
