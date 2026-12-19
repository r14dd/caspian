import json, glob, numpy as np
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from caspian.maps.series import H, W, TRANSFORM, load, sea
from caspian.maps.frames import REGIONS, window
from scipy import ndimage
S = "out/research/cov/"
w, seen, n = load(1996)
s = sea(w); edge = s & ~ndimage.binary_erosion(s, border_value=1)
print("1996 scenes", n, "edge px", int(edge.sum()))
feats = {}
for f in glob.glob(S + "f_SAR_IMP_1P_*.json"):
    for x in json.load(open(f)).get("features", []): feats[x["id"]] = x
cnt = np.zeros((H, W), "u1"); days = {}
for x in feats.values():
    g = transform_geom("EPSG:4326", "EPSG:32639", x["geometry"])
    m = rasterize([g], out_shape=(H, W), transform=TRANSFORM, dtype="u1")
    d = x["properties"]["datetime"][:10]; days[d] = days.get(d, 0) | m
    print(d, x["properties"]["sat:orbit_state"], x["properties"]["platform"], f"edge {m[edge].mean():.0%}")
for m in days.values(): cnt += (m > 0)
print("edge covered by any day", f"{(cnt[edge] > 0).mean():.1%}", "by 2+ days", f"{(cnt[edge] > 1).mean():.1%}")
for k in ("kura", "absheron", "gizil"):
    sl = window(REGIONS[k][1], 1); e = edge[sl]; print(k, f"{(cnt[sl][e] > 0).mean():.1%}", "median days", np.median(cnt[sl][e]))
