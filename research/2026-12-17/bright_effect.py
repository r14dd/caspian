"""Does missed bright cloud (index > 0 at green >= 0.3) change the published 1995 and 2026 maps?

Same scenes and vote as series.py, both rules from the same reads, nothing
published is touched. Years between are not rebuilt: unseen pixels keep the
stored previous year. Run from the repo root: uv run python -W ignore
research/2026-12-17/bright_effect.py
"""
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer
from pystac_client import Client
from scipy import ndimage

from caspian.maps import series as s
from caspian.maps.frames import NEAR_KM, REGIONS, window
from caspian.checks.validate import project_maps


def one(item):
    for attempt in range(4):
        try:
            qa, g, w = (s.read(planetary_computer.sign(item.assets[b].href)) for b in ("qa_pixel", "green", "swir16"))
            break
        except Exception as e:
            err = e
    else:
        raise RuntimeError(f"{item.id}: {err}")
    clear = (qa != 0) & ((qa & s.QA_BAD) == 0) & (g > 0) & (w > 0)
    g, w = g.astype("f4") * 2.75e-5 - 0.2, w.astype("f4") * 2.75e-5 - 0.2
    index = (g - w) / np.maximum(g + w, 1e-6) > 0
    water = clear & (index | ((qa & 128) != 0))
    return item.id, water, clear, clear & index & (g >= s.BRIGHT)


cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
before, _ = project_maps({1994, 1995, 2025, 2026})
new, out = {}, {}
for y in (1995, 2026):
    v = {k: np.zeros((s.H, s.W), "u1") for k in ("w0", "c0", "w1", "c1")}
    items, n = s.pick(cat, y), 0
    with ThreadPoolExecutor(3) as pool:
        for sid, w, c, b in pool.map(one, items):
            v["w0"] += w; v["c0"] += c; v["w1"] += w & ~b; v["c1"] += c & ~b; n += 1
    old = np.where(v["c0"] > 0, v["w0"] * 2 > v["c0"], before[y - 1])
    new[y] = np.where(v["c1"] > 0, v["w1"] * 2 > v["c1"], before[y - 1])
    out[y] = {"scenes": n, "old_rule_pixels_differing_from_stored": int((old != before[y]).sum()),
              "pixels_changed_by_fix": int((old != new[y]).sum())}
    print(y, out[y], flush=True)


def exposed(a, b):
    sea = s.sea(a)
    near = ndimage.distance_transform_edt(sea) <= NEAR_KM * 1000 / s.RES
    e = sea & near & ~b
    return {r: round(float(e[window(REGIONS[r][1], 1)].sum() * s.PX_KM2), 1) for r in REGIONS}


out["published_km2"], out["with_fix_km2"] = exposed(before[1995], before[2026]), exposed(new[1995], new[2026])
print(out["published_km2"], out["with_fix_km2"], sep="\n")
json.dump(out, open("research/2026-12-17/bright_effect.json", "w"), indent=1)
