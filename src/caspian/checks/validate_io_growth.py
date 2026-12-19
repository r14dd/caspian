"""Where does the growing gap against Impact Observatory (IO) annual land cover sit?

Hypothesis tested (not assumed): the extra IO water is ground the project says
dried recently. For each year 2017-2023, every pixel that IO calls water and the
project calls land (and the project saw that year, and IO has data) is put in one
class:
  i_sea_*    the project called it open-sea water in 1995 (exposed seabed)
  i_inland_* the project called it water in 1995 but not open sea (lagoon, lake)
  iii_*      the project called it water in some year 1990..y but not in 1995
  ii_never   the project never called it water in 1990..y
Classes i, i_inland and iii are split by age: years since the pixel's current dry
run began: age = y - (last year the project called it water) - 1, so age 0 means
it was last water in year y-1. Bins 0-1, 2-3, 4-7, 8+.
Water maps carry unseen pixels forward from the last seen year, as series.py does.

For each class the project-land area in it (the denominator) is reported too, so
the share of that ground IO calls water can be read: km2 alone cannot separate
"IO lags the retreat" from "there is simply more recently dried ground".

Three domains, all computed:
  band : 5 km band around each year's open-sea edge, IO valid, project seen
         (the validate.py domain; its proj_only/prod_only must be reproduced)
  grid : the whole grid where IO has data and the project saw that year
  common : whole-grid pixels where IO has data and the project saw in all 7 years

Run from the repo root: nice -n 19 uv run python -W ignore -m caspian.checks.validate_io_growth
"""

import json

import numpy as np

from caspian.maps.series import H, PX_KM2, W, YEARS, load, sea
from caspian.checks.validate import CACHE, band_and_edge

OUT = "out/validate_io_growth.json"
IO_YEARS = list(range(2017, 2024))
BINS = [(0, 1), (2, 3), (4, 7), (8, 999)]
BIN_NAMES = ["0-1", "2-3", "4-7", "8+"]
NAMES = ([f"i_sea_{b}" for b in BIN_NAMES] + [f"i_inland_{b}" for b in BIN_NAMES]
         + [f"iii_other_{b}" for b in BIN_NAMES] + ["ii_never"])
NEVER = len(NAMES) - 1


def km(n):
    return round(float(n) * PX_KM2, 1)


def classify(w95, s95, last, y):
    """Class index per pixel (project land assumed); -1 where not meaningful."""
    age = y - last.astype("i4") - 1
    ab = np.zeros((H, W), "i1")
    for k, (lo, hi) in enumerate(BINS):
        ab[(age >= lo) & (age <= hi)] = k
    ever = last > 0
    cls = np.full((H, W), NEVER, "i1")
    cls[ever & ~w95] = 8 + ab[ever & ~w95]
    cls[ever & w95 & ~s95] = 4 + ab[ever & w95 & ~s95]
    cls[ever & w95 & s95] = ab[ever & w95 & s95]
    return cls


def main():
    codes = json.load(open("out/validate.json"))["classes"]["io-lulc"]
    water_code, nodata = codes["water_code"], codes["nodata"]
    io_valid = {y: np.load(f"{CACHE}/io-lulc_{y}.npy") != nodata for y in IO_YEARS}
    result = {"age": "age = y - last_water_year - 1; last_water_year = last year <= y the project called the pixel water "
                     "(unseen years carry forward); age 0 = dried in year y-1",
              "classes": NAMES, "sign": "net = proj_only - prod_only", "years": {}}
    seen_all = np.ones((H, W), bool)
    last = np.zeros((H, W), "i2")  # last year called water; 0 = never
    prev = w95 = s95 = None
    seen_by = {}
    for y in YEARS:
        if y > IO_YEARS[-1]:
            break
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        last[w] = y
        if y == 1995:
            w95 = w.copy()
            s95 = sea(w)
        if y in IO_YEARS:
            seen_by[y] = seen
            seen_all &= seen
    common = seen_all.copy()
    for y in IO_YEARS:
        common &= io_valid[y]
    result["common_domain_frac_grid"] = round(float(common.mean()), 4)

    # second pass: need last-water as of each year, so rerun the loop and classify on the way
    last[:] = 0
    prev = None
    for y in YEARS:
        if y > IO_YEARS[-1]:
            break
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        last[w] = y
        if y not in IO_YEARS:
            continue
        io = np.load(f"{CACHE}/io-lulc_{y}.npy")
        io_w, valid = io == water_code, io != nodata
        del io
        _, band, _ = band_and_edge(w, seen)
        cls = classify(w95, s95, last, y)
        domains = {"band": band & valid & seen, "grid": valid & seen, "common": common}
        entry = {}
        for dname, dom in domains.items():
            land = dom & ~w
            sel = land & io_w
            n_den = np.bincount(cls[land].astype("i4"), minlength=len(NAMES))
            n_io = np.bincount(cls[sel].astype("i4"), minlength=len(NAMES))
            proj_only = int((dom & w & ~io_w).sum())
            prod_only = int(sel.sum())
            e = {"proj_only_km2": km(proj_only), "prod_only_km2": km(prod_only),
                 "net_km2": km(proj_only - prod_only),
                 "domain_km2": km(dom.sum()),
                 "io_water_km2": km((dom & io_w).sum()), "project_water_km2": km((dom & w).sum()),
                 "classes_km2": {n: km(v) for n, v in zip(NAMES, n_io)},
                 "project_land_km2": {n: km(v) for n, v in zip(NAMES, n_den)},
                 "io_share_of_project_land": {n: (round(float(a / b), 4) if b else None)
                                              for n, a, b in zip(NAMES, n_io, n_den)}}
            e["i_sea_km2"] = km(n_io[0:4].sum())
            e["i_inland_km2"] = km(n_io[4:8].sum())
            e["iii_other_km2"] = km(n_io[8:12].sum())
            e["ii_never_km2"] = km(n_io[NEVER])
            e["check_sum_classes_km2"] = km(n_io.sum())
            entry[dname] = e
            print(y, dname, "proj_only", e["proj_only_km2"], "prod_only", e["prod_only_km2"], "net", e["net_km2"],
                  "i_sea", e["i_sea_km2"], "i_inland", e["i_inland_km2"], "iii", e["iii_other_km2"],
                  "ii_never", e["ii_never_km2"], flush=True)
        result["years"][y] = entry
        del cls, io_w, valid
    json.dump(result, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
