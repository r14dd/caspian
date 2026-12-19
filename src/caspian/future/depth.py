"""Seabed height map of the shelf the sea has uncovered, from our own data.

Every year gives a sea level and a wet/dry flag per pixel. For each pixel that
changed at least once, find the level that best splits its wet years from its
dry years: that is the height of the ground there. Output: out/depth.npy
(float32 metres, NaN where unknown), plus a check of how well the map
reproduces each year's water.
"""

import csv

import numpy as np

from caspian.maps.series import H, PX_KM2, W, load

level = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
SKIP = {2003, 2004, 2014}  # thin or suspect years, see LIMITS.md


def stack():
    years, prev, layers = [], None, []
    for y in sorted(level):
        try:
            w, seen, _ = load(y)
        except FileNotFoundError:
            continue
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        if y not in SKIP:
            years.append(y)
            layers.append(w)
    return years, np.stack(layers)


def main():
    years, wet = stack()
    lv = np.array([level[y] for y in years])
    order = np.argsort(-lv)  # highest sea first
    lv, wet = lv[order], wet[order]
    n = len(lv)

    changed = wet.any(0) & ~wet.all(0)
    w = wet[:, changed].astype("i2")  # n x pixels
    # split t: wet for the t highest levels, dry below. score = years it gets right
    wet_above = np.vstack([np.zeros((1, w.shape[1]), "i2"), np.cumsum(w, 0)])
    dry_below = (n - np.arange(n + 1))[:, None] - (w.sum(0)[None, :] - wet_above)
    score = wet_above + dry_below
    t = score.argmax(0)
    # ground height: between the lowest level still wet and the highest level dry
    edges = np.concatenate([[lv[0] + 0.1], (lv[:-1] + lv[1:]) / 2, [lv[-1] - 0.1]])
    depth = np.full((H, W), np.nan, "f4")
    # a pixel wet (or dry) in all but two years is noise, not a moving shoreline
    wet_years = w.sum(0)
    h = edges[t].astype("f4")
    h[wet_years >= n - 2] = -np.inf
    h[wet_years <= 2] = np.nan
    depth[changed] = h
    depth[wet.all(0)] = -np.inf  # always under water: deeper than we have seen
    np.save("out/depth.npy", depth)

    fit = score.max(0) / n
    print(f"{len(years)} years, levels {lv.max():.2f} to {lv.min():.2f} m")
    print(f"pixels that changed: {changed.sum() * PX_KM2:.0f} km2; years explained per pixel: mean {fit.mean():.0%}, "
          f"under 80%: {(fit < 0.8).mean():.0%}")
    always_wet = np.isneginf(depth)
    print("year level  mapped_km2  modelled_km2  wrong_km2")
    for i in np.argsort(years):
        y = years[i]
        k = list(order).index(i)
        model = always_wet | (np.nan_to_num(depth, nan=np.inf) < lv[k])
        print(y, f"{lv[k]:.2f}", f"{wet[k].sum() * PX_KM2:9.0f}", f"{model.sum() * PX_KM2:9.0f}",
              f"{(model != wet[k]).sum() * PX_KM2:7.0f}")


if __name__ == "__main__":
    main()
