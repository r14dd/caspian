"""Ground height of the Kura window from every Landsat image since 1993, each at the sea level of its own day.

depth.py gives every pixel one wet/dry vote per year at one level per year (about 28 points). Here every
clear image (out/kura_scenes/, from kura_fetch.py, 3,420 listed, under 80% cloud, all seasons) is one
wet/dry reading at the level of its own day: the 10-day Global Water Monitor altimeter series
(data/level_raw.txt, the finest level series in the project; there is no daily one), linearly
interpolated to the image date. A pixel is wet at a day when its ground height is below that day's level.

Method. Per pixel the readings are counted in 1 cm level bins. The ground height is the single threshold
that gets the most readings right (wet above it, dry below it), after the score along the level axis has
been smoothed over +/- SMOOTH bins; a plateau of equal scores takes its middle. A pixel that is wet at
every level reads -inf (deeper than seen), one that is dry at every level reads +inf. The count rule is
the robust one: a few missed clouds or striped lines cannot move the threshold. Uncertainty: the range of
thresholds whose score is within TOL readings of the best. Scored on the Kura window, 1995-sea pixels
within 10 km of the 1995 shore (near), as engine/baseline2.py does, against the yearly masks.

Held-out years and tuning. 2017-2019 are scored; 2015-2021 are left out of the fit, as in baseline2.py
(its 42.1 is the depth.py split fitted on the years outside 2015-2021, 2003-2005 and 2014 skipped).
Nothing here is tuned on 2017-2019. `cv` mode holds out five blocks of three years from 1996-2011 with two
years either side removed from the fit (two of them leave a gap of 0.45 and 0.7 m in the training levels,
like the held-out block), and picks the filters and the smoothing there, one factor at a time. It chose:
summer images only (June to September), scene cloud under 40%, no images of 2003-2005 and 2014, snow-flagged
pixels dropped, smoothing +/- 3 bins, a wet reading counting 0.8 of a dry one. So the fit uses far fewer than
all images; `final` also prints the same fit on every image (not used for the verdict). Filling pixels
with a wide threshold range from their neighbours was tried in `cv` and made it worse (rejected, sigma 0).
Pixels with fewer than 5 clear readings are unseen and predicted dry. `final` refuses to run unless this
file is committed, and writes out/kura_scenes/SCORED so it runs once.

PASS MARK, fixed before any result: at most 29.0 km2 wrong, mean of 2017, 2018 and 2019, against 42.1 for
the depth.py split on the yearly masks and about 15.9 for the best possible (the mean disagreement of two
years at the same level, engine/baseline2.py). Whatever final mode gives is the result.

Run from the repo root: nice -n 19 uv run --frozen python -W ignore research/2026-12-17/kura_height.py repro|prep|cv|final
"""

import csv
import itertools
import json
import os
import subprocess
import sys
import time
from datetime import datetime

import numpy as np
from scipy import ndimage

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import PX_KM2, load, sea

DIR = "out/kura_scenes"
OUT_JSON = "research/2026-12-17/kura_height.json"
HELD = [2017, 2018, 2019]
GAP = set(range(2015, 2022))  # left out of every fit, like baseline2.py
SKIP = {2003, 2004, 2005, 2014}  # suspect years of the yearly masks, as in baseline2.py
STEP = 0.01  # level bin, metres
PASS, TODAY, BEST = 29.0, 42.1, 15.9
MAX_LEVEL_GAP_DAYS = 25  # an image whose two nearest altimeter points are further apart is dropped

# where `cv` mode starts, one factor at a time
START = {"skip_years": False, "snow": False, "months": None, "cloud": 80, "smooth": 3, "a_wet": 1.0, "tol": 2.0,
         "sigma": 0, "wmin": 0.2}
# the filters and smoothing `cv` chose on 1996-2011 only (research/2026-12-17/kura_height_cv.json)
PARAMS = {"skip_years": True, "snow": False, "months": (6, 7, 8, 9), "cloud": 40, "smooth": 3, "a_wet": 0.8, "tol": 2.0,
          "sigma": 0, "wmin": 0.2}

level = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
GOOD = [y for y in sorted(level) if y not in SKIP]


# ----- data -----

def tenday():
    """The 10-day altimeter series as (days since 1970, level m), same column and filter as level.py."""
    d, h = [], []
    for line in open("data/level_raw.txt"):
        p = line.split()
        if len(p) != 16 or not p[2].isdigit() or float(p[14]) > 9000:
            continue
        d.append((np.datetime64(f"{p[2][:4]}-{p[2][4:6]}-{p[2][6:]}") - np.datetime64("1970-01-01")).astype(float))
        h.append(float(p[14]))
    o = np.argsort(d)
    return np.array(d)[o], np.array(h)[o]


def masks(upto):
    """Yearly masks as boolean vectors over the near pixels, years up to `upto` (the unseen-pixel fill
    carries the last year forward, so a cache for 2014 never contains a later year)."""
    path = f"{DIR}/yearly_{upto}.npz"
    r, c = window(REGIONS["kura"][1], 1)
    if os.path.exists(path):
        z = np.load(path)
        return z["near"], {int(y): z[f"w{y}"] for y in z["years"]}
    wat, prev = {}, None
    for y in range(1990, upto + 1):
        try:
            w, seen, _ = load(y)
        except FileNotFoundError:
            continue
        if prev is not None:
            w = np.where(seen, w, prev)
        wat[y] = prev = w
    s95 = sea(wat[1995])
    near = (s95 & (ndimage.distance_transform_edt(s95) <= 10000 / 60))[r, c]
    years = [y for y in wat if y in level]
    np.savez_compressed(path, near=near, years=np.array(years), **{f"w{y}": wat[y][r, c][near] for y in years})
    return near, {y: wat[y][r, c][near] for y in years}


def consolidate():
    """One uint8 per image and near pixel: bit 0 clear, bit 1 wet, bit 2 snow flag. Images sorted by time."""
    near, _ = masks(2014)
    recs = json.load(open(f"{DIR}/list.json"))
    d, h = tenday()
    keep, dropped = [], {"no file": 0, "no level": 0}
    for r in recs:
        if not os.path.exists(f"{DIR}/{r['id']}.npz"):
            dropped["no file"] += 1
            continue
        t = (np.datetime64(r["time"][:19]) - np.datetime64("1970-01-01T00:00:00")).astype("timedelta64[s]").astype(float) / 86400
        j = np.searchsorted(d, t)
        if j == 0 or j == len(d) or d[j] - d[j - 1] > MAX_LEVEL_GAP_DAYS:
            dropped["no level"] += 1
            continue
        r["level"] = float(np.interp(t, d, h))
        r["year"], r["month"] = int(r["time"][:4]), int(r["time"][5:7])
        keep.append(r)
    nflat = near.ravel()
    idx = np.flatnonzero(nflat)
    obs = np.lib.format.open_memmap(f"{DIR}/obs.npy", mode="w+", dtype="u1", shape=(len(keep), len(idx)))
    unpack = lambda a: np.unpackbits(a)[: nflat.size][idx]
    for i, r in enumerate(keep):
        z = np.load(f"{DIR}/{r['id']}.npz")
        wet = unpack(z["index"]) | unpack(z["flag"])
        obs[i] = unpack(z["clear"]) | (wet << 1) | (unpack(z["snow"]) << 2)
    obs.flush()
    json.dump([{k: r[k] for k in ("id", "time", "cloud", "platform", "pathrow", "level", "year", "month")} for r in keep],
              open(f"{DIR}/meta.json", "w"))
    json.dump({"on_disk": on_disk(), "kept": len(keep), "dropped": dropped}, open(f"{DIR}/prep.json", "w"))
    print(f"{len(keep)} images, {len(idx)} near pixels, dropped {dropped}", flush=True)
    used = np.array([r["level"] for r in keep if r["year"] not in GAP])
    edges = np.arange(np.floor(used.min() * 10) / 10, used.max() + 0.1, 0.1)
    print("images outside 2015-2021 per 0.1 m of level:", {round(float(e), 1): int(n) for e, n in zip(edges, np.histogram(used, edges)[0])})


def on_disk():
    return sum(1 for f in os.listdir(DIR) if f.endswith(".npz") and not f.startswith("yearly_") and ".tmp" not in f)


def images():
    meta = json.load(open(f"{DIR}/meta.json"))
    return meta, np.load(f"{DIR}/obs.npy", mmap_mode="r")


# ----- the fit -----

def select(meta, params, drop_years):
    ok = np.zeros(len(meta), bool)
    for i, m in enumerate(meta):
        ok[i] = (m["year"] not in drop_years and m["cloud"] < params["cloud"]
                 and not (params["skip_years"] and m["year"] in SKIP)
                 and (params["months"] is None or m["month"] in params["months"]))
    return ok


def histograms(meta, obs, ok, params, top):
    """Counts of wet and dry readings per level bin and pixel (bin 0 = highest sea)."""
    K = int(round((top - min(m["level"] for m in meta)) / STEP)) + 2
    npx = obs.shape[1]
    wet, dry = np.zeros((K, npx), "u2"), np.zeros((K, npx), "u2")
    for i in np.flatnonzero(ok):
        b = min(max(int((top - meta[i]["level"]) / STEP), 0), K - 1)
        row = np.asarray(obs[i])
        clear = (row & 1).astype(bool)
        if not params["snow"]:
            clear &= (row & 4) == 0
        w = (row & 2).astype(bool)
        wet[b] += clear & w
        dry[b] += clear & ~w
    return wet, dry


def fit(wet, dry, top, params, chunk=60000):
    """Ground height per pixel (m, +inf never wet, -inf always wet, nan unseen) and its range."""
    K, npx = wet.shape
    h = np.full(npx, np.nan, "f4")
    lo, hi = h.copy(), h.copy()
    s = params["smooth"]
    for a in range(0, npx, chunk):
        w = wet[:, a:a + chunk].astype("f4") * params["a_wet"]
        d = dry[:, a:a + chunk].astype("f4")
        n = w.shape[1]
        z = np.zeros((1, n), "f4")
        # k bins above the threshold are expected wet, the rest dry
        score = np.concatenate([z, np.cumsum(w, 0)]) + (d.sum(0)[None] - np.concatenate([z, np.cumsum(d, 0)]))
        if s:
            score = ndimage.uniform_filter1d(score, 2 * s + 1, axis=0, mode="nearest")
        best = score.max(0)
        first = score.argmax(0)
        last = K - score[::-1].argmax(0)
        k = (first + last) / 2
        near_best = score >= (best - params["tol"])[None]
        k_lo, k_hi = near_best.argmax(0), K - near_best[::-1].argmax(0)
        seen = (w.sum(0) + d.sum(0)) >= 5
        hh = top - k * STEP
        hh = np.where(k >= K - 0.5, -np.inf, np.where(k <= 0.5, np.inf, hh))
        h[a:a + n] = np.where(seen, hh, np.nan)
        lo[a:a + n] = np.where(seen, top - k_hi * STEP, np.nan)  # lowest ground height still near the best
        hi[a:a + n] = np.where(seen, top - k_lo * STEP, np.nan)
    return h, lo, hi


def spatial(h, lo, hi, near, sigma, wmin):
    """Pixels whose threshold is only known to within more than `wmin` metres take the Gaussian-weighted mean
    height of their confident neighbours (sigma pixels), kept inside their own range."""
    conf = np.isfinite(h) & ((hi - lo) <= wmin)
    g, c = np.zeros(near.shape, "f4"), np.zeros(near.shape, "f4")
    g[near], c[near] = np.where(conf, h, 0), conf
    gs, cs = ndimage.gaussian_filter(g, sigma)[near], ndimage.gaussian_filter(c, sigma)[near]
    est = np.clip(gs / np.maximum(cs, 1e-6), lo, hi)
    return np.where(~conf & np.isfinite(lo) & (cs > 0.02) & np.isfinite(h) & (np.abs(h) != np.inf), est, h)


def wrong(pred, truth):
    return float((pred != truth).sum() * PX_KM2)


# ----- the pass mark's reference numbers -----

def depth_split(years, wat_near, test_levels):
    """depth.py's split on the yearly masks, as engine/baseline2.py: predictions for each level."""
    lv = np.array([level[y] for y in years])
    stack = np.stack([wat_near[y] for y in years])
    o = np.argsort(-lv)
    lvs, ws = lv[o], stack[o].astype("i2")
    n = len(lvs)
    wa = np.vstack([np.zeros((1,) + ws.shape[1:], "i2"), np.cumsum(ws, 0)])
    db = (n - np.arange(n + 1))[:, None] - (ws.sum(0)[None] - wa)
    t = (wa + db).argmax(0)
    edges = np.concatenate([[lvs[0] + 0.1], (lvs[:-1] + lvs[1:]) / 2, [lvs[-1] - 0.1]])
    h = edges[t]
    h[ws.all(0)] = -np.inf
    h[~ws.any(0)] = np.inf
    return [h < L for L in test_levels]


def repro():
    near, wat = masks(2026)
    train = [y for y in GOOD if y in wat and y not in GAP]
    rows = []
    for y, split in zip(HELD, depth_split(train, wat, [level[y] for y in HELD])):
        ny = min(train, key=lambda a: abs(level[a] - level[y]))
        rows.append((y, round(wrong(wat[ny], wat[y]), 1), round(wrong(split, wat[y]), 1)))
        print(rows[-1], flush=True)
    good = [y for y in GOOD if y in wat]
    pairs = [(a, b, round(wrong(wat[a], wat[b]), 1)) for a, b in itertools.combinations(good, 2) if abs(level[a] - level[b]) <= 0.05]
    mean_split, floor = np.mean([r[2] for r in rows]), np.mean([p[2] for p in pairs])
    print(f"near {near.sum() * PX_KM2:.1f} km2; depth.py split {mean_split:.1f} (want {TODAY}), floor {floor:.1f} over "
          f"{len(pairs)} pairs (want {BEST}), copy-nearest {np.mean([r[1] for r in rows]):.1f}")


# ----- tuning on the other years -----

# the last two have a level gap like the held-out block (2015-2021 out): 0.45 and 0.7 m with no training image
FOLDS = [(1996, 1997, 1998), (1999, 2000, 2001), (2006, 2007, 2008), (2008, 2009, 2010), (2009, 2010, 2011)]


def cv_score(meta, obs, wat, near, params, top, cache):
    errs = []
    for test in FOLDS:
        drop = GAP | set(range(test[0] - 2, test[-1] + 3))
        key = (params["skip_years"], params["snow"], str(params["months"]), params["cloud"])
        if cache.get("key") != key:  # the counts depend on the filters only, not on the smoothing
            cache.clear()
            cache["key"] = key
        if test not in cache:
            cache[test] = histograms(meta, obs, select(meta, params, drop), params, top)
        wet, dry = cache[test]
        h, lo, hi = fit(wet, dry, top, params)
        if params["sigma"]:
            h = spatial(h, lo, hi, near, params["sigma"], params["wmin"])
        errs.append(float(np.mean([wrong(h < level[y], wat[y]) for y in test])))
    return errs


def cv():
    near, wat = masks(2014)
    meta, obs = images()
    top = np.ceil(max(m["level"] for m in meta) / STEP) * STEP
    # reference for the same folds: depth.py's split on the yearly masks
    ref = []
    for test in FOLDS:
        drop = GAP | set(range(test[0] - 2, test[-1] + 3))
        train = [y for y in GOOD if y in wat and y not in drop]
        ref.append(float(np.mean([wrong(p, wat[y]) for y, p in zip(test, depth_split(train, wat, [level[y] for y in test]))])))
    print("depth.py split per fold", [round(e, 1) for e in ref], "mean", round(np.mean(ref), 1), flush=True)
    log = {"folds": FOLDS, "depth_split": ref, "tries": []}
    cur = dict(START)
    cache = {}

    def run(p, label):
        t0 = time.time()
        e = cv_score(meta, obs, wat, near, p, top, cache)
        log["tries"].append({"label": label, "params": {k: v for k, v in p.items()}, "folds": e, "mean": float(np.mean(e))})
        print(f"{label:34s} {[round(x, 1) for x in e]} mean {np.mean(e):.2f}  ({time.time() - t0:.0f} s)", flush=True)
        return float(np.mean(e))

    best = run(cur, "start")
    # one factor at a time, in this order, keeping what helps
    for name, options in [("snow", [True]), ("skip_years", [True]), ("cloud", [40, 60]),
                          ("months", [(6, 7, 8, 9), (5, 6, 7, 8, 9, 10)]), ("smooth", [0, 1, 6, 12]),
                          ("a_wet", [0.8, 1.25]),
                          ("sigma", [2, 4, 8]), ("wmin", [0.1, 0.4]), ("tol", [1.0, 4.0])]:
        for o in options:
            trial = {**cur, name: o}
            s = run(trial, f"{name}={o}")
            if s < best - 0.05:
                best, cur = s, trial
    print("chosen", cur, "cv mean", round(best, 2))
    log["chosen"], log["cv_mean"] = cur, best
    json.dump(log, open("research/2026-12-17/kura_height_cv.json", "w"), indent=1)


# ----- the one scoring -----

def final(held=HELD, gap=GAP, dry=False):
    if not dry and os.path.exists(f"{DIR}/SCORED"):
        sys.exit("2017-2019 already scored once; the result is in " + OUT_JSON)
    me = os.path.abspath(__file__)
    if not dry and (subprocess.run(["git", "diff", "--quiet", "HEAD", "--", me]).returncode or
                    subprocess.run(["git", "ls-files", "--error-unmatch", me], capture_output=True).returncode):
        sys.exit("commit kura_height.py first")
    commit = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True).stdout.strip()
    near, wat = masks(2026)
    meta, obs = images()
    if on_disk() != json.load(open(f"{DIR}/prep.json"))["on_disk"]:  # a stale obs.npy would score a subset
        sys.exit("run prep again: image files changed since it ran")
    top = np.ceil(max(m["level"] for m in meta) / STEP) * STEP
    train = [y for y in GOOD if y in wat and y not in gap]
    base = depth_split(train, wat, [level[y] for y in held])
    results = {}
    # the verdict is the chosen variant; the same fit on every image is printed beside it, not used for it
    for name, params in [("chosen", PARAMS), ("every_image", {**PARAMS, "months": None, "cloud": 81, "skip_years": False})]:
        ok = select(meta, params, gap)
        wet, dr = histograms(meta, obs, ok, params, top)
        h, lo, hi = fit(wet, dr, top, params)
        del wet, dr
        if params["sigma"]:
            h = spatial(h, lo, hi, near, params["sigma"], params["wmin"])
        if name == "chosen" and not dry:
            np.save(f"{DIR}/height.npy", np.stack([h, lo, hi]))
        rows = []
        for y, b in zip(held, base):
            pred = h < level[y]  # unseen pixels (nan) are predicted dry
            inside = (lo <= level[y]) & (level[y] <= hi)  # the level sits inside the range of the pixel's threshold
            rows.append({"year": y, "level": level[y], "wrong_km2": round(wrong(pred, wat[y]), 1),
                         "depth_py_km2": round(wrong(b, wat[y]), 1),
                         "wrong_in_range_km2": round(float(((pred != wat[y]) & inside).sum() * PX_KM2), 1),
                         "range_km2": round(float(inside.sum() * PX_KM2), 1)})
        width = (hi - lo)[np.isfinite(h) & np.isfinite(lo) & np.isfinite(hi)]
        results[name] = {"held_out_mean_km2": round(float(np.mean([r["wrong_km2"] for r in rows])), 1), "rows": rows,
                         "params": params, "images_used": int(ok.sum()),
                         "pixels_never_wet_km2": round(float(np.isposinf(h).sum() * PX_KM2), 1),
                         "pixels_always_wet_km2": round(float(np.isneginf(h).sum() * PX_KM2), 1),
                         "pixels_unseen": int(np.isnan(h).sum()),
                         "median_range_m": round(float(np.median(width)), 3) if width.size else None}
        if name == "chosen" and not dry:
            open(f"{DIR}/SCORED", "w").write(commit + "\n")
    mean = results["chosen"]["held_out_mean_km2"]
    out = {"verdict": "PASS" if mean <= PASS else "FAIL", "held_out_mean_km2": mean, "pass_mark": PASS,
           "depth_py_mean_km2": round(float(np.mean([r["depth_py_km2"] for r in results["chosen"]["rows"]])), 1),
           "today": TODAY, "best": BEST, "variants": results,
           "images_listed": len(json.load(open(f"{DIR}/list.json"))), "images_in_table": len(meta),
           "failed_images": len(open(f"{DIR}/failed.txt").read().split()) if os.path.exists(f"{DIR}/failed.txt") else None,
           "level_series": "Global Water Monitor 10-day altimeter, lake000270.10d, linear in time",
           "near_px": int(near.sum()), "near_km2": round(float(near.sum() * PX_KM2), 1),
           "commit": commit, "date": datetime.now().strftime("%Y-%m-%d")}
    if dry:
        print(json.dumps(out)[:1500])
        return
    json.dump(out, open(OUT_JSON, "w"), indent=1)
    print(json.dumps(out, indent=1))


if __name__ == "__main__":
    {"repro": repro, "prep": consolidate, "cv": cv, "final": final,
     # code check on 2009-2011 with 2007-2021 left out; not a scoring
     "dry": lambda: final((2009, 2010, 2011), GAP | set(range(2007, 2014)), True)}[sys.argv[1]]()
