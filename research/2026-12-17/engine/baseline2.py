"""Kura window, existing 60 m masks, scored on 1995-sea pixels within 10 km of the 1995 shore.
Contiguous held-out block; copy-nearest-level and depth.py split vs same-level floor."""
import csv, itertools, json, sys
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
reg = sys.argv[1] if len(sys.argv) > 1 else "kura"
r, c = window(REGIONS[reg][1], 1)
s95 = sea(wat[1995])
near = (s95 & (ndimage.distance_transform_edt(s95) <= 10000 / 60))[r, c]
good = [y for y in sorted(level) if y in wat and y not in SKIP]
test = [2017, 2018, 2019]; gapyrs = set(range(2015, 2022))
train = [y for y in good if y not in gapyrs]
err = lambda a, b: float((a != b)[near].sum() * PX_KM2)
lv = np.array([level[y] for y in train]); stack = np.stack([wat[y][r, c] for y in train])
o = np.argsort(-lv); lvs, ws = lv[o], stack[o].astype("i2"); n = len(lvs)
wa = np.vstack([np.zeros((1,) + ws.shape[1:], "i2"), np.cumsum(ws, 0)])
db = (n - np.arange(n + 1))[:, None, None] - (ws.sum(0)[None] - wa)
t = (wa + db).argmax(0)
edges = np.concatenate([[lvs[0] + 0.1], (lvs[:-1] + lvs[1:]) / 2, [lvs[-1] - 0.1]])
h = edges[t]; h[ws.all(0)] = -np.inf; h[~ws.any(0)] = np.inf
rows = []
for y in test:
    ny = min(train, key=lambda a: abs(level[a] - level[y]))
    rows.append({"year": y, "level": level[y], "nearest": ny, "dlevel": round(abs(level[ny] - level[y]), 2),
                 "copy_km2": round(err(wat[ny][r, c], wat[y][r, c]), 1), "split_km2": round(err(h < level[y], wat[y][r, c]), 1)})
    print(rows[-1])
floor = [(a, b, round(err(wat[a][r, c], wat[b][r, c]), 1)) for a, b in itertools.combinations(good, 2) if abs(level[a] - level[b]) <= 0.05]
print("same-level pairs (|dL|<=0.05):", floor)
out = {"region": reg, "test": test, "excluded": sorted(gapyrs), "rows": rows, "floor_pairs": floor,
       "near_km2": round(float(near.sum() * PX_KM2), 1),
       "mean_copy": round(np.mean([x["copy_km2"] for x in rows]), 1), "mean_split": round(np.mean([x["split_km2"] for x in rows]), 1),
       "mean_floor": round(np.mean([f[2] for f in floor]), 1)}
print({k: v for k, v in out.items() if k not in ("rows", "floor_pairs")})
json.dump(out, open(f"out/research/engine/baseline2_{reg}.json", "w"), indent=1)
