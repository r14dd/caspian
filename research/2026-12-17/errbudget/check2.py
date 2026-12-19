"""Absheron 1995 tie block: what other evidence says; and same-level pair disagreement in a true near-shore band."""
import json, numpy as np
from scipy import ndimage
from caspian.maps.series import RES, PX_KM2, load, sea
from caspian.maps.frames import REGIONS, window
from caspian.checks.validate import project_maps
D = "out/research/errbudget"
proj, seen = project_maps({1994, 1995, 1996, 2025, 2026, 2016, 2017, 2019, 2020})
S95 = sea(proj[1995])
band = (ndimage.distance_transform_edt(S95) <= 10000 / RES) & (ndimage.distance_transform_edt(~S95) <= 10000 / RES)
out = {}
for a, c in ((2025, 2026), (2016, 2017), (2019, 2020)):
    m = band & seen[a] & seen[c]
    out[f"{a}-{c}"] = [round(float((m & ~proj[a] & proj[c]).sum() * PX_KM2), 1), round(float((m & proj[a] & ~proj[c]).sum() * PX_KM2), 1)]
out["reverse_land95_water26_band"] = round(float((band & ~S95 & proj[2026]).sum() * PX_KM2), 1)
Z = np.load(f"{D}/scenes_1995.npz", allow_pickle=True)
r, c = window(REGIONS["absheron"][1], 1)
ws = cs = None; wa = ca = None
for i, m in enumerate(Z["meta"]):
    cc = Z[f"absheron_c_{i}"]
    if not cc.any(): continue
    w = cc & ((Z[f"absheron_m_{i}"].astype("f4") > 0) | Z[f"absheron_f_{i}"])
    wa = w.astype("u1") if wa is None else wa + w; ca = cc.astype("u1") if ca is None else ca + cc
    if int(m[5]) < 3:
        ws = w.astype("u1") if ws is None else ws + w; cs = cc.astype("u1") if cs is None else cs + cc
tie = (ws * 2 == cs) & (cs > 0)
dom = tie & ~proj[2026][r, c]
k = lambda x: round(float(x.sum() * PX_KM2), 1)
out["tie_land2026_km2"] = k(dom)
out["allscenes_votes_water"] = k(dom & (wa * 2 > ca)); out["allscenes_tie"] = k(dom & (wa * 2 == ca)); out["allscenes_land"] = k(dom & (wa * 2 < ca))
out["allscenes_nvotes_median"] = int(np.median(ca[dom]))
for y in (1994, 1996):
    out[f"water_in_{y}"] = k(dom & proj[y][r, c]); out[f"sea_in_{y}"] = k(dom & sea(proj[y])[r, c])
refl = np.load("out/refl/1995.npy", mmap_mode="r")
g = (np.asarray(refl[1, r, c]).astype("f4") - 1) / 1e4; n = (np.asarray(refl[3, r, c]).astype("f4") - 1) / 1e4
ndwi = (g - n) / np.maximum(g + n, 1e-6)
out["ndwi1995_median_on_ties"] = round(float(np.median(ndwi[dom])), 3)
out["ndwi1995_share_gt0_on_ties"] = round(float((ndwi[dom] > 0).mean()), 2)
out["nir1995_median_ties_vs_sea_vs_land"] = [round(float(np.median(n[dom])), 3), round(float(np.median(n[S95[r, c] & ~tie])), 3), round(float(np.median(n[~proj[1995][r, c] & ~tie])), 3)]
yy, xx = np.nonzero(dom)
from caspian.maps.series import TRANSFORM
from rasterio.transform import xy
from rasterio.warp import transform as tr
X, Y = xy(TRANSFORM, int(np.median(yy)) + r.start, int(np.median(xx)) + c.start)
lon, lat = tr("EPSG:32639", "EPSG:4326", [X], [Y]); out["tie_median_lonlat"] = [round(lon[0], 3), round(lat[0], 3)]
json.dump(out, open(f"{D}/check2.json", "w"), indent=1); print(json.dumps(out, indent=1))
