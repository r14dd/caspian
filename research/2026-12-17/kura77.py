import sys, io, contextlib, numpy as np, rasterio, planetary_computer
sys.path[:0]=[".","research/2026-12-17"]
import importlib.util
src=open("research/2026-12-17/mss_align.py").read().split('cat = Client.open')[0]
ns={}; exec(compile(src,"a","exec"),ns)
from pystac_client import Client
c=Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
g=lambda col,i: next(c.search(collections=[col],ids=[i]).items())
ref=ns["read"](g("landsat-c2-l2","LT04_L2SP_166032_19890702_02_T1"),"nir08")
m=ns["read"](g("landsat-c2-l1","LM02_L1TP_179032_19770610_02_T2"),"nir09")
d=ns["shifts"](ref,np.roll(m,(3,-2),(0,1)))   # 3 px down = 180 m south, 2 px left = 120 m west
print("planted 120 m west, 180 m south; measured east,north:",np.median(d,0).round(1),"blocks",len(d))
from caspian.checks.bridge import grid
from caspian.maps.frames import REGIONS
from caspian.maps.series import CRS_UTM, sea
from caspian.checks.validate import project_maps
from rasterio.vrt import WarpedVRT
from rasterio.enums import Resampling
rows,cols,t,h,w=grid("kura"); H,W=h//2,w//2
from rasterio.transform import from_origin
T=from_origin(t.c,t.f,60,60)
def rd(i,b):
    with rasterio.open(planetary_computer.sign(i.assets[b].href)) as s, WarpedVRT(s,crs=CRS_UTM,transform=T,width=W,height=H,resampling=Resampling.bilinear,nodata=0) as v: return v.read(1).astype("f4")
its=sorted(c.search(collections=["landsat-c2-l1"],bbox=REGIONS["kura"][1],datetime="1977-05-01/1977-10-15",query={"eo:cloud_cover":{"lt":15}}).items(),key=lambda i:(i.properties["landsat:correction"]!="L1TP",i.properties["eo:cloud_cover"]))
for i in its[:14]: print(i.id,i.properties["eo:cloud_cover"])
best=None
for i in its[:8]:
    a=rd(i,"nir09"); f=(a>0).mean(); print("  covers Kura",i.id,f"{f:.0%}")
    if best is None or f>best[1]+.02: best=(a,f,i.id)
    if f>.99: break
a,f,name=best
x=np.clip((a-np.percentile(a[a>0],1))/(np.percentile(a[a>0],98)-np.percentile(a[a>0],1)),0,1)*255
maps,_=project_maps({1995,2026}); out=np.repeat(x.astype("u1")[None],3,0).copy()
from scipy import ndimage
for y,col in((1995,(60,140,255)),(2026,(255,225,77))):
    s=sea(maps[y])[rows,cols]; e=s&~ndimage.binary_erosion(s,border_value=1); out[:,e]=np.array(col)[:,None]
with rasterio.open("out/kura_1977.png","w",driver="PNG",width=W,height=H,count=3,dtype="uint8") as q: q.write(out)
print("picture from",name)
