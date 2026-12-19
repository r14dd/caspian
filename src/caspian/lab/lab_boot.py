"""Export the per-block counts and the stored bootstrap of the 2018 -> 2026 hindcast, for site/lab.

Rebuilds candidate 3ra_clean with forecast.py's own functions, exactly as export_hindcast does,
but writes only site/lab/boot.json: no cache, no png, no site/hindcast.json, no report.
Any attempt by forecast.py to write a cache file (np.savez) aborts the run.
Run from the repo root:  PYTHONDONTWRITEBYTECODE=1 nice -n 19 uv run --no-sync python -m caspian.lab.lab_boot
"""

import json
import os

import numpy as np

OUT_PATH = "site/lab/boot.json"


def no_write(*a, **k):
    raise RuntimeError("forecast.py tried to write a cache file; aborting so nothing existing changes")


np.savez = no_write  # the cache writers in forecast.py call np.savez; they are never needed here

from caspian.future import forecast as F  # noqa: E402  (loads the yearly masks; module level only reads)

o, t = 2018, 2026
rates = F.edge_rates(sorted({y for y in F.GOOD if y >= 1996 and F.refs_for(y)} | {o}))
F.build_pairs(rates, F.RETEST_SIZE)
delta = F.level[o] - F.level[t]
s0 = F.seas[o]
dom = s0 & F.near
obs = dom & ~F.water[t]
idx, f = F.features(o, rates[o], F.RETEST_SIZE)
k = F.k_per_metre(o)
a_est = k * delta / F.PX_KM2
m, info = F.train(o, F.FEAT_HIST, need_refl=True, use_refl=True)
prob = m.predict_proba(F.matrix(f, delta, F.FEAT_HIST, F.refl_at(o, idx)))[:, 1]
raw = F.top_k(idx, prob, a_est)
pred = F.clean(raw, s0)

# the same scoring set-up as score_test: active blocks = blocks with any scored pixel
zone = np.ones((F.H, F.W), bool)
obs_line = F.boundary(s0 & F.water[t])
dist_to_obs_line = (F.ndimage.distance_transform_edt(~obs_line) * F.RES).astype("f4").ravel()
active = (F.ndimage.distance_transform_edt(~obs) * F.RES) <= F.ACTIVE_M
dom_idx = np.flatnonzero(dom.ravel())
act = np.flatnonzero(np.bincount(F.BLOCK_ID[dom_idx], None, F.NB) > 0)
cw = F.boot_weights(act, np.random.default_rng(42))
st = F.block_stats(pred, obs, dom, s0, t, active, dist_to_obs_line, zone)["coast"]
point = F.metrics(st.sum(1))
boot_f1 = F.metrics(st @ cw.T)["f1"]
lo, hi = (float(np.nanpercentile(boot_f1, q)) for q in (2.5, 97.5))
f1 = float(point["f1"])

# the numbers the page already shows must come out unchanged
assert round(f1, 3) == 0.685, f"point F1 {f1:.4f} does not round to 0.685"
assert (round(lo, 3), round(hi, 3)) == (0.625, 0.737), f"interval {lo:.4f}, {hi:.4f} is not 0.625, 0.737"
pub = json.load(open("site/hindcast.json"))  # read only
assert [round(lo, 3), round(hi, 3)] == pub["f1_interval"] and round(f1, 3) == pub["f1"]
tp, fp, fn = (float(x) for x in st[:3].sum(1))
for key, val in (("hit_km2", tp), ("false_alarm_km2", fp), ("miss_km2", fn)):
    assert round(val * F.PX_KM2, 1) == pub["by_region"]["coast"][key], key

rows, cols = np.divmod(act, F.NBC)
out = {
    "origin_year": o, "target_year": t, "candidate": "3ra_clean", "statistic": "coast",
    "block_px": F.BLOCK, "px_m": F.RES, "px_km2": F.PX_KM2, "block_km": F.BLOCK * F.RES / 1000,
    "nboot": F.NBOOT, "seed": 42, "n_blocks": int(len(act)),
    "point_f1": round(f1, 5), "f1_ci95": [round(lo, 5), round(hi, 5)],
    "hit_px": int(tp), "false_alarm_px": int(fp), "miss_px": int(fn),
    "boot_f1": [round(float(x), 5) for x in boot_f1],
    "blocks": {"row": rows.astype(int).tolist(), "col": cols.astype(int).tolist(),
               "hit": st[0, act].astype(int).tolist(), "false_alarm": st[1, act].astype(int).tolist(),
               "miss": st[2, act].astype(int).tolist()},
    "features": F.FEAT_HIST + ["ln_green", "ln_red", "ln_nir", "ln_green_minus_ln_red", "ln_red_minus_ln_nir"],
}
os.makedirs("site/lab", exist_ok=True)
json.dump(out, open(OUT_PATH, "w"), separators=(",", ":"))
F.log("boot export", out["point_f1"], out["f1_ci95"], "blocks", out["n_blocks"],
      "zero-count blocks", int(((st[:3, act].sum(0)) == 0).sum()))
