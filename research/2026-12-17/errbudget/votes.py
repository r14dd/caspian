"""Rule variants on per-scene data for 1995 and 2026 in the three windows. Run from caspian root."""
import json, collections
import numpy as np
from scipy import ndimage
from caspian.maps.series import RES, PX_KM2, load, sea
from caspian.maps.frames import REGIONS, window
D = "out/research/errbudget"
rng = np.random.default_rng(0)
# altimeter passes
lev = []
for line in open("data/level_raw.txt"):
    p = line.split()
    if len(p) >= 16 and p[2].isdigit() and float(p[14]) < 9000:
        lev.append((np.datetime64(f"{p[2][:4]}-{p[2][4:6]}-{p[2][6:8]}"), float(p[14])))
lt = np.array([x[0] for x in lev]).astype("datetime64[D]").astype(float); lv = np.array([x[1] for x in lev])
level_at = lambda d: float(np.interp(np.datetime64(d).astype("datetime64[D]").astype(float), lt, lv))
MEAN = {1995: -25.89, 2026: -28.48}

w95s, _, _ = load(1995); w26s, _, _ = load(2026)
S95 = sea(w95s)
NEAR = ndimage.distance_transform_edt(S95) <= 10000 / RES
Z = {y: np.load(f"{D}/scenes_{y}.npz", allow_pickle=True) for y in (1995, 2026)}
META = {y: [tuple(m) for m in Z[y]["meta"]] for y in (1995, 2026)}
WN = ("kura", "gizil", "absheron")

def scenes(y, n):
    for i, m in enumerate(META[y]):
        c = Z[y][f"{n}_c_{i}"]
        if c.any():
            yield i, m, Z[y][f"{n}_m_{i}"].astype("f4"), Z[y][f"{n}_f_{i}"], c
CACHE = {}
def get(y, n):
    if (y, n) not in CACHE:
        CACHE[(y, n)] = list(scenes(y, n))
    return CACHE[(y, n)]

def vote(y, n, sel=None, t=0.0, flag=True, ties_water=False, maxrank=3):
    ws = cs = None
    for i, m, mm, f, c in get(y, n):
        if sel is not None:
            if i not in sel: continue
        elif m[5] >= maxrank: continue
        w = c & ((mm > t) | (f if flag else False))
        ws = w.astype("u1") if ws is None else ws + w
        cs = c.astype("u1") if cs is None else cs + c
    return (ws * 2 >= cs) & (cs > 0) if ties_water else ws * 2 > cs, cs

def sea_in(wv, s_ref):
    lab, k = ndimage.label(wv)
    keep = np.unique(lab[s_ref & wv]); keep = keep[keep > 0]
    return np.isin(lab, keep)

def expo(n, w95, w26, s_ref, near):
    return float((sea_in(w95, s_ref) & near & ~w26).sum())

out = {"by_window": {}}
tot = collections.defaultdict(float)
for n in WN:
    r, c = window(REGIONS[n][1], 1)
    s_ref, near = S95[r, c], NEAR[r, c]
    R = {}
    a95, c95 = vote(1995, n); a26, c26 = vote(2026, n)
    R["reproduce_mismatch_px"] = [int((a95 != w95s[r, c]).sum()), int((a26 != w26s[r, c]).sum())]
    R["stored_exposure"] = round(float((s_ref & near & ~w26s[r, c]).sum() * PX_KM2), 1)
    base = expo(n, a95, a26, s_ref, near) * PX_KM2; R["rebuilt_exposure"] = round(base, 1)
    R["ties_px"] = [int(((a95 == 0) & (vote(1995, n, ties_water=True)[0])).sum()), int(((a26 == 0) & vote(2026, n, ties_water=True)[0]).sum())]
    v = {}
    v["ties_water_both"] = expo(n, vote(1995, n, ties_water=True)[0], vote(2026, n, ties_water=True)[0], s_ref, near)
    v["ties_water_95only"] = expo(n, vote(1995, n, ties_water=True)[0], a26, s_ref, near)
    v["ties_water_26only"] = expo(n, a95, vote(2026, n, ties_water=True)[0], s_ref, near)
    v["no_flag_both"] = expo(n, vote(1995, n, flag=False)[0], vote(2026, n, flag=False)[0], s_ref, near)
    v["no_flag_26only"] = expo(n, a95, vote(2026, n, flag=False)[0], s_ref, near)
    for t in (-0.2, -0.1, -0.05, 0.05, 0.1, 0.2):
        v[f"t{t:+.2f}_both"] = expo(n, vote(1995, n, t=t)[0], vote(2026, n, t=t)[0], s_ref, near)
        v[f"t{t:+.2f}_95only"] = expo(n, vote(1995, n, t=t)[0], a26, s_ref, near)
        v[f"t{t:+.2f}_26only"] = expo(n, a95, vote(2026, n, t=t)[0], s_ref, near)
    v["all_scenes_both"] = expo(n, vote(1995, n, maxrank=99)[0], vote(2026, n, maxrank=99)[0], s_ref, near)
    R["variants_delta_km2"] = {k: round(x * PX_KM2 - base, 1) for k, x in v.items()}
    for k, x in v.items(): tot[k] += x * PX_KM2 - base
    tot["base"] += base; tot["stored"] += R["stored_exposure"]
    # scene bootstrap: per tile draw 3 of all available scenes without replacement
    boots = []
    def draw(y):
        bt = collections.defaultdict(list)
        for i, m, *_ in get(y, n): bt[(m[3], m[4])].append(i)
        return {i for g in bt.values() for i in rng.choice(g, min(3, len(g)), replace=False)}
    for b in range(60):
        s95i, s26i = draw(1995), draw(2026)
        boots.append(expo(n, vote(1995, n, sel=s95i)[0], vote(2026, n, sel=s26i)[0], s_ref, near) * PX_KM2)
    R["boot_mean_sd"] = [round(float(np.mean(boots)), 1), round(float(np.std(boots)), 1)]
    out.setdefault("boots", {})[n] = boots
    # dates & levels of the voting scenes in this window
    R["vote_levels"] = {y: [(m[1], m[3] + "/" + m[4], round(level_at(m[1]), 2)) for i, m, *_ in get(y, n) if m[5] < 3] for y in (1995, 2026)}
    # per-scene exposure in the domain, scenes covering >=95% of domain
    dom = s_ref & near
    ps = []
    for i, m, mm, f, cc in get(2026, n):
        cov = (cc & dom).sum() / dom.sum()
        if cov >= .95:
            land = (dom & cc & ~(mm > 0) & ~f).sum() / (dom & cc).sum() * dom.sum() * PX_KM2
            ps.append((m[1], m[2], m[3] + "/" + m[4], round(level_at(m[1]), 3), round(float(land), 1)))
    R["per_scene_2026"] = ps
    out["by_window"][n] = R
    print(n, json.dumps({k: R[k] for k in R if k not in ("per_scene_2026", "vote_levels")}), flush=True)
out["total_deltas_km2"] = {k: round(x, 1) for k, x in tot.items()}
b = np.sum([out["boots"][n] for n in WN], axis=0)
out["boot_total"] = [round(float(b.mean()), 1), round(float(b.std()), 1), round(float(np.percentile(b, 2.5)), 1), round(float(np.percentile(b, 97.5)), 1)]
del out["boots"]
json.dump(out, open(f"{D}/votes.json", "w"), indent=1)
print(json.dumps(out["total_deltas_km2"], indent=0)); print("boot", out["boot_total"])
