"""Consistency check of the 1995 water mask against the altimeter level. NOT an outside validation.

Both inputs are the project's own (Landsat masks, NASA altimetry), so this shows
whether 1995 sits where the other years say it should, not whether the
shoreline is right: a bias shared by all years would not show up.

Area = open-sea water (series.sea) inside a band, per year 1993-2026 (the years
that have a level). Three bands, all computed, the first declared primary
before any residual was read:
  fixed  : pixels within 5 km of ANY year's open-sea edge 1993-2026 and seen in
           every one of those years (the same ground each year)
  fixed_cf : same band without the seen-every-year restriction (unseen pixels
           carry last year's value, as series.py/frames.py do)
  own    : the 5 km band around each year's own shoreline (validate1995.py's
           band); moves with the shore, so area there barely depends on level
Fit area ~ level (linear and quadratic) without the test year, then report the
test year's residual in km2 and in units of the leave-one-out residual scatter
of all years, for 1995 (the baseline) and for 1998 and 2019 (checked against JRC).

Second part: 1995 against the project's own 1994 and 1996, in the 1995 band, on
pixels seen in both years: net area and where the differing pixels sit.

Run from the repo root: nice -n 19 uv run python -W ignore -m caspian.checks.validate1995_level
"""

import csv
import json

import numpy as np
from scipy import ndimage

from caspian.maps.series import H, PX_KM2, RES, W, YEARS, load, sea
from caspian.checks.validate import BAND_KM, band_and_edge, project_maps

OUT = "out/validate1995_level.json"
TEST = (1995, 1998, 2019)
REACH = BAND_KM * 1000 / RES
LEVEL = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
FIT_YEARS = [y for y in YEARS if y in LEVEL]


def edge_of(s):
    return s & ~ndimage.binary_erosion(s, border_value=1)


def design(x, degree):
    return np.vander(x, degree + 1)


def fit_predict(x, y, x0, degree):
    """Least squares on (x, y); prediction at x0 and its 95% prediction half-width."""
    from scipy import stats
    A = design(x, degree)
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    resid = y - A @ beta
    dof = len(x) - (degree + 1)
    s2 = float(resid @ resid / dof)
    a0 = design(np.array([x0]), degree)[0]
    cov = np.linalg.inv(A.T @ A)
    half = float(stats.t.ppf(0.975, dof) * np.sqrt(s2 * (1 + a0 @ cov @ a0)))
    return float(a0 @ beta), half, float(np.sqrt(s2))


def analyse(name, area):
    ys = np.array(FIT_YEARS)
    x = np.array([LEVEL[y] for y in ys])
    a = np.array([area[y] for y in ys])
    out = {"area_km2": {int(y): round(float(v), 1) for y, v in zip(ys, a)}}
    for degree, tag in ((1, "linear"), (2, "quadratic")):
        loo = {}
        for i, y in enumerate(ys):
            keep = np.arange(len(ys)) != i
            pred, half, sd = fit_predict(x[keep], a[keep], x[i], degree)
            loo[int(y)] = (a[i] - pred, half, sd, pred)
        scatter = float(np.sqrt(np.mean([v[0] ** 2 for v in loo.values()])))
        allfit = fit_predict(x, a, x[0], degree)[2]
        res = {"loo_rms_km2": round(scatter, 1), "in_sample_resid_sd_km2": round(allfit, 1), "test": {}}
        for y in TEST:
            r, half, sd, pred = loo[y]
            res["test"][y] = {"area_km2": round(float(a[list(ys).index(y)]), 1), "predicted_km2": round(float(pred), 1),
                              "resid_km2": round(float(r), 1), "resid_in_loo_rms": round(float(r / scatter), 2),
                              "pred_interval_95_halfwidth_km2": round(half, 1),
                              "fit_resid_sd_without_year_km2": round(sd, 1)}
        res["loo_resid_all_years_km2"] = {y: round(float(v[0]), 1) for y, v in loo.items()}
        res["rank_of_abs_resid_1995"] = 1 + int(sum(abs(v[0]) > abs(loo[1995][0]) for v in loo.values()))
        res["n_years"] = len(ys)
        out[tag] = res
        print(f"{name} {tag}: LOO rms {scatter:.1f} km2; " + "; ".join(
            f"{y}: area {res['test'][y]['area_km2']}, pred {res['test'][y]['predicted_km2']}, "
            f"resid {res['test'][y]['resid_km2']:+.1f} ({res['test'][y]['resid_in_loo_rms']:+.2f} rms, "
            f"PI +/-{res['test'][y]['pred_interval_95_halfwidth_km2']})" for y in TEST), flush=True)
    return out


def level_part():
    proj, seen = project_maps(set(FIT_YEARS))
    seas = {y: sea(proj[y]) for y in FIT_YEARS}
    union_edge = np.zeros((H, W), bool)
    seen_all = np.ones((H, W), bool)
    for y in FIT_YEARS:
        union_edge |= edge_of(seas[y]) & ~ndimage.binary_dilation(~seen[y])
        seen_all &= seen[y]
    fixed = ndimage.distance_transform_edt(~union_edge) <= REACH
    del union_edge
    print(f"fixed band {fixed.sum() * PX_KM2:.0f} km2; seen in every year {(fixed & seen_all).sum() / fixed.sum():.3f} of it", flush=True)
    areas = {"fixed": {}, "fixed_cf": {}, "own": {}}
    for y in FIT_YEARS:
        areas["fixed"][y] = (seas[y] & fixed & seen_all).sum() * PX_KM2
        areas["fixed_cf"][y] = (seas[y] & fixed).sum() * PX_KM2
        _, band, _ = band_and_edge(proj[y], seen[y])
        areas["own"][y] = (seas[y] & band).sum() * PX_KM2
    result = {"band_definition": {"fixed": "within 5 km of any year's open-sea edge 1993-2026, seen in every year",
                                  "fixed_cf": "same band, unseen pixels carried forward",
                                  "own": "5 km band around each year's own shoreline (validate1995.py)"},
              "fixed_band_km2": round(float(fixed.sum() * PX_KM2), 1),
              "fixed_seen_all_frac": round(float((fixed & seen_all).sum() / fixed.sum()), 4),
              "level_m": {y: LEVEL[y] for y in FIT_YEARS}}
    for k in areas:
        result[k] = analyse(k, areas[k])
    return result


def neighbours():
    years = (1994, 1995, 1996)
    proj, seen = project_maps(set(years))
    s95, band, edge95 = band_and_edge(proj[1995], seen[1995])
    seas = {y: sea(proj[y]) for y in years}
    rows = {}
    for other in (1994, 1996):
        both = seen[1995] & seen[other] & band
        a, b = proj[1995], proj[other]
        only95, onlyo = a & ~b & both, b & ~a & both
        d = only95 | onlyo
        bound = edge_of(seas[1995]) | edge_of(seas[other])
        near = ndimage.distance_transform_edt(~bound) <= 2  # 2 px = 120 m
        # a differing pixel is lagoon/inland if, in the year where it is water, it is not open sea
        wet_sea95 = only95 & seas[1995]
        wet_seao = onlyo & seas[other]
        lagoon = d & ~(wet_sea95 | wet_seao)
        edge_cls = d & ~lagoon & near
        other_cls = d & ~lagoon & ~near
        km = lambda m: round(float(m.sum() * PX_KM2), 2)
        rows[other] = {
            "band_km2": km(band), "band_seen_both_frac": round(float(both.sum() / band.sum()), 4),
            "water_1995_minus_other_km2": round(float(only95.sum() * PX_KM2 - onlyo.sum() * PX_KM2), 2),
            "only_in_1995_km2": km(only95), "only_in_other_km2": km(onlyo),
            "differing_total_km2": km(d), "sea_edge_within_120m_km2": km(edge_cls),
            "inland_or_lagoon_km2": km(lagoon), "open_sea_far_from_edge_km2": km(other_cls),
            "net_by_class_km2": {
                "sea_edge": round(float(((only95 & edge_cls).sum() - (onlyo & edge_cls).sum()) * PX_KM2), 2),
                "inland_or_lagoon": round(float(((only95 & lagoon).sum() - (onlyo & lagoon).sum()) * PX_KM2), 2),
                "open_sea_far": round(float(((only95 & other_cls).sum() - (onlyo & other_cls).sum()) * PX_KM2), 2)},
            "scenes": {y: int(np.load(f"out/masks/{y}.npz")["scenes"]) for y in (1994, 1995, 1996)},
            "seen_frac_grid": {y: round(float(seen[y].mean()), 4) for y in years},
        }
        print(other, rows[other], flush=True)
    return rows


def main():
    result = {"note": "consistency check on the project's own masks and altimeter level; not an outside validation",
              "level": level_part(), "vs_neighbour_years": neighbours()}
    json.dump(result, open(OUT, "w"), indent=1)
    print("wrote", OUT)


if __name__ == "__main__":
    main()
