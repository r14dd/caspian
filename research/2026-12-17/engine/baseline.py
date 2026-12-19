"""Kura window, 60 m existing masks: held-out-year error of (a) copying the nearest-level training year,
(b) depth.py-style per-pixel split fitted on training years. Scored inside 10 km of the 1995 sea."""
import csv, json, sys
import numpy as np
from scipy import ndimage
sys.path.insert(0, ".")
from caspian.maps.series import PX_KM2, load, sea
from caspian.maps.frames import REGIONS, window
level = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
SKIP = {2003, 2004, 2005, 2014}
wat, prev = {}, None
for y in range(1990, 2027):
    try: w, seen, _ = load(y)
    except FileNotFoundError: continue
    if prev is not None: w = np.where(seen, w, prev)
    wat[y] = prev = w
r, c = window(REGIONS[sys.argv[1] if len(sys.argv) > 1 else "kura"][1], 1)
near = (ndimage.distance_transform_edt(sea(wat[1995])) <= 10000 / 60)[r, c]
good = [y for y in sorted(level) if y in wat and y not in SKIP]
test = good[1::3]; train = [y for y in good if y not in test]
lv = np.array([level[y] for y in train]); stack = np.stack([wat[y][r, c] for y in train])
# per-pixel best split (depth.py rule) on training years
o = np.argsort(-lv); lvs, ws = lv[o], stack[o].astype("i2"); n = len(lvs)
wa = np.vstack([np.zeros((1,) + ws.shape[1:], "i2"), np.cumsum(ws, 0)])
db = (n - np.arange(n + 1))[:, None, None] - (ws.sum(0)[None] - wa)
t = (wa + db).argmax(0)
edges = np.concatenate([[lvs[0] + 0.1], (lvs[:-1] + lvs[1:]) / 2, [lvs[-1] - 0.1]])
h = edges[t]; h[ws.all(0)] = -np.inf; h[~ws.any(0)] = np.inf
out = {"test_years": test, "train_years": train, "rows": []}
for y in test:
    obs = wat[y][r, c]
    ny = min(train, key=lambda a: abs(level[a] - level[y]))
    copy = wat[ny][r, c]; split = h < level[y]
    e1 = float((copy != obs)[near].sum() * PX_KM2); e2 = float((split != obs)[near].sum() * PX_KM2)
    out["rows"].append({"year": y, "level": level[y], "nearest": ny, "copy_km2": round(e1, 1), "split_km2": round(e2, 1)})
    print(y, level[y], ny, round(e1, 1), round(e2, 1))
out["mean_copy_km2"] = round(np.mean([x["copy_km2"] for x in out["rows"]]), 1)
out["mean_split_km2"] = round(np.mean([x["split_km2"] for x in out["rows"]]), 1)
out["near_km2"] = round(float(near.sum() * PX_KM2), 1)
print({k: v for k, v in out.items() if k != "rows"})
json.dump(out, open(f"out/research/engine/baseline_{sys.argv[1] if len(sys.argv) > 1 else 'kura'}.json", "w"), indent=1)
