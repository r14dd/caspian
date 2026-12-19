"""An honest range for the seabed exposed around the whole Caspian, 1995 to 2026.

The figure is whole_area.py's: open sea in 1995, land in 2026, both seen (22,636 km2:
north 18,600, middle 1,131, south 2,905). Wind moves the waterline in the flat north,
so the figure gets a range. RULES, fixed before the full run; none changes after the
numbers are seen.

1. For each year 1993-2026, whole_area.vote(root, year). The packed water and seen
   bits are cached under out/whole/votes/ (keyed on root and the year's list file).
   One year in memory at a time. 1995, 2021 and 2026 are always loaded.
2. Zone = union of the 1995 and 2026 open seas, minus the Kara-Bogaz-Gol box. A year
   that saw under 95% of the zone is dropped (1995 and 2026 stay). Common mask = zone
   pixels seen in every kept year. Its share of the exposed area is reported, overall
   and per basin (basins split at 44.5 N and 40.3 N as in whole_area.py).
3. Per basin, water area A(y) inside the common mask, fitted against the yearly
   sea level with a quadratic: residual sd s = sqrt(RSS / (n - 3)). The level is
   data/level.csv, the June-September mean of the NASA GWM altimeter track (level.py).
   s holds wind, which images happened to be clear, and sensor changes together.
   Reported with R2, the residuals of 1995 and 2026, and n.
4. Random half-range = 1.96 * sqrt(2) * s / (share of that basin's exposed area
   inside the common mask).
5. Bias half-range = 60 m * the basin's edge length from out/whole/check_2021.json:
   one pixel of DIFFERENT bias between the two years. The whole-sea bias is the sum of
   the basins. The whole-sea random part comes from the same fit on the whole sea, not
   from adding basins. Half-range = random + bias, added linearly.
6. Reported apart, not folded in: (a) km2 that is land in 1995 and open sea in 2026,
   both seen, outside the box. The sea fell, so this should be near zero: a direct look
   at noise (a lagoon that joins the sea also lands here). (b) Exposed minus (a), the
   net figure. (c) The block unseen in 1995, filled from 1994 and 1996 (water in both),
   and how much of it is land in 2026: seabed the figure leaves out. Taken literally
   inside the zone it is empty (an unseen pixel is not water in 1995, so it is in the
   zone only if it is water in 2026), so it is also taken outside the zone; both are
   printed. (d) Share of the 1995-to-2021 exposed area that WorldCover 2021 calls
   herbaceous wetland (class 90), i.e. reeds, per basin, of pixels WorldCover covers.
7. VERDICT. A figure goes on the page with its range only if half-range <= 25% of the
   figure, the fit's R2 >= 0.8, and the common mask holds >= 80% of the exposed area.
   Applied to the whole sea and to each basin. A basin that fails gets no number; if
   the whole sea fails, it is not shown.

Run from the repo root (the full run reads out/whole_cloud, never writes into it):
nice -n 19 uv run --frozen python -W ignore -m caspian.whole.whole_range out/whole_cloud
A trial on a few years needs --out and --votes elsewhere: --years 1993-1999 --out X --votes Y.
--self-test checks the fit on planted scatter.
"""

import argparse
import hashlib
import json
import os
import resource
import sys
import time

import numpy as np

from caspian.whole.whole import H, PX_KM2, W
from caspian.whole.whole_area import open_sea, rows_at, vote
from caspian.whole.whole_check import KBG, in_box

START, END, WC_YEAR = 1995, 2026, 2021
MIN_SEEN, PIXEL_M, WETLAND = .95, 60, 90
MAX_HALF, MIN_R2, MIN_SHARE = .25, .8, .8
NAMES = ("north", "middle", "south", "whole")
OUT, VOTES = "out/whole/range_1995_2026.json", "out/whole/votes"


def parse_years(text):
    out = set()
    for part in text.split(","):
        a, _, b = part.partition("-")
        out |= set(range(int(a), int(b or a) + 1))
    return sorted(out)


def get(root, votes, year, built):
    """(water, seen) of a year from the cache; rebuilt if the list file or root changed."""
    key = hashlib.sha1(os.path.abspath(root).encode() + b"\0" + open(f"{root}/lists/{year}.csv", "rb").read()).hexdigest()
    path = f"{votes}/{os.path.basename(os.path.normpath(root))}_{year}.npz"
    if os.path.exists(path):
        z = np.load(path)
        if str(z["key"]) == key:
            return [np.unpackbits(z[k], count=H * W).reshape(H, W).view(bool) for k in ("water", "seen")]
    t = time.time()
    w, s = vote(root, year)  # a scene file still missing raises: never a vote on what has arrived
    os.makedirs(votes, exist_ok=True)
    np.savez_compressed(path[:-4] + ".tmp.npz", key=key, water=np.packbits(w), seen=np.packbits(s))
    os.replace(path[:-4] + ".tmp.npz", path)
    built[year] = round(time.time() - t, 1)
    print(f"  {year}: voted in {built[year]}s", file=sys.stderr, flush=True)
    return w, s


def by_basin(basin, mask, step=2000):
    """km2 of a mask in north, middle, south and all three (in row bands: bincount copies to int64)."""
    n = np.zeros(3)
    for r in range(0, H, step):
        n += np.bincount(basin[r:r + step][mask[r:r + step]], minlength=3)
    return np.append(n, n.sum()) * PX_KM2


def fit(level, area):
    """Quadratic of area on level (centred); s uses n - 3 degrees of freedom."""
    a, n = np.asarray(area, float), len(area)
    if n <= 3:
        return {"n": n, "s": None, "r2": None, "res": None}
    x = np.asarray(level, float) - np.mean(level)
    res = a - np.polyval(np.polyfit(x, a, 2), x)
    rss = float(res @ res)
    return {"n": n, "s": float(np.sqrt(rss / (n - 3))), "r2": 1 - rss / float(((a - a.mean()) ** 2).sum()), "res": res}


def self_test():
    rng, planted = np.random.default_rng(7), 150.0
    for n in (8, 34):
        lv = np.linspace(-28.5, -25.9, n)
        truth = 3e5 + 8500 * (lv - lv.mean()) + 400 * (lv - lv.mean()) ** 2
        fits = [fit(lv, truth + rng.normal(0, planted, n)) for _ in range(2000)]
        s = np.sqrt(np.mean([f["s"] ** 2 for f in fits]))
        by_n = np.sqrt(np.mean([f["res"] @ f["res"] / n for f in fits]))  # the wrong divisor
        print(f"n={n}: planted {planted}, recovered {s:.1f} ({s / planted - 1:+.1%}); divisor n would give {by_n:.1f}")
        assert abs(s / planted - 1) <= .15
        if n == 8:
            assert abs(by_n / planted - 1) > .15, "the test could not tell n from n - 3"
    print("self-test ok")


def verdict(fig, half, r2, share):
    why = []
    if half is None:
        why.append("too few years for a fit")
    else:
        if half > MAX_HALF * fig:
            why.append(f"half-range {half / fig:.0%} of the figure, over {MAX_HALF:.0%}")
        if r2 < MIN_R2:
            why.append(f"R2 {r2:.2f} under {MIN_R2}")
    if share < MIN_SHARE:
        why.append(f"common mask holds {share:.0%} of the exposed area, under {MIN_SHARE:.0%}")
    return not why, why


def main():
    p = argparse.ArgumentParser()
    p.add_argument("root", nargs="?")
    p.add_argument("--years", default="1993-2026")
    p.add_argument("--out")
    p.add_argument("--votes", default=VOTES)
    p.add_argument("--self-test", action="store_true")
    a = p.parse_args()
    if a.self_test:
        return self_test()
    if a.root is None or (a.out is None and a.years != "1993-2026"):
        p.error("a root is needed, and a trial on a few years needs --out")
    root, out_path, built, t0 = a.root, a.out or OUT, {}, time.time()
    years = sorted(set(parse_years(a.years)) | {START, WC_YEAR, END})
    level = {int(l.split(",")[0]): float(l.split(",")[1]) for l in list(open("data/level.csv"))[1:]}
    edge = {k: v["edge_km"] for k, v in json.load(open("out/whole/check_2021.json"))["basins"].items()}
    km = lambda v: [round(float(x), 1) for x in v]

    rr = np.arange(H)[:, None]
    basin = (rr >= rows_at(44.5)).astype("u1") + (rr >= rows_at(40.3))
    kbg = in_box(KBG, (0, H, 0, W))
    sea_a, sea_b = open_sea(get(root, a.votes, START, built)[0]), open_sea(get(root, a.votes, END, built)[0])
    zone = (sea_a | sea_b) & ~kbg
    zone_n, common, seen_share, kept = np.count_nonzero(zone), zone.copy(), {}, []
    for y in years:  # pass 1: how much of the zone each year saw, and the common mask
        s = get(root, a.votes, y, built)[1]
        seen_share[y] = np.count_nonzero(s & zone) / zone_n
        if seen_share[y] >= MIN_SEEN or y in (START, END):
            common &= s
            kept.append(y)
    area = np.array([by_basin(basin, get(root, a.votes, y, built)[0] & common) for y in kept])  # pass 2

    w_a, s_a = get(root, a.votes, START, built)
    w_b, s_b = get(root, a.votes, END, built)
    ex = sea_a & ~w_b & s_a & s_b
    ex_km, ex_common = by_basin(basin, ex), by_basin(basin, ex & common)
    share = ex_common / ex_km
    gained = by_basin(basin, sea_b & ~kbg & ~w_a & s_a & s_b)  # (a)
    unseen = ~s_a
    fill = np.ones((H, W), bool)
    for y in (START - 1, START + 1):
        w, s = get(root, a.votes, y, built)
        fill &= w & s
    gap = unseen & fill & ~kbg
    extras = {"a_land_1995_open_sea_2026_km2": km(gained), "b_net_exposed_km2": km(ex_km - gained),
              "c_zone_unseen_1995_km2": km(by_basin(basin, zone & unseen)),
              "c_unseen_1995_water_1994_and_1996_km2": km(by_basin(basin, gap)),
              "c_unseen_1995_filled_land_2026_km2": km(by_basin(basin, gap & s_b & ~w_b)),
              "c_literal_in_zone_km2": km(by_basin(basin, zone & gap & s_b & ~w_b)),
              "water_vote_where_unseen_1995_px": int(np.count_nonzero(w_a & unseen))}
    del fill, gap, unseen, w_a, w_b, s_a, s_b, ex
    w21, s21 = get(root, a.votes, WC_YEAR, built)
    w_a, s_a = get(root, a.votes, START, built)
    ex21 = sea_a & ~w21 & s_a & s21
    wc = np.load("out/whole/worldcover_2021.npy", mmap_mode="r")
    covered, wet = by_basin(basin, ex21 & (wc != 0)), by_basin(basin, ex21 & (wc == WETLAND))
    extras["d_exposed_1995_2021_km2"] = km(by_basin(basin, ex21))
    extras["d_herbaceous_wetland_share_of_covered"] = [round(float(x), 3) for x in wet / covered]

    lv = [level[y] for y in kept]
    fits = [fit(lv, area[:, i]) for i in range(4)]
    bias = np.array([PIXEL_M / 1000 * edge[k] for k in NAMES[:3]])
    bias = np.append(bias, bias.sum())
    rng_out = {}
    for i, k in enumerate(NAMES):
        f, fig = fits[i], float(ex_km[i])
        rand = None if f["s"] is None else 1.96 * np.sqrt(2) * f["s"] / share[i]
        half = None if rand is None else rand + bias[i]
        ok, why = verdict(fig, half, f["r2"], share[i])
        rng_out[k] = {"exposed_km2": round(fig, 1), "common_mask_share": round(float(share[i]), 3),
                      "n_years": f["n"], "s_km2": None if f["s"] is None else round(f["s"], 1),
                      "r2": None if f["r2"] is None else round(f["r2"], 3),
                      "resid_1995_km2": None if f["res"] is None else round(float(f["res"][kept.index(START)]), 1),
                      "resid_2026_km2": None if f["res"] is None else round(float(f["res"][kept.index(END)]), 1),
                      "random_half_km2": None if rand is None else round(float(rand), 1), "bias_half_km2": round(float(bias[i]), 1),
                      "half_range_km2": None if half is None else round(float(half), 1),
                      "show": ok, "fail": why, "range_km2": [round(fig - half), round(fig + half)] if ok else None}
    ref = json.load(open("out/whole/area_1995_2026.json")) if os.path.exists("out/whole/area_1995_2026.json") else None
    res = {"root": root, "level": "data/level.csv, June-September mean altimeter level (level.py)",
           "years_kept": kept, "years_dropped": {y: round(seen_share[y], 3) for y in years if y not in kept},
           "zone_km2": round(zone_n * PX_KM2, 1), "common_mask_km2": round(np.count_nonzero(common) * PX_KM2, 1),
           "range": rng_out, "extras": extras,
           "exposed_matches_area_json": None if ref is None else bool(np.allclose(
               km(ex_km), [ref["by_basin"][k]["exposed"] for k in NAMES[:3]] + [ref["exposed_km2"]], atol=.15)),
           "vote_build_seconds": built, "total_seconds": round(time.time() - t0),
           "peak_rss_gb": round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1e9, 2)}
    print(json.dumps(res, indent=1))
    json.dump(res, open(out_path, "w"), indent=1)


if __name__ == "__main__":
    main()
