"""Short-range shoreline forecast: where does the waterline go if the sea falls a bit further?

Judged by hindcast. From an origin year, using only data up to that year,
predict which of that year's sea pixels are dry in a later year with a lower
sea, and score it against what was seen. Candidates:
  0  no change (the origin-year map)
  1  uniform retreat: peel the shoreline evenly until the area matches the
     area-per-metre relation fitted on years up to the origin
  2  local slope: each stretch of coast keeps retreating at the distance per
     metre of fall it showed since earlier, higher-sea years
  3  gradient boosting on position-free features (distances, local retreat
     rate, embayment, fall), trained on earlier (origin, target) pairs only
plus area-matched variants, ablations and observed-area diagnostics.

Scored only on pixels that are open sea at the origin and within NEAR_KM of
the 1995 shoreline, with a spatial block bootstrap. The pass bar is fixed in
the constants below. Only if a candidate passes is the public future view
(site/future.json and site/future/) rewritten by the test runs; `python -m caspian.future.forecast future`
writes it regardless of the verdict (see LIMITS.md, 2026-12-16).
"""

import csv
import json
import os
import time

import numpy as np
import rasterio
from scipy import ndimage
from sklearn.ensemble import HistGradientBoostingClassifier

from caspian.maps.frames import BASELINE, EXPOSED, LAND, NEAR_KM, REGIONS, WATER, window
from caspian.maps.series import H, PX_KM2, RES, W, load, sea
from caspian.future.sim import FUTURE

OUT = "out/forecast"
SKIP = {2003, 2004, 2005, 2014}  # thin or noisy years, see LIMITS.md
MIN_REF_DROP = 0.2               # a reference year must be this much higher than the origin
MIN_PAIR_DROP = 0.15             # training pairs: at least this much fall
R_CAP = 20000.0                  # metres of retreat per metre of fall, upper cap
DMAX = 8000                      # nothing is predicted farther than this from the origin shoreline
ACTIVE_M = 1000                  # "active coast": within this of observed new land
SMOOTH_CHOICES = [1, 9, 17, 33]  # box width (px) for smoothing retreat rates along the coast
DEV_PAIRS = [(2006, 2011), (2008, 2012), (2001, 2011)]  # tuning only; all end <= first origin
HEADLINE = [(2012, 2019), (2015, 2023), (2018, 2026), (2021, 2026)]
EXPLORATORY = [(2013, 2021), (2016, 2024), (2019, 2026)]  # scored alongside, never used for the verdict
AREAL_CHOICES = [25, 51, 101, 201]  # neighbourhood box (px) for candidate 2n, tuned on DEV_PAIRS
D0_BINS = [(0, 61), (61, 181), (181, 1e9)]  # first pixel, 2-3 px, beyond
REPLICATE = {2019: 2020, 2026: 2025}  # a year at about the same level, for the noise ceiling
BLOCK = 100                      # bootstrap block, px (6 km)
NBOOT = 1000
POS_PER_PAIR, NEG_PER_PAIR = 3000, 6000
HGB = dict(max_iter=150, learning_rate=0.1, max_leaf_nodes=31, min_samples_leaf=500,
           l2_regularization=1.0, early_stopping=False, random_state=0)

# Pass bar, fixed before any hindcast number is computed. A candidate passes if on
# EVERY headline origin, whole coast:
PASS_F1 = 0.6           # F1 of newly exposed pixels >= 0.6
PASS_AREA = 0.25        # |predicted - observed new area| <= 25% of observed
# and the paired block-bootstrap 95% interval (lower bound > 0) shows it better than
# candidate 1 on F1 and on active-coast shoreline error, and better than candidate 0
# on active-coast shoreline error (0 predicts no new land, so its F1 is 0 by construction).
ELIGIBLE = ["2_slope", "2a_slope_area", "3_learned", "3a_learned_area"]  # simplest first
PASS_BAR = ("On every hindcast origin (2012->2019, 2015->2023, 2018->2026, 2021->2026), whole coast: "
            "F1 of newly exposed pixels >= 0.6; |area error| <= 25%; paired block-bootstrap 95% lower "
            "bound > 0 for (F1 minus F1 of uniform retreat), (shoreline error of uniform retreat minus "
            "its own) and (shoreline error of no-change minus its own), shoreline error on the active "
            "coast. Publish the simplest passing candidate; a more complex one replaces it only if its "
            "F1 is higher with lower bound > 0 on every origin.")

FEAT_HIST = ["d0", "d95", "r", "rlast", "delta", "ratio", "bay3", "bay9"]
FEAT_GEOM = ["d0", "d95", "delta", "bay3", "bay9"]
MONO = {"d0": -1, "delta": 1, "ratio": -1}
HIT, MISS, FALSE = (0x2E, 0x7D, 0x32), (0xC2, 0x18, 0x5B), (0xF9, 0xA8, 0x25)

t_start = time.time()


def log(*a):
    print(f"[{time.time() - t_start:6.0f}s]", *a, flush=True)


# ---------------------------------------------------------------- data
level = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
water, prev = {}, None
for y in range(1990, 2027):
    if not os.path.exists(f"out/masks/{y}.npz"):
        continue
    w, seen, _ = load(y)
    if prev is not None:  # unseen pixels keep last year's value (past only)
        w = np.where(seen, w, prev)
    water[y] = prev = w
LYEARS = sorted(y for y in level if y in water)
seas = {y: sea(water[y]) for y in LYEARS}
near = ndimage.distance_transform_edt(seas[BASELINE]) <= NEAR_KM * 1000 / RES
d95 = (ndimage.distance_transform_edt(seas[BASELINE]) * RES).astype("f4")
GOOD = [y for y in LYEARS if y not in SKIP]
# reflectance years frozen at start (files still arriving from another job)
REFL_YEARS = sorted(y for y in LYEARS if os.path.exists(f"out/refl/{y}.npy")
                    and time.time() - os.path.getmtime(f"out/refl/{y}.npy") > 60)
log("loaded", len(water), "years")


def refs_for(y0):
    return [a for a in GOOD if a < y0 and level[a] >= level[y0] + MIN_REF_DROP]


# ------------------------------------------- retreat per metre at each origin shoreline
def edge_rates(y0s):
    """Per origin: land pixels touching the sea, and their retreat per metre of fall
    (least squares through zero over all higher earlier years; and from the latest one)."""
    todo = [y for y in y0s if not os.path.exists(f"{OUT}/redge_{y}.npz")]
    if todo:
        edges = {}
        for y0 in todo:
            s0 = seas[y0]
            edges[y0] = np.flatnonzero(~s0 & ndimage.binary_dilation(s0, np.ones((3, 3), bool)))
        num = {y: np.zeros(len(e), "f8") for y, e in edges.items()}
        den = {y: 0.0 for y in edges}
        last = {y: None for y in edges}
        for a in sorted({a for y in todo for a in refs_for(y)}):
            ea = (ndimage.distance_transform_edt(seas[a]) * RES).astype("f4").ravel()
            for y0 in todo:
                if a in refs_for(y0):
                    dl = level[a] - level[y0]
                    wa = ea[edges[y0]]
                    num[y0] += wa * dl
                    den[y0] += dl * dl
                    last[y0] = wa / dl  # refs are visited in time order: last one wins
            log("edge rates: reference", a)
        for y0 in todo:
            r = np.minimum(num[y0] / den[y0], R_CAP) if den[y0] else np.full(len(edges[y0]), np.nan)
            rl = np.minimum(last[y0], R_CAP) if last[y0] is not None else np.full(len(edges[y0]), np.nan)
            np.savez(f"{OUT}/redge_{y0}.npz", idx=edges[y0].astype("i4"), r=r.astype("f4"),
                     rlast=rl.astype("f4"), refs=np.array(refs_for(y0)))
    return {y: dict(np.load(f"{OUT}/redge_{y}.npz")) for y in y0s}


def smooth_edges(e, key, size):
    img = np.zeros(H * W, "f4")
    msk = np.zeros(H * W, "f4")
    v = np.nan_to_num(e[key])
    img[e["idx"]] = v
    msk[e["idx"]] = np.isfinite(e[key])
    if size > 1:
        img = ndimage.uniform_filter(img.reshape(H, W), size).ravel()
        msk = ndimage.uniform_filter(msk.reshape(H, W), size).ravel()
    out = np.full(H * W, np.nan, "f4")
    m = msk > 1e-6
    out[m] = img[m] / msk[m]
    return out  # dense, finite only near edges


def areal_rates(y0, e):
    """Candidate 2n: per origin shoreline pixel, mean retreat per metre of fall over a
    neighbourhood box = (seabed exposed since higher earlier years, per metre of fall,
    least squares through zero) / (length of origin shoreline in the same box)."""
    path = f"{OUT}/rarea_{y0}.npz"
    if not os.path.exists(path):
        acc = np.zeros((H, W), "f4")
        den = 0.0
        for a in refs_for(y0):
            dl = level[a] - level[y0]
            acc += (seas[a] & near & ~water[y0]) * np.float32(dl)
            den += dl * dl
        acc /= den
        edge = np.zeros(H * W, "f4")
        edge[e["idx"]] = 1
        edge = edge.reshape(H, W)
        out = {}
        for b in AREAL_CHOICES:
            num = ndimage.uniform_filter(acc, b).ravel()[e["idx"]]
            cnt = ndimage.uniform_filter(edge, b).ravel()[e["idx"]]
            out[str(b)] = np.minimum(num / np.maximum(cnt, 1e-9) * RES, R_CAP).astype("f4")
        np.savez(path, **out)
    return dict(np.load(path))


def at_nearest(e, values, nearest):
    img = np.full(H * W, np.nan, "f4")
    img[e["idx"]] = values
    return img[nearest]


def features(y0, e, size):
    """Position-free features for every pixel that is open sea at y0, near the 1995 shore
    and within DMAX of the y0 shoreline."""
    path = f"{OUT}/feat_{y0}.npz"
    if not os.path.exists(path):
        s0 = seas[y0]
        dist, ind = ndimage.distance_transform_edt(s0, return_indices=True)
        dist = (dist * RES).astype("f4")
        idx = np.flatnonzero(s0 & near & (dist <= DMAX)).astype("i4")
        nearest = (ind[0].ravel()[idx].astype("i8") * W + ind[1].ravel()[idx]).astype("i4")
        del ind
        sf = s0.astype("f4")
        np.savez(path, idx=idx, nearest=nearest, d0=dist.ravel()[idx].astype("f2"),
                 d95=d95.ravel()[idx].astype("f2"),
                 bay3=ndimage.uniform_filter(sf, 51).ravel()[idx].astype("f2"),
                 bay9=ndimage.uniform_filter(sf, 151).ravel()[idx].astype("f2"))
    z = np.load(path)
    idx, nearest = z["idx"], z["nearest"]
    f = {k: z[k].astype("f4") for k in ("d0", "d95", "bay3", "bay9")}
    f["r"] = smooth_edges(e, "r", size)[nearest]
    f["rlast"] = smooth_edges(e, "rlast", size)[nearest]
    f["nearest"] = nearest
    f["pix"] = idx
    return idx, f


def matrix(f, delta, names, refl=None):
    cols = []
    for n in names:
        if n == "delta":
            cols.append(np.full(len(f["d0"]), delta, "f4"))
        elif n == "ratio":
            cols.append(f["d0"] / (np.nan_to_num(f["r"]) * delta + RES))
        else:
            cols.append(f[n])
    if refl is not None:
        cols += list(refl)
    return np.column_stack(cols).astype("f4")


def refl_at(y0, idx):
    if y0 not in REFL_YEARS:
        return None
    a = np.load(f"out/refl/{y0}.npy", mmap_mode="r")
    b = [np.asarray(a[i].reshape(-1)[idx]).astype("f4") for i in range(4)]
    for x in b:
        x[x == 0] = np.nan
    ln = [np.log(x / 10000.0) for x in b]  # blue, green, red, nir
    return [ln[1], ln[2], ln[3], ln[1] - ln[2], ln[2] - ln[3]]


# ---------------------------------------------------------------- area per metre
def k_per_metre(y0, zone=None):
    """km2 of seabed uncovered per metre of fall, fitted on years <= y0 only."""
    ys = [y for y in GOOD if BASELINE <= y <= y0]
    base = seas[BASELINE] & near if zone is None else seas[BASELINE] & near & zone
    ex = [(base & ~water[y]).sum() * PX_KM2 for y in ys]
    return float(-np.polyfit([level[y] for y in ys], ex, 1)[0])


def top_k(idx, score, k):
    """Boolean map with the k pixels of highest score set."""
    out = np.zeros(H * W, bool)
    k = int(max(0, min(k, len(idx))))
    if k:
        out[idx[np.argpartition(-score, k - 1)[:k]]] = True
    return out.reshape(H, W)


def from_idx(idx, sel):
    out = np.zeros(H * W, bool)
    out[idx[sel]] = True
    return out.reshape(H, W)


# ---------------------------------------------------------------- learned model
PAIRS = []  # sampled training rows for every (origin, target) pair, built once


def build_pairs(rates, size):
    rng = np.random.default_rng(0)
    for y0 in GOOD:
        if y0 < 1996 or not refs_for(y0):
            continue
        targets = [y1 for y1 in GOOD if y1 > y0 and level[y0] - level[y1] >= MIN_PAIR_DROP]
        if not targets:
            continue
        idx, f = features(y0, rates[y0], size)
        rf = refl_at(y0, idx)
        for y1 in targets:
            lab = ~water[y1].ravel()[idx]
            pos, neg = np.flatnonzero(lab), np.flatnonzero(~lab)
            sp = rng.choice(pos, min(len(pos), POS_PER_PAIR), replace=False)
            sn = rng.choice(neg, min(len(neg), NEG_PER_PAIR), replace=False)
            sel = np.concatenate([sp, sn])
            PAIRS.append({"y0": y0, "y1": y1, "delta": level[y0] - level[y1],
                          "f": {k: v[sel] for k, v in f.items()},
                          "refl": None if rf is None else [x[sel] for x in rf], "lab": lab[sel],
                          "wt": np.concatenate([np.full(len(sp), len(pos) / max(len(sp), 1)),
                                                np.full(len(sn), len(neg) / max(len(sn), 1))])})
        log("training pairs from", y0, len(targets), "refl" if rf is not None else "no refl")


def train(origin, names, need_refl=False, use_refl=False, rows=None):
    """Fit on pairs whose target year is <= origin (so nothing after the origin is seen).
    rows: optional (lo, hi) pixel-row range; only training rows inside it are used."""
    use = [p for p in PAIRS if p["y1"] <= origin and (p["refl"] is not None or not need_refl)]
    keep = []
    for p in use:
        r = p["f"]["pix"] // W
        keep.append(np.ones(len(r), bool) if rows is None else (r >= rows[0]) & (r < rows[1]))
    X = np.vstack([matrix({k: v[m] for k, v in p["f"].items()}, p["delta"], names,
                          [x[m] for x in p["refl"]] if use_refl else None) for p, m in zip(use, keep)])
    y = np.concatenate([p["lab"][m] for p, m in zip(use, keep)])
    wt = np.concatenate([p["wt"][m] for p, m in zip(use, keep)])
    pairs = [(p["y0"], p["y1"], round(p["delta"], 2)) for p in use]
    wt = wt / wt.mean()
    mono = [MONO.get(n, 0) for n in names] + ([0] * 5 if use_refl else [])
    m = HistGradientBoostingClassifier(monotonic_cst=mono, **HGB).fit(X, y, sample_weight=wt)
    falls = [p[2] for p in pairs]
    info = {"pairs": len(pairs), "rows": int(len(y)), "fall_range_m": [min(falls), max(falls)],
            "origin_years": sorted({p[0] for p in pairs})}
    return m, info


# ---------------------------------------------------------------- scoring
NBR, NBC = -(-H // BLOCK), -(-W // BLOCK)
_rr, _cc = np.divmod(np.arange(H * W, dtype="i8"), W)
BLOCK_ID = ((_rr // BLOCK) * NBC + _cc // BLOCK).astype("i4")
del _rr, _cc
REGION_MASK = {}
for rid, (_, bbox, _) in REGIONS.items():
    m = np.zeros((H, W), bool)
    m[window(bbox, 1)] = True
    REGION_MASK[rid] = m.ravel()
NB = NBR * NBC


def boundary(m):
    return m & ~ndimage.binary_erosion(m, border_value=1)


def block_stats(pred, obs, dom, s0, y1, active, dist_to_obs_line, zone=None):
    """Per block and region: TP, FP, FN, active-coast distance sum/count, all-coast sum/count."""
    pf, of = pred.ravel(), obs.ravel()
    di = np.flatnonzero(dom.ravel())
    p, o = pf[di], of[di]
    bp = boundary(s0 & ~pred)
    dist_to_pred_line = (ndimage.distance_transform_edt(~bp) * RES).astype("f4").ravel()
    bo = boundary(s0 & water[y1])
    nz = near if zone is None else near & zone
    li_p = np.flatnonzero((bp & nz).ravel())
    li_o = np.flatnonzero((bo & nz).ravel())
    act = active.ravel()
    out = {}
    for rid, rm in REGION_MASK.items():
        st = np.zeros((7, NB))
        sel = rm[di]
        b = BLOCK_ID[di][sel]
        pp, oo = p[sel], o[sel]
        st[0] = np.bincount(b, pp & oo, NB)
        st[1] = np.bincount(b, pp & ~oo, NB)
        st[2] = np.bincount(b, ~pp & oo, NB)
        for li, dd in ((li_p, dist_to_obs_line), (li_o, dist_to_pred_line)):
            li = li[rm[li]]
            bb, dv, aa = BLOCK_ID[li], dd[li], act[li]
            st[3] += np.bincount(bb[aa], dv[aa], NB)
            st[4] += np.bincount(bb[aa], None, NB)
            st[5] += np.bincount(bb, dv, NB)
            st[6] += np.bincount(bb, None, NB)
        out[rid] = st
    return out


def metrics(st):
    """st: (7, ...) summed stats -> metric arrays."""
    tp, fp, fn = st[0], st[1], st[2]
    with np.errstate(invalid="ignore", divide="ignore"):
        return {"area_pred_km2": (tp + fp) * PX_KM2, "area_obs_km2": (tp + fn) * PX_KM2,
                "area_err": (fp - fn) / (tp + fn),
                "f1": 2 * tp / (2 * tp + fp + fn), "iou": tp / (tp + fp + fn),
                "shore_active_m": st[3] / st[4], "shore_all_m": st[5] / st[6]}


def boot_weights(active_blocks, rng):
    n = len(active_blocks)
    idx = rng.integers(0, n, (NBOOT, n))
    c = np.zeros((NBOOT, NB), "f4")
    for i in range(NBOOT):
        c[i, active_blocks] = np.bincount(idx[i], minlength=n)
    return c


def r3(x):
    return None if x is None or not np.isfinite(x) else round(float(x), 3)


def summarise(stats, dom_blocks):
    """stats: {cand: {region: (7,NB)}} -> point estimates, intervals, paired differences."""
    res = {}
    rng = np.random.default_rng(42)
    for rid in REGIONS:
        act = np.flatnonzero(dom_blocks[rid])
        cw = boot_weights(act, rng)  # same resamples for every candidate (paired)
        pt, bt = {}, {}
        for c, s in stats.items():
            pt[c] = metrics(s[rid].sum(1))
            bt[c] = metrics(s[rid] @ cw.T)  # (7, NBOOT)
        reg = {}
        for c in stats:
            reg[c] = {k: {"value": r3(v), "ci95": [r3(np.nanpercentile(bt[c][k], 2.5)),
                                                    r3(np.nanpercentile(bt[c][k], 97.5))]}
                      for k, v in pt[c].items() if k != "area_obs_km2"}
            reg[c]["area_obs_km2"] = r3(pt[c]["area_obs_km2"])
        res[rid] = {"candidates": reg, "_boot": bt}
    return res


def diff_ci(boot, a, b, key, sign=1):
    d = sign * (boot[a][key] - boot[b][key])
    return [r3(np.nanpercentile(d, 2.5)), r3(np.nanpercentile(d, 97.5))]


def save_png(path, layers):
    """layers: list of (H', W') uint8 RGB arrays (3, h, w) placed side by side."""
    h = max(x.shape[1] for x in layers)
    gap = np.full((3, h, 6), 255, "u1")
    parts = []
    for x in layers:
        parts += [x, gap]
    img = np.concatenate(parts[:-1], axis=2)
    with rasterio.open(path, "w", driver="PNG", width=img.shape[2], height=img.shape[1],
                       count=3, dtype="uint8") as dst:
        dst.write(img)


def outcome_rgb(pred, obs, s0, sl):
    p, o, s = pred[sl], obs[sl], s0[sl]
    rgb = np.empty((3, *p.shape), "u1")
    for b in range(3):
        rgb[b] = np.where(p & o, HIT[b], np.where(o & ~p, MISS[b], np.where(p & ~o, FALSE[b],
                          np.where(s, WATER[b], LAND[b]))))
    return rgb


# ---------------------------------------------------------------- run
def main():
    os.makedirs(OUT, exist_ok=True)
    report = {"pass_bar": PASS_BAR, "grid_m": RES, "near_shore_km": NEAR_KM, "skip_years": sorted(SKIP),
              "prediction_reach_m": DMAX, "active_coast_m": ACTIVE_M, "block_px": BLOCK, "nboot": NBOOT}
    y0_all = sorted({y for y in GOOD if y >= 1996 and refs_for(y)} | {o for o, _ in HEADLINE} | {2026})
    rates = edge_rates(y0_all)
    log("edge rates ready")

    # --- tune the smoothing width of candidate 2 on dev pairs that end before the first origin
    dev = {}
    for size in SMOOTH_CHOICES:
        f1s = []
        for y0, y1 in DEV_PAIRS:
            idx, f = features(y0, rates[y0], size)
            delta = level[y0] - level[y1]
            pred = np.nan_to_num(f["r"]) * delta >= f["d0"]
            lab = ~water[y1].ravel()[idx]
            # observed new land beyond DMAX is a miss for every candidate
            n_obs = (seas[y0] & near & ~water[y1]).sum()
            tp = (pred & lab).sum()
            f1s.append(2 * tp / (pred.sum() + n_obs))
        dev[size] = round(float(np.mean(f1s)), 4)
        log("dev smoothing", size, dev[size], [round(float(x), 3) for x in f1s])
    SIZE = max(dev, key=dev.get)
    dev_a, dev_u = {}, []
    for y0, y1 in DEV_PAIRS:
        idx, f = features(y0, rates[y0], SIZE)
        delta = level[y0] - level[y1]
        lab = ~water[y1].ravel()[idx]
        n_obs = (seas[y0] & near & ~water[y1]).sum()
        pu = top_k(idx, -f["d0"], k_per_metre(y0) * delta / PX_KM2).ravel()[idx]
        dev_u.append(2 * (pu & lab).sum() / (pu.sum() + n_obs))
        ar = areal_rates(y0, rates[y0])
        for b in AREAL_CHOICES:
            pred = np.nan_to_num(at_nearest(rates[y0], ar[str(b)], f["nearest"])) * delta >= f["d0"]
            dev_a.setdefault(b, []).append(2 * (pred & lab).sum() / (pred.sum() + n_obs))
    dev_a = {b: round(float(np.mean(v)), 4) for b, v in dev_a.items()}
    AREAL = max(dev_a, key=dev_a.get)
    log("dev uniform", [round(float(x), 3) for x in dev_u], "dev areal", dev_a)
    report["dev_tuning"] = {"pairs": DEV_PAIRS, "f1_slope_by_box_px": dev, "chosen_box_px": SIZE,
                            "f1_uniform": round(float(np.mean(dev_u)), 4),
                            "f1_areal_slope_by_box_px": dev_a, "chosen_areal_box_px": AREAL}
    report["reflectance_years"] = REFL_YEARS
    report["added_after_first_run"] = (
        "Candidates 2n_slope_areal, 3ra_reflectance_area and the exploratory origins were added after the "
        "first full run had shown the headline numbers (2_slope predicted 3-5x the observed area). They are "
        "reported but not eligible for the verdict; the pass bar and the eligible list are unchanged.")
    build_pairs(rates, SIZE)

    report["origins"] = {}
    report["exploratory_origins"] = {}
    boots = {}
    for o, t in HEADLINE + EXPLORATORY:
        key = f"{o}->{t}"
        section = "origins" if (o, t) in HEADLINE else "exploratory_origins"
        delta = level[o] - level[t]
        s0 = seas[o]
        dom = s0 & near
        obs = dom & ~water[t]
        idx, f = features(o, rates[o], SIZE)
        k = k_per_metre(o)
        a_est = k * delta / PX_KM2
        a_obs = obs.sum()
        dom_idx = np.flatnonzero(dom.ravel())
        d0_full = (ndimage.distance_transform_edt(s0) * RES).astype("f4")
        beyond = float((obs & (d0_full > DMAX)).sum() * PX_KM2)
        d0_dom = d0_full.ravel()[dom_idx]
        del d0_full
        cands = {"0_no_change": np.zeros((H, W), bool)}
        cands["1_uniform"] = top_k(dom_idx, -d0_dom, a_est)
        ratio = f["d0"] / (np.nan_to_num(f["r"]) * delta + 1e-6)
        cands["2_slope"] = from_idx(idx, ratio <= 1)
        cands["2a_slope_area"] = top_k(idx, -ratio, a_est)
        ra = at_nearest(rates[o], areal_rates(o, rates[o])[str(AREAL)], f["nearest"])
        cands["2n_slope_areal"] = from_idx(idx, np.nan_to_num(ra) * delta >= f["d0"])
        m, info = train(o, FEAT_HIST)
        prob = m.predict_proba(matrix(f, delta, FEAT_HIST))[:, 1]
        cands["3_learned"] = from_idx(idx, prob >= 0.5)
        cands["3a_learned_area"] = top_k(idx, prob, a_est)
        mg, info_g = train(o, FEAT_GEOM)
        cands["3g_geometry_only"] = from_idx(idx, mg.predict_proba(matrix(f, delta, FEAT_GEOM))[:, 1] >= 0.5)
        rf = refl_at(o, idx)
        info_r = None
        if rf is not None:
            ms, info_s = train(o, FEAT_HIST, need_refl=True)
            mr, info_r = train(o, FEAT_HIST, need_refl=True, use_refl=True)
            cands["3s_same_pairs_no_refl"] = from_idx(idx, ms.predict_proba(matrix(f, delta, FEAT_HIST))[:, 1] >= 0.5)
            prob_r = mr.predict_proba(matrix(f, delta, FEAT_HIST, rf))[:, 1]
            cands["3r_with_reflectance"] = from_idx(idx, prob_r >= 0.5)
            cands["3ra_reflectance_area"] = top_k(idx, prob_r, a_est)
        # observed-area diagnostics (use the answer's size: never for pass/fail)
        cands["1o_uniform_obs_area"] = top_k(dom_idx, -d0_dom, a_obs)
        cands["2o_slope_obs_area"] = top_k(idx, -ratio, a_obs)
        cands["3o_learned_obs_area"] = top_k(idx, prob, a_obs)
        log(key, "candidates built", info)

        obs_line = boundary(s0 & water[t])
        dist_to_obs_line = (ndimage.distance_transform_edt(~obs_line) * RES).astype("f4").ravel()
        active = (ndimage.distance_transform_edt(~obs) * RES) <= ACTIVE_M
        stats = {c: block_stats(p, obs, dom, s0, t, active, dist_to_obs_line) for c, p in cands.items()}
        if t in REPLICATE:  # same origin, a target year at about the same level
            alt = dom & ~water[REPLICATE[t]]
            stats["replicate_" + str(REPLICATE[t])] = block_stats(alt, obs, dom, s0, t, active, dist_to_obs_line)
        dom_blocks = {rid: np.bincount(BLOCK_ID[dom_idx][rm[dom_idx]], None, NB) > 0
                      for rid, rm in REGION_MASK.items()}
        summ = summarise(stats, dom_blocks)
        boots[key] = {rid: summ[rid].pop("_boot") for rid in summ}
        bt = boots[key]["coast"]
        pairs = [("3_learned", "2n_slope_areal"), ("2n_slope_areal", "1_uniform"), ("3_learned", "2_slope"), ("3a_learned_area", "2a_slope_area"), ("2_slope", "1_uniform"),
                 ("2a_slope_area", "1_uniform"), ("3_learned", "1_uniform"), ("3a_learned_area", "1_uniform"),
                 ("3_learned", "3g_geometry_only")]
        if "3r_with_reflectance" in cands:
            pairs += [("3r_with_reflectance", "3s_same_pairs_no_refl"), ("3ra_reflectance_area", "1_uniform"),
                      ("3ra_reflectance_area", "3a_learned_area")]
        paired = {}
        for a, b in pairs:
            paired[f"{a} vs {b}"] = {
                "f1_gain_ci95": diff_ci(bt, a, b, "f1"),
                "shore_active_gain_m_ci95": diff_ci(bt, b, a, "shore_active_m"),
                "abs_area_err_gain_ci95": [r3(np.nanpercentile(np.abs(bt[b]["area_err"]) - np.abs(bt[a]["area_err"]), q))
                                           for q in (2.5, 97.5)]}
        for c in ELIGIBLE:
            paired[f"{c} vs 0_no_change"] = {"shore_active_gain_m_ci95": diff_ci(bt, "0_no_change", c, "shore_active_m")}
        dbin = {}
        o_dom = obs.ravel()[dom_idx]
        for c in ("1_uniform", "2n_slope_areal", "3_learned", "3s_same_pairs_no_refl", "3r_with_reflectance"):
            if c not in cands:
                continue
            p_dom = cands[c].ravel()[dom_idx]
            dbin[c] = {}
            for lo, hi in D0_BINS:
                b = (d0_dom > lo) & (d0_dom <= hi)
                tp, np_, no = (p_dom & o_dom & b).sum(), (p_dom & b).sum(), (o_dom & b).sum()
                dbin[c][f"{lo}-{int(min(hi, 99999))}m"] = {"f1": r3(2 * tp / max(np_ + no, 1)),
                                                           "pred_km2": r3(np_ * PX_KM2), "obs_km2": r3(no * PX_KM2)}
        report[section][key] = {
            "d0_bins_coast": dbin,
            "fall_m": round(delta, 2), "observed_new_km2": round(a_obs * PX_KM2, 1),
            "observed_new_beyond_reach_km2": round(beyond, 2),
            "k_km2_per_m_from_history": round(k, 1), "area_estimate_km2": round(a_est * PX_KM2, 1),
            "learned_training": info, "geometry_only_training": info_g, "reflectance_training": info_r,
            "regions": {rid: summ[rid]["candidates"] for rid in summ}, "paired_differences_coast": paired}
        for rid in ("kura", "gizil", "absheron"):
            sl = window(REGIONS[rid][1], 1)
            save_png(f"{OUT}/{o}_{t}_{rid}.png",
                     [outcome_rgb(cands[c], obs, s0, sl) for c in
                      ("1_uniform", "2n_slope_areal", "3_learned", "3r_with_reflectance") if c in cands])
        log(key, "scored")
        del stats, cands
        json.dump(report, open(f"{OUT}/../forecast_report.json", "w"), indent=1)

    # --- pass / fail, by the bar fixed above
    def passes(c):
        why = []
        for key in report["origins"]:
            co = report["origins"][key]["regions"]["coast"][c]
            pd = report["origins"][key]["paired_differences_coast"]
            bt = boots[key]["coast"]
            ok_f1 = co["f1"]["value"] >= PASS_F1
            ok_area = abs(co["area_err"]["value"]) <= PASS_AREA
            ok_b1 = diff_ci(bt, c, "1_uniform", "f1")[0] > 0 and diff_ci(bt, "1_uniform", c, "shore_active_m")[0] > 0
            ok_b0 = pd[f"{c} vs 0_no_change"]["shore_active_gain_m_ci95"][0] > 0
            if not (ok_f1 and ok_area and ok_b1 and ok_b0):
                why.append({"origin": key, "f1_ok": bool(ok_f1), "area_ok": bool(ok_area),
                            "beats_uniform": bool(ok_b1), "beats_no_change": bool(ok_b0)})
        return not why, why

    verdict = {c: dict(zip(("pass", "failures"), passes(c))) for c in ELIGIBLE}
    chosen = None
    for c in ELIGIBLE:
        if verdict[c]["pass"]:
            if chosen is None:
                chosen = c
            elif all(diff_ci(boots[k]["coast"], c, chosen, "f1")[0] > 0 for k in report["origins"]):
                chosen = c
    report["verdict"] = verdict
    report["published"] = chosen
    json.dump(report, open("out/forecast_report.json", "w"), indent=1)
    log("verdict", {c: v["pass"] for c, v in verdict.items()}, "chosen", chosen)

    if chosen:
        publish(chosen, rates, SIZE, report)
    log("done")


def publish(chosen, rates, size, report):
    now = 2026
    s0 = seas[now]
    dom = s0 & near
    idx, f = features(now, rates[now], size)
    k = k_per_metre(now)
    if chosen.startswith("3"):
        m, _ = train(now, FEAT_HIST)
    was = seas[BASELINE] & near & ~water[now]
    steps = []
    for drop in (0.25, 0.5, 0.75, 1):
        if chosen == "2_slope":
            newly = from_idx(idx, f["d0"] <= np.nan_to_num(f["r"]) * drop)
        elif chosen == "2a_slope_area":
            newly = top_k(idx, -(f["d0"] / (np.nan_to_num(f["r"]) * drop + 1e-6)), k * drop / PX_KM2)
        else:
            prob = m.predict_proba(matrix(f, drop, FEAT_HIST))[:, 1]
            newly = from_idx(idx, prob >= 0.5) if chosen == "3_learned" else top_k(idx, prob, k * drop / PX_KM2)
        newly &= dom
        wat = water[now] & ~newly
        steps.append({"level_m": round(level[now] - drop, 2), "drop_m": drop,
                      "more_seabed_km2": round(float(newly.sum()) * PX_KM2, 0)})
        for rid, (_, bbox, st) in REGIONS.items():
            os.makedirs(f"site/future/{rid}", exist_ok=True)
            r, c = window(bbox, st)
            w, n, e = wat[r, c], newly[r, c], was[r, c]
            rgb = np.empty((3, *w.shape), "u1")
            for b in range(3):
                rgb[b] = np.where(w, WATER[b], np.where(n, FUTURE[b], np.where(e, EXPOSED[b], LAND[b])))
            with rasterio.open(f"site/future/{rid}/{drop}.png", "w", driver="PNG", width=w.shape[1],
                               height=w.shape[0], count=3, dtype="uint8") as dst:
                dst.write(rgb)
    hind = {}
    for key, o in report["origins"].items():
        co = o["regions"]["coast"][chosen]
        hind[key] = {"fall_m": o["fall_m"], "f1": co["f1"]["value"], "area_error_pct": round(100 * co["area_err"]["value"]),
                     "shoreline_error_m": round(co["shore_active_m"]["value"])}
    method = ("Each stretch of coast is assumed to keep retreating by as much per metre of sea-level fall "
              "as it did in earlier years; tested by predicting later years' coastline from older data.")
    json.dump({"now_year": now, "now_level_m": level[now], "steps": steps, "method": method,
               "hindcast": hind, "hidden": False}, open("site/future.json", "w"), indent=1)
    log("published", chosen, steps)


# ================================================================ RETEST
# Pre-registered retest of one candidate, fixed before any retest number was computed.
RETEST_CANDIDATE = "3ra_reflectance_area"  # unchanged: FEAT_HIST + 5 reflectance terms, HGB as above,
#   pairs with reflectance at their origin, total area = k_per_metre(origin) x fall, top-k by probability
RETEST_SIZE, RETEST_AREAL = 1, 201  # edge smoothing and neighbourhood box chosen on DEV_PAIRS in the first runs
NORTH, SOUTH = (0, 3950), (4100, H)  # pixel rows; 150-row (9 km) gap between them
RETEST_SPATIAL = [(o, t, tr, sc) for o, t in HEADLINE
                  for tr, sc in (("north", "south"), ("south", "north"))]
RETEST_SMALL = [(2016, 2019), (2018, 2021), (2021, 2023), (2022, 2023), (2022, 2024), (2022, 2025), (2023, 2025)]
MIN_PATCH_PX = 25  # speckle clean-up: drop predicted patches under 25 px (0.09 km2) not touching origin land
RETEST_PLAN = {
    "candidate": RETEST_CANDIDATE + " + speckle clean-up (gated); raw 3ra reported, not gated",
    "unchanged": "same features, hyperparameters, sampling (seed 0) and area rule as the first runs; no tuning",
    "area_rule": "total new area = (km2 uncovered per metre of fall, least squares over years 1995..origin, "
                 "only data <= origin) x fall; the observed target area is never used",
    "cleanup": f"after area-matching, remove 8-connected predicted patches smaller than {MIN_PATCH_PX} px that "
               "do not touch any non-sea pixel of the origin year; no refill; the same rule is used for the "
               "public maps",
    "training": "pairs (y0, y1) with y1 <= origin, both years outside the skip list, fall >= 0.15 m, "
                "reflectance at y0 (the origin-year map is known at the origin)",
    "tests_spatial": [f"{o}->{t} train {tr} score {sc}" for o, t, tr, sc in RETEST_SPATIAL],
    "spatial_rows": {"north": list(NORTH), "south": [SOUTH[0], int(H)]},
    "spatial_area": "area per metre fitted on the scored half only, years <= origin",
    "tests_small_falls": [f"{o}->{t} fall {round(level[o] - level[t], 2)} m" for o, t in RETEST_SMALL],
    "bar_per_test": "whole scored area: F1 >= 0.6; |area error| <= 25%; paired block-bootstrap 95% lower bound "
                    "> 0 for F1 gain over uniform retreat, active-coast shoreline-error gain over uniform "
                    "retreat, and over no change",
    "reported_not_gated": "comparison with 2n_slope_areal (neighbourhood box 201 px)",
    "PASS": "every one of the 15 tests clears the bar -> publish the future view",
    "PARTIAL": "all tests clear the bar except those inside exactly one group (spatial north->south, spatial "
               "south->north, or small falls) -> do not publish",
    "FAIL": "anything else -> do not publish",
}


def clean(pred, s0):
    lab, n = ndimage.label(pred, np.ones((3, 3), bool))
    if n == 0:
        return pred
    size = np.bincount(lab.ravel(), minlength=n + 1)
    touch = np.zeros(n + 1, bool)
    touch[np.unique(lab[pred & ndimage.binary_dilation(~s0, np.ones((3, 3), bool))])] = True
    keep = (size >= MIN_PATCH_PX) | touch
    keep[0] = False
    return keep[lab]


def score_test(cands, obs, dom, s0, t, zone):
    obs_line = boundary(s0 & water[t])
    dist_to_obs_line = (ndimage.distance_transform_edt(~obs_line) * RES).astype("f4").ravel()
    active = (ndimage.distance_transform_edt(~obs) * RES) <= ACTIVE_M
    dom_idx = np.flatnonzero(dom.ravel())
    act = np.flatnonzero(np.bincount(BLOCK_ID[dom_idx], None, NB) > 0)
    cw = boot_weights(act, np.random.default_rng(42))
    pt, bt = {}, {}
    for c, p in cands.items():
        st = block_stats(p, obs, dom, s0, t, active, dist_to_obs_line, zone)["coast"]
        pt[c], bt[c] = metrics(st.sum(1)), metrics(st @ cw.T)
    out = {c: {k: {"value": r3(v), "ci95": [r3(np.nanpercentile(bt[c][k], 2.5)), r3(np.nanpercentile(bt[c][k], 97.5))]}
               for k, v in pt[c].items() if k != "area_obs_km2"} for c in cands}
    g = "3ra_clean"
    gains = {"f1_vs_uniform": diff_ci(bt, g, "1_uniform", "f1"),
             "shore_vs_uniform_m": diff_ci(bt, "1_uniform", g, "shore_active_m"),
             "shore_vs_no_change_m": diff_ci(bt, "0_no_change", g, "shore_active_m"),
             "f1_vs_slope_areal": diff_ci(bt, g, "2n_slope_areal", "f1"),
             "shore_vs_slope_areal_m": diff_ci(bt, "2n_slope_areal", g, "shore_active_m")}
    v = out[g]
    cleared = {"f1": v["f1"]["value"] >= PASS_F1, "area": abs(v["area_err"]["value"]) <= PASS_AREA,
               "f1_vs_uniform": gains["f1_vs_uniform"][0] > 0, "shore_vs_uniform": gains["shore_vs_uniform_m"][0] > 0,
               "shore_vs_no_change": gains["shore_vs_no_change_m"][0] > 0}
    return {"observed_new_km2": r3(obs.sum() * PX_KM2), "candidates": out, "paired_gains_ci95": gains,
            "cleared": {k: bool(x) for k, x in cleared.items()}, "pass": bool(all(cleared.values()))}


def retest():
    os.makedirs(OUT, exist_ok=True)
    report = json.load(open("out/forecast_report.json"))
    report["retest_plan"] = RETEST_PLAN
    report.pop("retest", None)
    json.dump(report, open("out/forecast_report.json", "w"), indent=1)
    log("retest plan written")
    y0_all = sorted({y for y in GOOD if y >= 1996 and refs_for(y)} | {o for o, *_ in RETEST_SPATIAL + RETEST_SMALL} | {2026})
    rates = edge_rates(y0_all)
    build_pairs(rates, RETEST_SIZE)
    zones = {}
    rr = np.arange(H)[:, None]
    for name, (lo, hi) in (("north", NORTH), ("south", SOUTH)):
        zones[name] = np.broadcast_to((rr >= lo) & (rr < hi), (H, W))
    tests = [(o, t, tr, sc) for o, t, tr, sc in RETEST_SPATIAL] + [(o, t, None, None) for o, t in RETEST_SMALL]
    res = {}
    for o, t, tr, sc in tests:
        key = f"{o}->{t}" + (f" train {tr} score {sc}" if tr else " small fall")
        delta = level[o] - level[t]
        s0 = seas[o]
        zone = zones[sc] if sc else np.ones((H, W), bool)
        dom = s0 & near & zone
        obs = dom & ~water[t]
        idx, f = features(o, rates[o], RETEST_SIZE)
        inz = zone.ravel()[idx]
        idx_z = idx[inz]
        fz = {k: v[inz] for k, v in f.items()}
        k = k_per_metre(o, None if sc is None else zone)
        a_est = k * delta / PX_KM2
        rf = refl_at(o, idx_z)
        m, info = train(o, FEAT_HIST, need_refl=True, use_refl=True, rows=NORTH if tr == "north" else SOUTH if tr else None)
        prob = m.predict_proba(matrix(fz, delta, FEAT_HIST, rf))[:, 1]
        dom_idx = np.flatnonzero(dom.ravel())
        d0_dom = (ndimage.distance_transform_edt(s0) * RES).astype("f4").ravel()[dom_idx]
        raw = top_k(idx_z, prob, a_est)
        ra = at_nearest(rates[o], areal_rates(o, rates[o])[str(RETEST_AREAL)], fz["nearest"])
        cands = {"0_no_change": np.zeros((H, W), bool), "1_uniform": top_k(dom_idx, -d0_dom, a_est),
                 "2n_slope_areal": from_idx(idx_z, np.nan_to_num(ra) * delta >= fz["d0"]),
                 "3ra_raw": raw, "3ra_clean": clean(raw, s0)}
        r = score_test(cands, obs, dom, s0, t, zone)
        r.update({"fall_m": round(delta, 2), "area_estimate_km2": round(a_est * PX_KM2, 1), "training": info})
        res[key] = r
        g = r["candidates"]["3ra_clean"]
        log(key, "F1", g["f1"]["value"], g["f1"]["ci95"], "area", g["area_err"]["value"], "shore",
            g["shore_active_m"]["value"], "pass", r["pass"], r["cleared"])
        if sc is None and t in (2023, 2025):
            for rid in ("kura", "gizil", "absheron"):
                sl = window(REGIONS[rid][1], 1)
                save_png(f"{OUT}/retest_{o}_{t}_{rid}.png",
                         [outcome_rgb(cands[c], obs, s0, sl) for c in ("1_uniform", "3ra_raw", "3ra_clean")])
        report["retest"] = {"tests": res}
        json.dump(report, open("out/forecast_report.json", "w"), indent=1)
    groups = {"spatial north->south": [k for k in res if "train north" in k],
              "spatial south->north": [k for k in res if "train south" in k],
              "small falls": [k for k in res if k.endswith("small fall")]}
    failed = [g for g, ks in groups.items() if not all(res[k]["pass"] for k in ks)]
    verdict = "PASS" if not failed else "PARTIAL" if len(failed) == 1 else "FAIL"
    report["retest"] = {"tests": res, "failed_groups": failed, "verdict": verdict}
    json.dump(report, open("out/forecast_report.json", "w"), indent=1)
    log("retest verdict", verdict, failed)
    if verdict == "PASS":
        publish_retest(rates, res)
    log("done")


def publish_retest(rates, res):
    now = 2026
    s0 = seas[now]
    dom = s0 & near
    idx, f = features(now, rates[now], RETEST_SIZE)
    rf = refl_at(now, idx)
    k = k_per_metre(now)
    m, _ = train(now, FEAT_HIST, need_refl=True, use_refl=True)
    was = seas[BASELINE] & near & ~water[now]
    steps = []
    for drop in (0.25, 0.5, 0.75, 1):
        prob = m.predict_proba(matrix(f, drop, FEAT_HIST, rf))[:, 1]
        newly = clean(top_k(idx, prob, k * drop / PX_KM2), s0) & dom
        wat = water[now] & ~newly
        steps.append({"level_m": round(level[now] - drop, 2), "drop_m": drop,
                      "more_seabed_km2": round(float(newly.sum()) * PX_KM2, 0),
                      "more_seabed_by_region": {rid: round(float(newly[window(b, 1)].sum()) * PX_KM2, 1)
                                                for rid, (_, b, _) in REGIONS.items()}})
        for rid, (_, bbox, st) in REGIONS.items():
            os.makedirs(f"site/future/{rid}", exist_ok=True)
            r, c = window(bbox, st)
            w, n, e = wat[r, c], newly[r, c], was[r, c]
            rgb = np.empty((3, *w.shape), "u1")
            for b in range(3):
                rgb[b] = np.where(w, WATER[b], np.where(n, FUTURE[b], np.where(e, EXPOSED[b], LAND[b])))
            with rasterio.open(f"site/future/{rid}/{drop}.png", "w", driver="PNG", width=w.shape[1],
                               height=w.shape[0], count=3, dtype="uint8") as dst:
                dst.write(rgb)
    g = [v["candidates"]["3ra_clean"] for v in res.values()]
    rng = lambda key, mul=1, nd=2: [round(min(x[key]["value"] for x in g) * mul, nd), round(max(x[key]["value"] for x in g) * mul, nd)]
    hind = {"f1_range": rng("f1"), "area_error_pct_range": rng("area_err", 100, 0),
            "shoreline_error_m_range": rng("shore_active_m", 1, 0), "tests": len(g)}
    method = ("A model trained on how this coast dried out between earlier years, and on the colour of the "
              "shallow water, marks where new land is most likely for each further fall in sea level; the "
              "total follows how much land each metre of fall has uncovered so far.")
    method_az = ("Əvvəlki illərdə bu sahilin necə quruduğu və dayaz suyun rəngi əsasında öyrədilmiş model dəniz səviyyəsinin hər növbəti enişi üçün yeni qurunun ən çox ehtimal olunan yerlərini göstərir; ümumi sahə indiyədək hər metr enişin nə qədər qurunu üzə çıxardığına əsaslanır.")
    json.dump({"now_year": now, "now_level_m": level[now], "steps": steps, "method": method, "method_az": method_az,
               "hindcast": hind, "hidden": False}, open("site/future.json", "w"), indent=1)
    log("published", steps)


# ================================================================ EXPORT: the 2018 -> 2026 hindcast, for the page
HC_COLORS = {"water": "#3b6fb6", "land": "#e9e6df", "hit": "#2e8b57", "miss": "#b0308a", "false_alarm": "#e3a04f"}


def export_hindcast():
    o, t = 2018, 2026
    rates = edge_rates(sorted({y for y in GOOD if y >= 1996 and refs_for(y)} | {o}))
    build_pairs(rates, RETEST_SIZE)
    delta = level[o] - level[t]
    s0 = seas[o]
    dom = s0 & near
    obs = dom & ~water[t]
    idx, f = features(o, rates[o], RETEST_SIZE)
    k = k_per_metre(o)
    a_est = k * delta / PX_KM2
    m, info = train(o, FEAT_HIST, need_refl=True, use_refl=True)
    prob = m.predict_proba(matrix(f, delta, FEAT_HIST, refl_at(o, idx)))[:, 1]
    dom_idx = np.flatnonzero(dom.ravel())
    d0_dom = (ndimage.distance_transform_edt(s0) * RES).astype("f4").ravel()[dom_idx]
    raw = top_k(idx, prob, a_est)
    ra = at_nearest(rates[o], areal_rates(o, rates[o])[str(RETEST_AREAL)], f["nearest"])
    cands = {"0_no_change": np.zeros((H, W), bool), "1_uniform": top_k(dom_idx, -d0_dom, a_est),
             "2n_slope_areal": from_idx(idx, np.nan_to_num(ra) * delta >= f["d0"]),
             "3ra_raw": raw, "3ra_clean": clean(raw, s0)}
    sc = score_test(cands, obs, dom, s0, t, np.ones((H, W), bool))
    pred = cands["3ra_clean"]
    hit, miss, fa = pred & obs, obs & ~pred, pred & ~obs
    rgb_of = {k2: tuple(int(v[i:i + 2], 16) for i in (1, 3, 5)) for k2, v in HC_COLORS.items()}
    os.makedirs("site/hindcast", exist_ok=True)
    by_region = {}
    for rid, (_, bbox, st) in REGIONS.items():
        r, c = window(bbox, st)
        img = np.empty((3, *hit[r, c].shape), "u1")
        for b in range(3):
            img[b] = np.where(hit[r, c], rgb_of["hit"][b], np.where(miss[r, c], rgb_of["miss"][b],
                     np.where(fa[r, c], rgb_of["false_alarm"][b],
                     np.where(water[t][r, c], rgb_of["water"][b], rgb_of["land"][b]))))
        with rasterio.open(f"site/hindcast/{rid}.png", "w", driver="PNG", width=img.shape[2],
                           height=img.shape[1], count=3, dtype="uint8") as dst:
            dst.write(img)
        w1 = window(bbox, 1)
        h_, m_, f_ = (float(x[w1].sum()) for x in (hit, miss, fa))
        by_region[rid] = {"f1": round(2 * h_ / max(2 * h_ + m_ + f_, 1), 3), "hit_km2": round(h_ * PX_KM2, 1),
                          "miss_km2": round(m_ * PX_KM2, 1), "false_alarm_km2": round(f_ * PX_KM2, 1)}
    for x in os.listdir("site/hindcast"):
        if x.endswith(".aux.xml"):
            os.remove(f"site/hindcast/{x}")
    rt = json.load(open("out/forecast_report.json"))["retest"]
    f1s = [v["candidates"]["3ra_clean"]["f1"]["value"] for v in rt["tests"].values()]
    g = sc["candidates"]["3ra_clean"]
    out = {"origin_year": o, "target_year": t, "fall_m": round(delta, 2),
           "candidate": ("A model trained on how this coast dried out between earlier years and on the colour of "
                         "the shallow water marks the most likely new land, as much of it as each metre of fall "
                         "has uncovered so far."),
           "chosen_after_first_results": True,
           "f1": g["f1"]["value"], "f1_interval": g["f1"]["ci95"],
           "area_error_pct": round(100 * g["area_err"]["value"], 1),
           "shoreline_error_m": round(g["shore_active_m"]["value"]),
           "baselines": {"uniform_retreat_f1": sc["candidates"]["1_uniform"]["f1"]["value"],
                         "slope_rule_f1": sc["candidates"]["2n_slope_areal"]["f1"]["value"]},
           "by_region": by_region,
           "retest": {"tests": len(rt["tests"]), "cleared": sum(v["pass"] for v in rt["tests"].values()),
                      "f1_range": [min(f1s), max(f1s)],
                      "bar": "F1 at least 0.6, total area within 25%, and better than even retreat",
                      "verdict": "did not pass every test"},
           "colors": {k2: HC_COLORS[k2] for k2 in ("hit", "miss", "false_alarm")}}
    json.dump(out, open("site/hindcast.json", "w"), indent=1)
    log("hindcast export", out["f1"], out["f1_interval"], out["area_error_pct"], out["shoreline_error_m"],
        out["baselines"], by_region, out["retest"])


def fall_rates():
    """Straight-line fall, metres a year: the 2006-on and 2019-on fits, as in sim.py."""
    yrs, lv = np.array(sorted(level)), np.array([level[y] for y in sorted(level)])
    return sorted(abs(np.polyfit(yrs[yrs >= a], lv[yrs >= a], 1)[0]) for a in (2006, 2019))


def publish_anyway():
    """Write the future view from the retested model although the retest verdict is FAIL (my decision, 2026-12-16).
    The report and the verdict are left as they are."""
    res = json.load(open("out/forecast_report.json"))["retest"]["tests"]
    y0_all = sorted({y for y in GOOD if y >= 1996 and refs_for(y)} | {o for o, *_ in RETEST_SPATIAL + RETEST_SMALL} | {2026})
    rates = edge_rates(y0_all)
    build_pairs(rates, RETEST_SIZE)
    publish_retest(rates, res)
    fut = json.load(open("site/future.json"))
    lo, hi = fall_rates()
    fut["rate_m_per_year"] = [round(lo, 3), round(hi, 3)]
    for s in fut["steps"]:
        s["year_early"], s["year_late"] = int(round(fut["now_year"] + s["drop_m"] / hi)), int(round(fut["now_year"] + s["drop_m"] / lo))
    json.dump(fut, open("site/future.json", "w"), indent=1)


if __name__ == "__main__":
    import sys
    {"retest": retest, "export": export_hindcast, "future": publish_anyway}.get((sys.argv[1:] or [""])[0], main)()
