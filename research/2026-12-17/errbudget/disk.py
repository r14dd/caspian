"""Error budget parts measurable from masks on disk. Run from caspian repo root."""
import csv, json
import numpy as np
from scipy import ndimage
from caspian.maps.series import H, W, PX_KM2, RES, YEARS, load, sea
from caspian.checks.validate import project_maps

OUT = "out/research/errbudget/disk.json"
LEVEL = {int(r["year"]): float(r["level_m_egm2008"]) for r in csv.DictReader(open("data/level.csv"))}
years = [y for y in YEARS]
proj, seen = project_maps(set(years))
seas = {}
res = {}
km = lambda m: round(float(m.sum() * PX_KM2), 1)
s95 = sea(proj[1995]); w26 = proj[2026]; s26 = sea(w26)
near = ndimage.distance_transform_edt(s95) <= 10000 / RES
exp = s95 & near & ~w26
res["anchor_2026"] = km(exp)
res["reverse_land95_water26_near"] = km(~s95 & near & w26)
res["reverse_land95_sea26_near"] = km(~s95 & near & s26)
res["net_sea_loss_near"] = km(s95 & near) - km(s26 & near)
# edge pixels
e95 = s95 & ~ndimage.binary_erosion(s95, border_value=1)
res["edge95_px_all"] = int(e95.sum()); res["edge95_px_near"] = int((e95 & near).sum())
e26 = s26 & ~ndimage.binary_erosion(s26, border_value=1)
res["edge26_px_all"] = int(e26.sum()); res["edge26_px_in_s95near"] = int((e26 & s95 & near).sum())
# boundary of water26 inside the exposure domain (pixel-edges between water26 and not, within s95&near)
dom = s95 & near
b26 = (w26 ^ ndimage.binary_erosion(w26, border_value=1)) & dom
res["water26_edge_px_in_domain"] = int(b26.sum())
# shift tests
def expo(a95_water, a26_water, resea):
    a = sea(a95_water) if resea else a95_water
    n = ndimage.distance_transform_edt(a) <= 10000 / RES if resea else near
    return float((a & n & ~a26_water).sum() * PX_KM2)
D, E_ = ndimage.binary_dilation, ndimage.binary_erosion
shifts = {}
for resea in (False, True):
    base95 = proj[1995] if resea else s95
    for name, f95, f26 in [("wet95", D, None), ("dry95", E_, None), ("wet26", None, D), ("dry26", None, E_),
                           ("wet_both", D, D), ("dry_both", E_, E_)]:
        a = f95(base95) if f95 else base95
        b = f26(w26) if f26 else w26
        shifts[f"{name}_resea{int(resea)}"] = round(expo(a, b, resea) - res["anchor_2026"], 1)
res["one_px_shifts_km2"] = shifts
# level line
clean = [y for y in years if y in LEVEL and y not in (2003, 2004, 2005, 2014)]
E = {}
for y in years:
    E[y] = float((s95 & near & ~proj[y]).sum() * PX_KM2)
res["exposure"] = {y: round(E[y], 1) for y in years}
def ols(X, yv):
    b, *_ = np.linalg.lstsq(X, yv, rcond=None); r = yv - X @ b
    dof = len(yv) - X.shape[1]; s2 = r @ r / dof
    cov = s2 * np.linalg.inv(X.T @ X)
    return b, np.sqrt(np.diag(cov)), np.sqrt(s2), cov
dl = lambda y: LEVEL[y] - LEVEL[1995]
fy = [y for y in clean if y != 1995]
X = np.c_[np.ones(len(fy)), [dl(y) for y in fy]]; Y = np.array([E[y] for y in fy])
b, se, sd, cov = ols(X, Y)
res["fit_no1995"] = {"intercept": round(b[0], 1), "intercept_se": round(se[0], 1), "slope": round(b[1], 1),
                     "slope_se": round(se[1], 1), "sd": round(sd, 1), "n": len(fy)}
X2 = np.c_[X, [1.0 if y >= 2013 else 0 for y in fy]]
b2, se2, sd2, _ = ols(X2, Y)
res["fit_sensor_dummy"] = {"coef": [round(v, 1) for v in b2], "se": [round(v, 1) for v in se2], "sd": round(sd2, 1)}
X3 = np.c_[X, [dl(y) ** 2 for y in fy]]
b3, se3, sd3, _ = ols(X3, Y)
res["fit_quadratic"] = {"coef": [round(v, 2) for v in b3], "se": [round(v, 2) for v in se3], "sd": round(sd3, 1)}
X4 = np.c_[X3, [1.0 if y >= 2013 else 0 for y in fy]]
b4, se4, sd4, _ = ols(X4, Y)
res["fit_quad_sensor"] = {"coef": [round(v, 2) for v in b4], "se": [round(v, 2) for v in se4], "sd": round(sd4, 1)}
# out-of-sample: fit on early years, predict 2026
from scipy import stats
for lo, hi in ((1996, 2012), (1996, 2018), (1996, 2021)):
    yy = [y for y in fy if lo <= y <= hi]
    Xa = np.c_[np.ones(len(yy)), [dl(y) for y in yy]]; Ya = np.array([E[y] for y in yy])
    bb, ss, sdd, cv = ols(Xa, Ya)
    x0 = np.array([1, dl(2026)]); pred = x0 @ bb
    half = stats.t.ppf(.975, len(yy) - 2) * np.sqrt(sdd ** 2 + x0 @ cv @ x0)
    res[f"predict2026_from_{lo}_{hi}"] = {"pred": round(float(pred), 1), "pi95": round(float(half), 1),
                                         "slope": round(bb[1], 1), "intercept": round(bb[0], 1), "n": len(yy)}
# same-level pairs gross disagreement in near zone (inside s95&near domain and whole near band)
pairs = {}
for a, c in ((2025, 2026), (2016, 2017), (2019, 2020), (2007, 2004 if False else 2006), (1997, 1998)):
    m = near & seen[a] & seen[c]
    wa, wc = proj[a], proj[c]
    pairs[f"{a}-{c}"] = {"a_dry_c_wet": km(m & ~wa & wc), "a_wet_c_dry": km(m & wa & ~wc),
                         "exp_a": round(E[a], 1), "exp_c": round(E[c], 1), "dlevel_m": round(LEVEL[c] - LEVEL[a], 2)}
res["pairs"] = pairs
# baseline swap: exposure 2026 with baseline b, level-corrected to 1995 using fitted slope
slope = b[1]
bs = {}
for bb_ in (1993, 1994, 1995, 1996, 1997, 1998, 1999):
    sb = sea(proj[bb_]); nb = ndimage.distance_transform_edt(sb) <= 10000 / RES
    eb = float((sb & nb & ~w26).sum() * PX_KM2)
    bs[bb_] = {"exp2026": round(eb, 1), "level_corr_to_1995": round(eb + slope * (LEVEL[bb_] - LEVEL[1995]) * -1 * -1 if False else eb - slope * (LEVEL[bb_] - LEVEL[1995]), 1)}
res["baseline_swap"] = bs
res["residuals_no1995_fit"] = {y: round(E[y] - (b[0] + b[1] * dl(y)), 1) for y in years if y in LEVEL}
json.dump(res, open(OUT, "w"), indent=1, default=str)
print(json.dumps(res, indent=1, default=str))
