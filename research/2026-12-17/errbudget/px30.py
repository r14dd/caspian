"""Kura at 30 m vs 60 m (same scenes), and where the Absheron 1995 vote ties sit. Run from caspian root."""
import json, numpy as np
from scipy import ndimage
from caspian.maps.series import RES, PX_KM2, load, sea
from caspian.maps.frames import REGIONS, window
D = "out/research/errbudget"
w95s, _, _ = load(1995); w26s, _, _ = load(2026)
S95 = sea(w95s); NEAR = ndimage.distance_transform_edt(S95) <= 10000 / RES
Z = {y: np.load(f"{D}/scenes_{y}.npz", allow_pickle=True) for y in (1995, 2026)}
def vote(y, n, ties_water=False, t=0.0):
    ws = cs = None
    for i, m in enumerate(Z[y]["meta"]):
        if int(m[5]) >= 3: continue
        c = Z[y][f"{n}_c_{i}"]
        if not c.any(): continue
        w = c & ((Z[y][f"{n}_m_{i}"].astype("f4") > t) | Z[y][f"{n}_f_{i}"])
        ws = w.astype("u1") if ws is None else ws + w
        cs = c.astype("u1") if cs is None else cs + c
    return ((ws * 2 >= cs) & (cs > 0)) if ties_water else ws * 2 > cs, ws, cs
def sea_in(wv, s_ref):
    lab, _ = ndimage.label(wv); keep = np.unique(lab[s_ref & wv]); keep = keep[keep > 0]
    return np.isin(lab, keep)
out = {}
r, c = window(REGIONS["kura"][1], 1)
up = lambda a: np.repeat(np.repeat(a, 2, 0), 2, 1)
s_ref30, near30 = up(S95[r, c]), up(NEAR[r, c])
for tw in (False, True):
    a95 = vote(1995, "kura30", tw)[0]; a26 = vote(2026, "kura30", tw)[0]
    sh = tuple(min(x, y) for x, y in zip(a95.shape, s_ref30.shape))
    a95, a26, sr, nr = a95[:sh[0], :sh[1]], a26[:sh[0], :sh[1]], s_ref30[:sh[0], :sh[1]], near30[:sh[0], :sh[1]]
    e30 = float((sea_in(a95, sr) & nr & ~a26).sum() * 0.0009)
    out[f"kura_30m_ties_water_{tw}"] = round(e30, 1)
    # 30 m data subsampled to 60 m (every other pixel) as a same-pipeline control
    b95, b26 = a95[::2, ::2], a26[::2, ::2]
    out[f"kura_30m_sub60_ties_water_{tw}"] = round(float((sea_in(b95, sr[::2, ::2]) & nr[::2, ::2] & ~b26).sum() * PX_KM2), 1)
    # 30 m votes aggregated to 60 m by 2x2 majority (area-weighted alternative)
out["kura_60m_stored"] = round(float((S95[r, c] & NEAR[r, c] & ~w26s[r, c]).sum() * PX_KM2), 1)
# edge lengths at 30 m and 60 m in kura domain
# ties in absheron 1995
r, c = window(REGIONS["absheron"][1], 1)
w, ws, cs = vote(1995, "absheron")
tie = (ws * 2 == cs) & (cs > 0)
s_ref = S95[r, c]
d_land = ndimage.distance_transform_edt(~s_ref) * RES  # distance from sea for non-sea pixels
d_sea = ndimage.distance_transform_edt(s_ref) * RES
out["abs_tie_km2"] = round(float(tie.sum() * PX_KM2), 1)
out["abs_tie_votes_hist"] = {int(k): int(v) for k, v in zip(*np.unique(cs[tie], return_counts=True))}
out["abs_tie_in_land_dist_m_pct"] = [round(float(np.percentile(d_land[tie & ~s_ref], p))) for p in (10, 50, 90)]
out["abs_tie_inside_near_domain_km2"] = round(float((tie & NEAR[r, c]).sum() * PX_KM2), 1)
out["abs_tie_land2026_km2"] = round(float((tie & NEAR[r, c] & ~w26s[r, c]).sum() * PX_KM2), 1)
# which scenes vote water at ties
ids = [i for i, m in enumerate(Z[1995]["meta"]) if int(m[5]) < 3 and Z[1995][f"absheron_c_{i}"].any()]
out["abs_tie_scene_water_share"] = {str(Z[1995]["meta"][i][1]) + "_" + str(Z[1995]["meta"][i][3]) + str(Z[1995]["meta"][i][4]):
    round(float(((Z[1995][f"absheron_m_{i}"].astype("f4") > 0) | Z[1995][f"absheron_f_{i}"])[tie & Z[1995][f"absheron_c_{i}"]].mean()), 2) for i in ids}
yy, xx = np.nonzero(tie)
out["abs_tie_bbox_px"] = [int(yy.min()), int(yy.max()), int(xx.min()), int(xx.max())]
out["abs_tie_median_rc"] = [int(np.median(yy)), int(np.median(xx))]
json.dump(out, open(f"{D}/px30.json", "w"), indent=1); print(json.dumps(out, indent=1))
