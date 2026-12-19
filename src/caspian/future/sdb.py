"""Satellite-derived bathymetry: water colour to depth, trained on seabed that has since dried.

A pixel that dried out at ground height z (out/depth.npy) lay under L_y - z metres of
water in a year y when the sea stood at L_y. Every clear picture of such a pixel is a
labelled example (colour -> depth). A gradient-boosted model is trained on them,
checked on three held-out splits (time, space, sensor) against three baselines, and
then applied to seabed still under water in 2026.

Outputs: out/sdb_ground.npy (2026 sea level minus predicted depth, NaN = unknown),
out/sdb_report.json, PNG checks in out/sdb/. `--dev` runs a small version into
out/sdb_dev* without waiting for every year.
"""

import csv
import json
import os
import sys
import time

import numpy as np
import rasterio
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from scipy import ndimage
from sklearn.ensemble import HistGradientBoostingRegressor

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import CRS_UTM, H, PX_KM2, TRANSFORM, W, load, sea

DEV = "--dev" in sys.argv
OUT = "out/sdb_dev" if DEV else "out/sdb"
REQUIRED = [2026, 1995, 2010, 2016, 2000, 2005, 2013, 1998, 2008, 2018]
ORDER = [2023, 2026, 1995, 2010, 2016, 2000, 2019, 2005, 2013, 2021, 1998, 2008, 2018, 2024]
SKIP = {2003, 2004, 2014}  # thin or suspect years, as in depth.py
MIN_D = 0.1  # shallower than this is inside the label noise
FLOOR = 0.002  # reflectance floor before logs; a stored 1 means zero
LN1000 = np.log(1000.0)
BLOCK = 100  # px side of the spatial blocks used for validation and the bootstrap
NBX = -(-W // BLOCK)
N_BOOT = 50 if DEV else 200
CAP_SPLIT = 100_000 if DEV else 1_000_000  # training rows per split fit
CAP_FINAL = 200_000 if DEV else 1_500_000
SEEDS = (0, 1, 2)
FINAL_SEEDS = (0,) if DEV else (0, 1, 2)
MAX_ITER = 300
EDGES = np.array([MIN_D, 0.5, 1.0, 1.5, 2.0, np.inf])
BIN_NAMES = ["0.1-0.5", "0.5-1", "1-1.5", "1.5-2", "2+"]
USABLE_RMSE_M = 0.5
RANGE_PCT = (0.5, 99.5)
FEATURES = ["lnB", "lnG", "lnR", "lnN", "stumpf_bg", "ratio_gr", "lnR_minus_lnN", "era_ge_2013",
            "nb_lnB", "nb_lnG", "nb_lnR", "nb_lnN"]
T0 = time.time()


def log(*a):
    print(f"[{time.time() - T0:6.0f}s]", *a, flush=True)


def ready_years(level):
    """Years whose refl file is complete: the next file in the job's order exists, or it is a minute old."""
    out = []
    for y in sorted(level):
        p = f"out/refl/{y}.npy"
        if y in SKIP or not os.path.exists(p):
            continue
        nxt = ORDER[ORDER.index(y) + 1] if y in ORDER[:-1] else None
        if not ((nxt and os.path.exists(f"out/refl/{nxt}.npy")) or time.time() - os.path.getmtime(p) > 60):
            continue
        try:
            if np.load(p, mmap_mode="r").shape != (4, H, W):
                continue
        except ValueError:
            continue
        out.append(y)
    return out


def logs(v):
    """(4, n) stored reflectance -> natural logs with the floor."""
    return np.log(np.maximum((v.astype("f4") - 1) / 1e4, FLOOR))


def features(lg, nb, era):
    """lg, nb: (4, n) logs and masked 3x3 mean logs; era: (n,) 0/1."""
    b, g, r, n = lg
    return np.column_stack([
        b, g, r, n,
        (b + LN1000) / (g + LN1000),
        (g + LN1000) / (r + LN1000),
        r - n,
        era,
        *nb,
    ]).astype("f4")


def build_samples(years, level):
    z = np.load("out/depth.npy").ravel()
    idx = np.flatnonzero(np.isfinite(z))
    rows, cols = np.divmod(idx, W)
    z = z[idx]
    ground_all = z.copy()
    parts = []
    for y in years:
        L = level[y]
        s = sea(load(y)[0])
        ok = s[rows, cols] & (L - z >= MIN_D)
        r, c = rows[ok], cols[ok]
        refl = np.load(f"out/refl/{y}.npy", mmap_mode="r")
        v = np.asarray(refl[:, r, c])
        clear = (v > 0).all(0)
        r, c, v, zz = r[clear], c[clear], v[:, clear], z[ok][clear]
        lg = logs(v)
        num, den = np.zeros_like(lg), np.zeros(len(r), "f4")
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                rr, cc = np.clip(r + dr, 0, H - 1), np.clip(c + dc, 0, W - 1)
                vv = np.asarray(refl[:, rr, cc])
                m = (vv > 0).all(0) & s[rr, cc]
                num += logs(vv) * m
                den += m
        nb = num / den
        X = features(lg, nb, np.full(len(r), float(y >= 2013)))
        parts.append(dict(X=X, y=(L - zz).astype("f4"), z=zz, row=r.astype("i4"), col=c.astype("i4"),
                          year=np.full(len(r), y, "i2")))
        log(f"{y}: {len(r)} rows")
    S = {k: np.concatenate([p[k] for p in parts]) for k in parts[0]}
    return S, ground_all


def etopo_grid():
    with rasterio.open("data/etopo_caspian.tif") as src, WarpedVRT(
        src, crs=CRS_UTM, transform=TRANSFORM, width=W, height=H, resampling=Resampling.bilinear
    ) as vrt:
        return vrt.read(1)


def strat_sample(pool, y, cap, rng):
    """Up to cap rows of pool, equal numbers per 0.2 m depth stratum where possible."""
    b = np.minimum((y[pool] / 0.2).astype(int), 15)
    cnt = np.bincount(b, minlength=16)
    lo, hi = 1, int(cnt.max())
    while lo < hi:
        mid = (lo + hi + 1) // 2
        if np.minimum(cnt, mid).sum() <= cap:
            lo = mid
        else:
            hi = mid - 1
    take = []
    for k in range(16):
        ik = pool[b == k]
        if len(ik):
            take.append(rng.choice(ik, size=min(len(ik), lo), replace=False))
    return np.concatenate(take)


def block_id(row, col):
    return (row // BLOCK) * NBX + col // BLOCK


class Hgb:
    """Boosted trees; the number of trees is chosen on spatial blocks held out of the training rows."""

    def __init__(self, X, y, row, col, seed):
        blk = block_id(row, col)
        ub = np.unique(blk)
        rng = np.random.default_rng(seed)
        val_blocks = rng.choice(ub, size=max(1, len(ub) // 10), replace=False)
        val = np.isin(blk, val_blocks)
        self.m = HistGradientBoostingRegressor(
            max_iter=MAX_ITER, learning_rate=0.1, early_stopping=False, random_state=seed)
        self.m.fit(X[~val], y[~val])
        err = [np.sqrt(np.mean((np.clip(p, 0, None) - y[val]) ** 2)) for p in self.m.staged_predict(X[val])]
        self.best = int(np.argmin(err)) + 1
        self.val_rmse = float(min(err))

    def predict(self, X):
        for i, p in enumerate(self.m.staged_predict(X), 1):
            if i == self.best:
                return np.clip(p, 0, None)


def metrics(y, p, blk, boot):
    e = (p - y).astype("f8")
    ub, bi = np.unique(blk, return_inverse=True)
    nb = len(ub)
    sse = np.bincount(bi, e * e, nb)
    cnt = np.bincount(bi, minlength=nb).astype("f8")
    idx = boot(nb)
    rm = np.sqrt(sse[idx].sum(1) / cnt[idx].sum(1))
    k = np.digitize(y, EDGES) - 1
    by = {}
    for i, name in enumerate(BIN_NAMES):
        m = k == i
        by[name] = {"n": int(m.sum()), "rmse": float(np.sqrt(np.mean(e[m] ** 2))) if m.any() else None,
                    "bias": float(e[m].mean()) if m.any() else None}
    yv = y.astype("f8")
    return {"rmse": float(np.sqrt(sse.sum() / cnt.sum())),
            "rmse_ci95": [float(np.percentile(rm, 2.5)), float(np.percentile(rm, 97.5))],
            "mae": float(np.abs(e).mean()), "bias": float(e.mean()),
            "r2": float(1 - (e * e).sum() / ((yv - yv.mean()) ** 2).sum()),
            "by_depth": by, "_sse": sse, "_idx": idx, "_cnt": cnt}


def strip(m):
    return {k: v for k, v in m.items() if not k.startswith("_")}


def make_boot(seed=123):
    state = {}

    def boot(nb):  # same resamples for every model on the same test rows
        if nb not in state:
            state[nb] = np.random.default_rng(seed).integers(0, nb, size=(N_BOOT, nb))
        return state[nb]
    return boot


def hist_bins(y):
    k = np.digitize(y, EDGES) - 1
    return {n: int((k == i).sum()) for i, n in enumerate(BIN_NAMES)}


def run_split(name, S, tr, te, cap, boot, keep=False):
    t = time.time()
    tr_i, te_i = np.flatnonzero(tr), np.flatnonzero(te)
    ytr, yte = S["y"][tr_i], S["y"][te_i]
    blk = block_id(S["row"][te_i], S["col"][te_i])
    lin = np.polyfit(S["X"][tr_i, 4].astype("f8"), ytr.astype("f8"), 1)
    preds = {
        "mean": np.full(len(te_i), ytr.mean(), "f4"),
        "stumpf": np.clip(np.polyval(lin, S["X"][te_i, 4]), 0, None),
        "etopo": S["etopo_d"][te_i],
    }
    hp = []
    for seed in SEEDS:
        sub = strat_sample(tr_i, S["y"], cap, np.random.default_rng(seed))
        h = Hgb(S["X"][sub], S["y"][sub], S["row"][sub], S["col"][sub], seed)
        hp.append(h.predict(S["X"][te_i]))
        log(f"  {name} seed {seed}: {len(sub)} rows, {h.best} trees, val rmse {h.val_rmse:.3f}")
    preds["hgb_ensemble"] = np.mean(hp, 0)
    res = {m: metrics(yte, p, blk, boot) for m, p in preds.items()}
    seeds = [metrics(yte, p, blk, boot) for p in hp]
    rm = [s["rmse"] for s in seeds]
    out = {
        "n_train_rows": int(len(tr_i)), "n_test_rows": int(len(te_i)),
        "n_train_pixels": int(len(np.unique(S["row"][tr_i].astype("i8") * W + S["col"][tr_i]))),
        "n_test_pixels": int(len(np.unique(S["row"][te_i].astype("i8") * W + S["col"][te_i]))),
        "train_depth_max_m": float(ytr.max()), "test_depth_max_m": float(yte.max()),
        "train_depth_hist": hist_bins(ytr), "test_depth_hist": hist_bins(yte),
        "stumpf_fit": {"slope": float(lin[0]), "intercept": float(lin[1])},
        "models": {m: strip(r) for m, r in res.items()},
        "hgb_seeds": {"rmse": rm, "rmse_mean": float(np.mean(rm)), "rmse_std": float(np.std(rm)),
                      "bias": [s["bias"] for s in seeds], "mae": [s["mae"] for s in seeds],
                      "r2": [s["r2"] for s in seeds], "rmse_ci95": [s["rmse_ci95"] for s in seeds]},
    }
    # paired block-bootstrap difference, model minus baseline
    d = {}
    for base in ("stumpf", "etopo", "mean"):
        a, b = res["hgb_ensemble"], res[base]
        idx = a["_idx"]
        diff = np.sqrt(a["_sse"][idx].sum(1) / a["_cnt"][idx].sum(1)) - np.sqrt(b["_sse"][idx].sum(1) / b["_cnt"][idx].sum(1))
        d[base] = [float(np.percentile(diff, 2.5)), float(np.percentile(diff, 97.5))]
    out["hgb_minus_baseline_rmse_ci95"] = d
    log(f"{name}: " + ", ".join(f"{m} {r['rmse']:.3f}" for m, r in res.items())
        + f" | hgb seeds {np.mean(rm):.3f}+-{np.std(rm):.3f} ({time.time() - t:.0f}s)")
    return out, preds, te_i


def png(path, rgb):
    h, w = rgb.shape[:2]
    with rasterio.open(path, "w", driver="PNG", width=w, height=h, count=3, dtype="uint8") as dst:
        dst.write(np.moveaxis(rgb, 2, 0))


STOPS = np.array([[0xF4, 0xFA, 0xE6], [0x9B, 0xD8, 0xB4], [0x2C, 0x9C, 0xC0], [0x23, 0x4B, 0x9A], [0x08, 0x14, 0x40]], "f4")
LAND_RGB, UNKNOWN_RGB = (0xC9, 0xB4, 0x8A), (0x80, 0x80, 0x80)


def ramp(t):
    x = np.linspace(0, 1, len(STOPS))
    return np.stack([np.interp(np.clip(t, 0, 1), x, STOPS[:, k]) for k in range(3)], -1).astype("u1")


def scatter_png(path, y, p, hi=3.0, n=300):
    h, _, _ = np.histogram2d(y, p, bins=n, range=[[0, hi], [0, hi]])
    img = ramp(np.log1p(h.T) / np.log1p(h.max()))
    img[h.T == 0] = 255
    img = img[::-1]  # predicted increases upwards
    s = n / hi
    for g in np.arange(0.5, hi, 0.5):  # 0.5 m grid
        k = int(g * s)
        img[n - 1 - k, :] = (img[n - 1 - k, :] * 0.8 + 0.2 * 128).astype("u1")
        img[:, k] = (img[:, k] * 0.8 + 0.2 * 128).astype("u1")
    for i in range(n):  # 1:1 line
        img[n - 1 - i, i] = (220, 30, 30)
    png(path, np.kron(img, np.ones((2, 2, 1), "u1")))


def error_map_png(path, S, te_i, p, rows, cols):
    r, c = S["row"][te_i], S["col"][te_i]
    ok = (r >= rows.start) & (r < rows.stop) & (c >= cols.start) & (c < cols.stop)
    h, w = rows.stop - rows.start, cols.stop - cols.start
    flat = (r[ok] - rows.start) * w + (c[ok] - cols.start)
    n = np.bincount(flat, minlength=h * w)
    e = np.bincount(flat, (p - S["y"][te_i])[ok], minlength=h * w) / np.maximum(n, 1)
    t = np.clip(e.reshape(h, w) / 1.0, -1, 1)  # red = too deep, blue = too shallow, saturates at 1 m
    img = np.empty((h, w, 3), "u1")
    img[:] = 0xD8
    m = n.reshape(h, w) > 0
    a = np.abs(t)[m][:, None]
    base = np.where(t[m][:, None] > 0, [200, 40, 30], [30, 70, 190])
    img[m] = (255 * (1 - a) + base * a).astype("u1")
    png(path, img)
    return {"pixels": int(m.sum()), "mean_signed_error_m": float(e[n > 0].mean()) if m.any() else None}


def true_colour(refl, rows, cols):
    v = (np.asarray(refl[:, rows, cols]).astype("f4") - 1) / 1e4
    img = np.clip(v[[2, 1, 0]] / 0.20, 0, 1) ** (1 / 1.8)
    img[:, np.asarray(refl[0, rows, cols]) == 0] = 0
    return (img * 255).astype("u1").transpose(1, 2, 0)


def predict_2026(models, S, level, cap):
    L = level[2026]
    refl = np.load("out/refl/2026.npy", mmap_mode="r")
    s = sea(load(2026)[0])
    lo = np.percentile(S["X"][:, :4], RANGE_PCT[0], axis=0)
    hi = np.percentile(S["X"][:, :4], RANGE_PCT[1], axis=0)
    depth = np.full((H, W), np.nan, "f4")
    counts = dict(sea=int(s.sum()), no_clear_view=0, out_of_range=0, near_cap=0, predicted=0)
    step = 400
    for r0 in range(0, H, step):
        r1 = min(r0 + step, H)
        a, b = max(r0 - 1, 0), min(r1 + 1, H)  # one row of context for the 3x3 means
        sm = s[a:b]
        if not sm[r0 - a:r1 - a].any():
            continue
        v = np.asarray(refl[:, a:b])
        clear = (v > 0).all(0)
        m = sm & clear
        lg = logs(v.reshape(4, -1)).reshape(4, *sm.shape)
        k = m.astype("f4")
        den = ndimage.uniform_filter(k, 3, mode="constant") * 9
        nb = np.stack([ndimage.uniform_filter(lg[i] * k, 3, mode="constant") * 9 for i in range(4)]) / np.maximum(den, 1)
        sel = np.zeros_like(m)
        sel[r0 - a:r1 - a] = m[r0 - a:r1 - a]
        counts["no_clear_view"] += int((sm[r0 - a:r1 - a] & ~clear[r0 - a:r1 - a]).sum())
        X = features(lg[:, sel], nb[:, sel], np.ones(sel.sum()))
        inr = ((X[:, :4] >= lo) & (X[:, :4] <= hi)).all(1)
        counts["out_of_range"] += int((~inr).sum())
        pred = np.full(len(X), np.nan, "f4")
        if inr.any():
            pred[inr] = np.mean([mdl.predict(X[inr]) for mdl in models], 0)
        pred = np.clip(pred, 0, cap)
        near = pred >= cap - 0.1
        counts["near_cap"] += int(near.sum())
        pred[near] = np.nan
        counts["predicted"] += int(np.isfinite(pred).sum())
        tmp = np.full(sel.shape, np.nan, "f4")
        tmp[sel] = pred
        depth[r0:r1] = tmp[r0 - a:r1 - a]
    log("2026 predicted", counts)
    # 3x3 median over the neighbours that have a value
    out = depth.copy()
    rr, cc = np.nonzero(np.isfinite(depth))
    pad = np.pad(depth, 1, constant_values=np.nan)
    for i in range(0, len(rr), 1_000_000):
        r, c = rr[i:i + 1_000_000], cc[i:i + 1_000_000]
        win = np.stack([pad[r + dr, c + dc] for dr in range(3) for dc in range(3)], 1)
        out[r, c] = np.nanmedian(win, 1)
    return s, out, counts, refl


def main():
    level = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
    years = ready_years(level)
    log("ready years:", years)
    if not DEV:
        missing = [y for y in REQUIRED if y not in years]
        assert not missing, f"required years not ready: {missing}"
    os.makedirs(OUT, exist_ok=True)

    S, ground_all = build_samples(years, level)
    et = etopo_grid()
    S["etopo_h"] = et[S["row"], S["col"]]
    bad = ~np.isfinite(S["etopo_h"])
    if bad.any():
        keep = ~bad
        S = {k: v[keep] for k, v in S.items()}
    Ly = np.array([level[int(y)] for y in S["year"]], "f4")
    S["etopo_d"] = np.clip(Ly - S["etopo_h"], 0, None).astype("f4")
    n = len(S["y"])
    log(f"{n} rows, {len(np.unique(S['row'].astype('i8') * W + S['col']))} pixels, depth {S['y'].min():.2f}..{S['y'].max():.2f}")
    zmin = float(S["z"].min())
    zu, zc = np.unique(ground_all, return_counts=True)
    boot = make_boot()
    rep = {
        "dev": DEV, "years_used": [int(y) for y in years], "years_skipped": sorted(SKIP),
        "etopo_rows_dropped_nan": int(bad.sum()), "n_rows": int(n),
        "n_pixels": int(len(np.unique(S["row"].astype("i8") * W + S["col"]))),
        "features": FEATURES, "train_rows_cap_split": CAP_SPLIT, "train_rows_cap_final": CAP_FINAL,
        "hgb": {"max_iter": MAX_ITER, "learning_rate": 0.1, "trees_chosen_on": "10% of training 100x100 px blocks",
                "seeds": list(SEEDS)},
        "label_range_m": [float(S["y"].min()), float(S["y"].max())],
        "max_depth_seen_m": float(S["y"].max()),
        "depth_label_hist": hist_bins(S["y"]),
        "ground_height_levels": {"n_unique": int(len(zu)), "min_m": float(zu[0]), "pixels_at_min": int(zc[0]),
                                 "note": "lowest height is the bottom edge of the level range (censored: the pixel dried at or below it), so the largest depths rest on a censored value"},
    }

    # A: time split. Pictures up to 2018; train on ground that dried by 2018, test on ground that dried later.
    L18 = level[2018]
    yr = S["year"]
    old = yr <= 2018
    A_tr, A_te = old & (S["z"] > L18), old & (S["z"] <= L18)
    splits = {}
    splits["A_time"], predsA, teA = run_split("A time", S, A_tr, A_te, CAP_SPLIT, boot)
    yA = S["y"][teA]
    splits["A_time"]["sea_level_2018_m"] = L18
    # same test rows, in two subsets
    blkA = block_id(S["row"][teA], S["col"][teA])
    for key, m in (("excluding_censored_lowest_height", S["z"][teA] > zmin + 1e-4),
                   ("within_train_depth_range", yA <= splits["A_time"]["train_depth_max_m"])):
        if m.sum() > 100:
            splits["A_time"][key] = {"n_test_rows": int(m.sum()),
                                     **{mn: strip(metrics(yA[m], p[m], blkA[m], boot))
                                        for mn, p in predsA.items()}}
    # calibration of the ensemble: what true depth sits behind a given prediction
    pe = predsA["hgb_ensemble"]
    cal = []
    for a in np.arange(0, 2.5, 0.25):
        m = (pe >= a) & (pe < a + 0.25)
        if m.sum() > 50:
            cal.append({"pred_bin": [float(a), float(a + 0.25)], "n": int(m.sum()),
                        "mean_pred": float(pe[m].mean()), "mean_true": float(yA[m].mean()),
                        "rmse": float(np.sqrt(np.mean((pe[m] - yA[m]) ** 2)))})
    splits["A_time"]["calibration"] = cal

    row = S["row"]
    splits["B_space_north_train_south_test"], pB, teB = run_split(
        "B north->south", S, row < 3950, row >= 4100, CAP_SPLIT, boot)
    splits["B_space_south_train_north_test"], _, _ = run_split(
        "B south->north", S, row >= 4100, row < 3950, CAP_SPLIT, boot)
    splits["C_sensor_old_train_new_test"], _, _ = run_split(
        "C old->new", S, yr < 2013, yr >= 2013, CAP_SPLIT, boot)
    splits["C_sensor_new_train_old_test"], _, _ = run_split(
        "C new->old", S, yr >= 2013, yr < 2013, CAP_SPLIT, boot)
    rep["splits"] = splits

    # verdicts from split A
    A = splits["A_time"]["models"]
    hi = A["hgb_ensemble"]["rmse_ci95"][1]
    rep["beats_baselines"] = bool(hi < A["stumpf"]["rmse"] and hi < A["etopo"]["rmse"])
    rep["beats_baselines_rule"] = "upper end of the split-A block-bootstrap 95% interval of the 3-seed-mean model RMSE is below both the Stumpf and ETOPO RMSE"
    rep["beats_baselines_strict"] = bool(hi < A["stumpf"]["rmse_ci95"][0] and hi < A["etopo"]["rmse_ci95"][0])
    per_split = {}
    for sn, sp in splits.items():
        u = 0.0
        for i, nm in enumerate(BIN_NAMES):
            r_m = sp["models"]["hgb_ensemble"]["by_depth"][nm]["rmse"]
            if r_m is None or r_m > USABLE_RMSE_M:
                break
            u = float(EDGES[i + 1]) if np.isfinite(EDGES[i + 1]) else float(S["y"].max())
        per_split[sn] = u
    usable = min(per_split.values())
    rep["usable_to_depth_m"] = usable
    rep["usable_by_split_m"] = per_split
    rep["usable_rule"] = (f"per split: deepest depth bin, taken from the shallowest, where the ensemble RMSE stays at or below {USABLE_RMSE_M} m "
                          "(bins with no test rows end the count); the reported value is the minimum over the five splits. Nothing deeper than "
                          "max_depth_seen_m has been tested")

    # final model on all labelled rows, then the 2026 map
    log("final model")
    cap = float(S["y"].max())
    all_i = np.arange(n)
    models = []
    for seed in FINAL_SEEDS:
        sub = strat_sample(all_i, S["y"], CAP_FINAL, np.random.default_rng(seed))
        models.append(Hgb(S["X"][sub], S["y"][sub], S["row"][sub], S["col"][sub], seed))
        log(f"  final seed {seed}: {len(sub)} rows, {models[-1].best} trees, val rmse {models[-1].val_rmse:.3f}")
    s26, depth, counts, refl26 = predict_2026(models, S, level, cap)
    ground = (level[2026] - depth).astype("f4")
    np.save(f"{OUT}_ground.npy", ground)

    dist = ndimage.distance_transform_edt(s26).astype("f4") * 0.06  # km from the nearest non-sea pixel
    bands = [0, 0.5, 1, 2, 5, 10, 20, 1e9]
    by_dist = []
    for a, b in zip(bands[:-1], bands[1:]):
        m = s26 & (dist > a) & (dist <= b)
        d = depth[m]
        f = np.isfinite(d)
        by_dist.append({"km_from_shore": [a, b if b < 1e8 else None], "sea_pixels": int(m.sum()),
                        "share_with_depth": float(f.mean()) if m.any() else None,
                        "depth_median_m": float(np.median(d[f])) if f.any() else None,
                        "depth_p90_m": float(np.percentile(d[f], 90)) if f.any() else None})
    del dist
    fin = np.isfinite(depth)
    rep["map_2026"] = {**counts, "level_2026_m": level[2026], "cap_m": cap,
                       "share_of_sea_with_depth": float(fin.sum() / s26.sum()),
                       "area_with_depth_km2": float(fin.sum() * PX_KM2),
                       "share_of_predicted_deeper_than_usable": float((depth[fin] > usable).mean()) if fin.any() else None,
                       "depth_percentiles_m": {str(q): float(np.percentile(depth[fin], q)) for q in (5, 25, 50, 75, 95)} if fin.any() else None,
                       "by_distance_from_shore": by_dist,
                       "unknown_rules": f"predicted within 0.1 m of the cap {cap:.2f} m, or any of ln blue/green/red/nir outside the {RANGE_PCT[0]}-{RANGE_PCT[1]} percentile range of the training rows, or no clear view in 2026",
                       "no_clear_view_note": "counted pixels only; a 3x3 median of the neighbours that have a value follows"}

    # PNG checks
    scatter_png(f"{OUT}/scatter_A_time.png", yA, pe)
    for rid, (name, bbox, st) in REGIONS.items():
        rows, cols = window(bbox, st)
        d = depth[rows, cols]
        sm = s26[rows, cols]
        img = ramp(d / cap)
        img[~sm] = LAND_RGB
        img[sm & ~np.isfinite(d)] = UNKNOWN_RGB
        tc = true_colour(refl26, np.arange(rows.start, rows.stop, st)[:, None], np.arange(cols.start, cols.stop, st)[None, :])
        png(f"{OUT}/map_{rid}.png", np.concatenate([tc, np.full((img.shape[0], 6, 3), 255, "u1"), img], 1))
    kr, kc = window(REGIONS["kura"][1], 1)
    rep["error_maps"] = {
        "kura_split_A": error_map_png(f"{OUT}/error_kura_A_time.png", S, teA, predsA["hgb_ensemble"], kr, kc),
        "kura_split_B_south_test": error_map_png(f"{OUT}/error_kura_B_south.png", S, teB, pB["hgb_ensemble"], kr, kc),
        "legend": "mean signed error (predicted minus true) per pixel over its test pictures; red too deep, blue too shallow, saturates at 1 m, grey no test rows",
    }
    rep["map_panels"] = "map_<region>.png: true colour 2026 (left) | depth (right), light shallow to dark deep, grey unknown, tan not sea"
    json.dump(rep, open(f"{OUT}_report.json", "w"), indent=1)
    log("done")


if __name__ == "__main__":
    sys.exit(main())
