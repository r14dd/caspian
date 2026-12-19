"""New and lost ground at the Kura delta since 1977, with stable coast as the water-level gauge.

No 1977 sea level on the altimeter datum exists (LIMITS.md), so none is used. On coast where the
ground has not moved, the shift of the shoreline between 1977 and a recent summer depends only on
water level. The recent summer where that shift is nearest zero has the 1977 water level; at Kura
the two shorelines of those years then differ by ground, not by water.

Rules, fixed and committed before the Kura result was computed. No rule, stretch, threshold or year
changes after the Kura result is seen.

1. Images. Landsat 2 MSS Level-1 (L1TP only, Tier 2), 1 June to 30 September 1977, scene cloud under
   40%, WRS-1 path 179 (it covers the whole window): row 032 for Absheron, row 033 for Kura. Recent:
   Landsat 8 and 9 Level-2 Tier 1, 1 June to 30 September of each year 2019 to 2026, scene cloud under
   40%, WRS-2 path 166 (the same rows), the three clearest per year, Landsat 7 not used.
   Index: (green - near-infrared) / (green + near-infrared), MSS bands 4 and 7 (nir09) as radiance
   from the file scale and offset, Landsat 8/9 bands 3 and 5 (nir08) as surface reflectance; read at
   30 m and averaged 2 x 2 to the 60 m grid (a 60 m cell is clear only if all four 30 m cells are).
   One threshold per scene: Otsu on the clear pixels of the window within 5 km of the 1995 or 2026
   sea edge of the yearly maps (out/masks), the same for MSS and Landsat 8/9. Water = index above it.
   Clear pixels only. MSS: the quality band (fill, cloud, high-confidence cloud) plus green below DN 24
   (dropped scan lines read 12 to 20, sea 28 and up), all grown by 2 pixels. The quality band catches
   cloud over land but not cloud over the sea (looked at, 1977-06-28 and 08-03), so an MSS image with
   more than 10% unusable pixels in the window is dropped and the rest rely on the vote. Vote: water
   where more than half of the clear images say water, a tie is land, a pixel with fewer than 2 clear
   images is not seen. Open sea = every water body over 100 km2 in the window (the Absheron peninsula
   splits the Caspian in two inside its window), with land specks under 50 pixels inside it filled.
2. Alignment. Each 1977 image is shifted against the clearest 2024 Landsat 8/9 image (same path and
   row) by phase correlation on 4 km blocks of near-infrared gradients (method of mss_align.py), on a
   window of inland ground (Absheron 48.80-50.40 E, 40.00-40.90 N; Kura 48.60-49.70 E,
   38.90-39.90 N). Only blocks that are land in both (no water pixel within 4 pixels) count, so the
   moved coast does not pull the answer. PASS for an image: median shift within 60 m in both
   directions on at least 20 blocks. A failing image is dropped, not corrected. If none is left: stop
   and log FAIL.
3. Level match. Stable coast of Absheron, exact stretches (lon0, lat0, lon1, lat1), chosen from
   a 2025 Landsat picture before any shift was measured. Natural beach and low cliff shore,
   without harbours, piers, breakwaters, reclaimed land, lagoons, spits or the Pirallahi island
   (excluded: Sumgait and its port, the breakwater near 49.93 E, the cape with a hook near 50.07 E,
   Baku bay and everything west of it, the Pirallahi island, the piers near 50.21 E and 50.32 E and
   the south-east spit):
       north_west   49.725 40.545 49.895 40.605
       north_east   49.955 40.560 50.045 40.610
       east         50.090 40.435 50.265 40.565
       south_east_a 50.225 40.310 50.310 40.350
       south_east_b 50.165 40.350 50.200 40.360
   The 1977 sea edge is cut into 1 km segments (17 pixels; each pixel belongs to the segment of
   its nearest edge pixel). Segment shift = (area that is sea in 1977 and land in the year, minus
   area that is land in 1977 and sea in the year, within 2 km of the 1977 edge) / edge length,
   positive = the sea edge moved seaward (planted shifts of 0, 60, 180 and 360 m are read back
   exactly on a synthetic coast). A segment counts if its edge is at least 500 m long and 90% of the
   ground within 2 km is clear in both. Per year: median shift, spread s = 1.48 x MAD, length
   measured. The matching year is the one of 2019 to 2026 whose median shift is nearest zero (if it is
   2019 or 2026 the level is not bracketed, and the range in rule 4 has one neighbour only).
   The gauge works only if the median shift moves in step with data/level.csv: Spearman rank
   correlation between the eight medians and the eight levels at or below -0.8 (the sea edge must move
   out as the level falls), and the medians spanning at least 30 m. Otherwise FAIL.
   PASS MARK A: |median shift| of the matching year at most 60 m, at least 30 km of stable shore
   measured in that year, and the gauge works.
4. Kura (run once, after the commit of this file). New ground = open sea in 1977 and no water at all
   in the matching year; lost ground = open sea in the matching year and no water at all in 1977
   (so a lake or lagoon that exists in both years is neither); pixels seen in both. A patch counts
   only where the two edges are more than D = max(120 m, 3 s) apart, s from the matching year: the
   region is opened with a disc of diameter D (a strip of 3 pixels survives D = 120 m, one of 2 does
   not). The Kura shore is flatter, so the same level error moves the edge further: the range is the
   largest change in the Kura area when the year before or the year after the matching year (within
   2019 to 2026) is used instead. 1977 and each year are made with the rules of step 1 on the Kura window
   (49.10-49.70 E, 39.10-39.60 N).
   PASS MARK B: new ground is reported only if it is more than twice its range; the same test, separately,
   for lost ground. No neighbour year means no range and B fails.
5. Verdict. A number may be used only if A and B (for that kind of ground) both pass.

Built before any shift or Kura area was computed, from looking at the 1977 scenes alone: the 10%
unusable limit (1977-06-28 and 09-08 are dropped for cloud and stripes), the 100 km2 open-sea rule (the
largest-body rule left the south Absheron sea out), the 1 km segmenting by nearest edge pixel (tiling by
position split the band across segments), and the dropout threshold.

Run from the repo root: nice -n 19 uv run --frozen python -W ignore \
    -m caspian.lab.ground_1977 stable   (Absheron gauge), then once: ... kura
"""
import json
import os
import sys
import time

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform as warp_xy
from scipy import ndimage

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import CRS_UTM, QA_BAD, RES, TRANSFORM, load

CAT = "https://planetarycomputer.microsoft.com/api/stac/v1"
CACHE = "out/ground_1977"
RESULT = "research/2026-12-17/ground_1977.json"
BOX = {"absheron": REGIONS["absheron"][1], "kura": REGIONS["kura"][1]}
ALIGN_BOX = {"absheron": (48.80, 40.00, 50.40, 40.90), "kura": (48.60, 38.90, 49.70, 39.90)}
MSS_PATH, TM_PATH, ROW = "179", "166", {"absheron": "032", "kura": "033"}
MAX_SCENE_CLOUD = 40
MAX_WINDOW_CLOUD = 0.10
GREEN_MIN_DN = 24
BAND_KM = 5
MIN_BAND_PX = 3000
MIN_VOTES = 2
ALIGN_N, ALIGN_STEP, ALIGN_MIN_BLOCKS, ALIGN_MAX_M = 64, 32, 20, 60
STABLE_YEARS = range(2019, 2027)
PER_YEAR = 3
SEG = 17  # segment cell: 17 px = 1.02 km
SEG_MIN_M = 500
BAND_LEN_PX, BAND_AREA_PX = 5, 33  # 300 m for edge length, 2 km for the area between the edges
MIN_ISLAND_PX = 50
MIN_SEA_PX = 27778  # open sea: water bodies over 100 km2 in the window
STABLE = {  # exact stretches (lon0, lat0, lon1, lat1), fixed before any shift was measured
    "north_west": (49.725, 40.545, 49.895, 40.605), "north_east": (49.955, 40.560, 50.045, 40.610),
    "east": (50.090, 40.435, 50.265, 40.565), "south_east_a": (50.225, 40.310, 50.310, 40.350),
    "south_east_b": (50.165, 40.350, 50.200, 40.360)}
RHO_MAX, SPAN_MIN_M, PASS_A_M, MIN_KM = -0.8, 30, 60, 30
KURA_MIN_D_M = 120


class Win:
    def __init__(self, box):
        self.rows, self.cols = window(box, 1)
        self.h, self.w = self.rows.stop - self.rows.start, self.cols.stop - self.cols.start
        x0, y0 = TRANSFORM.c + self.cols.start * RES, TRANSFORM.f - self.rows.start * RES
        self.t = from_origin(x0, y0, RES, RES)
        self.t30 = from_origin(x0, y0, RES / 2, RES / 2)


WINS = {}


def win(box):
    return WINS.setdefault(box, Win(box))


def read(item, band, t, h, w, resampling):
    for attempt in range(4):
        try:
            # signed here: the links expire within the hour
            with rasterio.open(planetary_computer.sign(item.assets[band].href)) as src, WarpedVRT(
                    src, crs=CRS_UTM, transform=t, width=w, height=h, resampling=resampling,
                    nodata=None if band == "qa_pixel" else 0) as v:
                return v.read(1)
        except Exception as e:
            err = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"unreadable after 4 tries: {err}")


def scale_offset(item, band):
    r = item.assets[band].extra_fields["raster:bands"][0]
    return r["scale"], r["offset"]


def mss_index(item, W):
    """Green / near-infrared index of an MSS image on the 60 m grid, and the pixels that are usable."""
    qa = read(item, "qa_pixel", W.t, W.h, W.w, Resampling.nearest)
    g = read(item, "green", W.t, W.h, W.w, Resampling.bilinear)
    n = read(item, "nir09", W.t, W.h, W.w, Resampling.bilinear)
    inside = (qa != 0) & (g > 0) & (n > 0)
    bad = ((qa & 1) | (qa & 8) | (((qa >> 8) & 3) == 3)) > 0  # fill, cloud, high-confidence cloud
    bad |= g < GREEN_MIN_DN  # dropped scan lines read about 12 to 20 in green; sea is 28 and up
    bad = ndimage.binary_dilation(bad, iterations=2)
    clear = inside & ~bad
    gr = g * scale_offset(item, "green")[0] + scale_offset(item, "green")[1]
    nr = n * scale_offset(item, "nir09")[0] + scale_offset(item, "nir09")[1]
    return np.where(clear, (gr - nr) / np.maximum(gr + nr, 1e-6), np.nan).astype("f4"), clear, np.where(clear, nr, 0)


def tm_index(item, W):
    """The same index from a Landsat 8/9 surface-reflectance image: read at 30 m, 2 x 2 cells averaged to 60 m."""
    h, w = W.h * 2, W.w * 2
    qa = read(item, "qa_pixel", W.t30, h, w, Resampling.nearest)
    g = read(item, "green", W.t30, h, w, Resampling.bilinear).astype("f4")
    n = read(item, "nir08", W.t30, h, w, Resampling.bilinear).astype("f4")
    ok = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (n > 0)
    g, n = g * 2.75e-5 - 0.2, n * 2.75e-5 - 0.2
    quad = lambda a: a.reshape(W.h, 2, W.w, 2).sum((1, 3))
    clear = quad(ok) == 4
    gm, nm = quad(np.where(ok, g, 0)) / 4, quad(np.where(ok, n, 0)) / 4
    return np.where(clear, (gm - nm) / np.maximum(gm + nm, 1e-6), np.nan).astype("f4"), clear, np.where(clear, nm, 0)


def otsu(v, bins=256):
    hist, edges = np.histogram(v, bins, (-1, 1))
    p = hist / hist.sum()
    mid = (edges[:-1] + edges[1:]) / 2
    w0, m0 = np.cumsum(p), np.cumsum(p * mid)
    between = (m0[-1] * w0 - m0) ** 2 / np.maximum(w0 * (1 - w0), 1e-12)
    return float(mid[between.argmax()])


def open_sea(water):
    """Every water body over MIN_SEA_PX: the Absheron peninsula cuts the Caspian in two inside its window."""
    lab, n = ndimage.label(water)
    keep = np.bincount(lab.ravel(), minlength=n + 1) >= MIN_SEA_PX
    keep[0] = False
    return keep[lab]


_band = {}


def coast_band(W, key):
    """Pixels within BAND_KM of the 1995 or the 2026 sea edge (yearly maps): where Otsu looks."""
    if key not in _band:
        r0, r1, c0, c1 = W.rows.start, W.rows.stop, W.cols.start, W.cols.stop
        m = 120
        a, b = max(r0 - m, 0), r1 + m
        c, d = max(c0 - m, 0), c1 + m
        edge = np.zeros((b - a, d - c), bool)
        for y in (1995, 2026):
            s = open_sea(load(y)[0][a:b, c:d])
            edge |= s & ~ndimage.binary_erosion(s, border_value=1)
        near = ndimage.distance_transform_edt(~edge) <= BAND_KM * 1000 / RES
        _band[key] = near[r0 - a:r0 - a + W.h, c0 - c:c0 - c + W.w]
    return _band[key]


def scene_mask(item, kind, region):
    """Water and clear bits of one scene over a region's window, cached."""
    path = f"{CACHE}/{region}_{item.id}.npz"
    W = win(BOX[region])
    if os.path.exists(path):
        z = np.load(path)
        unpack = lambda a: np.unpackbits(a)[: W.h * W.w].reshape(W.h, W.w).astype(bool)
        return unpack(z["water"]), unpack(z["clear"]), float(z["thr"]), float(z["cloud"])
    idx, clear, _ = (mss_index if kind == "mss" else tm_index)(item, W)
    inside = clear.sum()
    band = coast_band(W, region) & clear
    if band.sum() < MIN_BAND_PX:
        thr = float("nan")
        water = np.zeros_like(clear)
    else:
        thr = otsu(idx[band])
        water = clear & (idx > thr)
    os.makedirs(CACHE, exist_ok=True)
    np.savez_compressed(path, water=np.packbits(water), clear=np.packbits(clear), thr=thr, cloud=1 - clear.mean())
    return water, clear, thr, float(1 - clear.mean())


def mss_items(cat, region):
    out = []
    for i in cat.search(collections=["landsat-c2-l1"], bbox=BOX[region], datetime="1977-06-01/1977-09-30").items():
        p = i.properties
        if (p["landsat:correction"] == "L1TP" and p["landsat:wrs_path"] == MSS_PATH
                and p["landsat:wrs_row"] == ROW[region] and p["eo:cloud_cover"] < MAX_SCENE_CLOUD):
            out.append(i)
    return sorted(out, key=lambda i: i.id)


def tm_items(cat, region, year):
    out = []
    for i in cat.search(collections=["landsat-c2-l2"], bbox=BOX[region], datetime=f"{year}-06-01/{year}-09-30",
                        query={"eo:cloud_cover": {"lt": MAX_SCENE_CLOUD}}).items():
        p = i.properties
        if (p["landsat:collection_category"] == "T1" and p["landsat:wrs_path"] == TM_PATH
                and p["landsat:wrs_row"] == ROW[region] and p["platform"] in ("landsat-8", "landsat-9")):
            out.append(i)
    return sorted(out, key=lambda i: (i.properties["eo:cloud_cover"], i.id))[:PER_YEAR]


def vote(masks):
    """Majority of the clear images; a tie is land; fewer than MIN_VOTES clear images is not seen."""
    w = sum(m[0].astype("u1") for m in masks)
    c = sum(m[1].astype("u1") for m in masks)
    return (2 * w > c) & (c >= MIN_VOTES), c >= MIN_VOTES


def tidy(water, seen):
    """Open sea only, with land specks under MIN_ISLAND_PX inside it filled in."""
    s = open_sea(water & seen)
    lab, n = ndimage.label(~s)
    size = np.bincount(lab.ravel(), minlength=n + 1)
    edge = np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))
    fill = size < MIN_ISLAND_PX
    fill[0] = False
    fill[edge] = False
    return s | fill[lab]


def edges(a):
    hi = np.percentile(a[a > 0], 99)
    a = ndimage.gaussian_filter(np.minimum(a, hi), 1)
    return np.hypot(ndimage.sobel(a, 0), ndimage.sobel(a, 1))


def shifts(a, b, va, vb):
    """Shift of b against a, metres (east, north), per block with a clear peak (as mss_align.py)."""
    N = ALIGN_N
    win_, out = np.outer(np.hanning(N), np.hanning(N)), []
    ea, eb = edges(np.where(va, a, 0)), edges(np.where(vb, b, 0))
    for r in range(0, a.shape[0] - N, ALIGN_STEP):
        for c in range(0, a.shape[1] - N, ALIGN_STEP):
            s = np.s_[r:r + N, c:c + N]
            if va[s].mean() < .99 or vb[s].mean() < .99:
                continue
            p, q = ((x - x.mean()) / (x.std() + 1e-6) * win_ for x in (ea[s], eb[s]))
            f = np.fft.fft2(q) * np.conj(np.fft.fft2(p))
            k = np.fft.fftshift(np.fft.ifft2(f / (np.abs(f) + 1e-6)).real)
            i, j = np.unravel_index(k.argmax(), k.shape)
            if k[i, j] < 8 * k.std() or not (1 < i < N - 2 and 1 < j < N - 2):
                continue
            sub = lambda m, o, n: 0.5 * (m - n) / (m - 2 * o + n)
            di = i - N // 2 + sub(k[i - 1, j], k[i, j], k[i + 1, j])
            dj = j - N // 2 + sub(k[i, j - 1], k[i, j], k[i, j + 1])
            out.append((dj * RES, -di * RES))
    return np.array(out).reshape(-1, 2)


def alignment(item, ref, region, thr_item, thr_ref):
    """Inland position shift of an MSS image against the recent reference image, blocks that are land in both."""
    A = win(ALIGN_BOX[region])
    im, cm, nm = mss_index(item, A)
    ir, cr, nr = tm_index(ref, A)
    wet = ndimage.binary_dilation(((im > thr_item) & cm) | ((ir > thr_ref) & cr), iterations=4)
    d = shifts(nr, nm, cr & ~wet, cm & ~wet)
    m = np.median(d, 0) if len(d) else np.array([np.nan, np.nan])
    return {"blocks": len(d), "median_east_north_m": m.round(1).tolist(),
            "spread_m": (1.4826 * np.median(abs(d - m), 0)).round(1).tolist() if len(d) else None,
            "pass": bool(len(d) >= ALIGN_MIN_BLOCKS and np.all(abs(m) <= ALIGN_MAX_M))}


def reference(cat, region):
    best = sorted(tm_items_year(cat, region, 2024), key=lambda i: (i.properties["eo:cloud_cover"], i.id))
    return best[0]


def tm_items_year(cat, region, year):
    return [i for i in cat.search(collections=["landsat-c2-l2"], bbox=BOX[region], datetime=f"{year}-06-01/{year}-09-30",
                                  query={"eo:cloud_cover": {"lt": MAX_SCENE_CLOUD}}).items()
            if i.properties["landsat:collection_category"] == "T1" and i.properties["landsat:wrs_path"] == TM_PATH
            and i.properties["landsat:wrs_row"] == ROW[region] and i.properties["platform"] in ("landsat-8", "landsat-9")]


def mss_sea(cat, region):
    """1977 of a region from the images that are clear enough and line up: ((open sea, any water, seen), log)."""
    ref = reference(cat, region)
    thr_ref = scene_mask(ref, "tm", region)[2]
    log, used = {"reference": ref.id, "images": []}, []
    for it in mss_items(cat, region):
        w, c, thr, unusable = scene_mask(it, "mss", region)
        row = {"id": it.id, "scene_cloud_pct": it.properties["eo:cloud_cover"], "unusable_in_window": round(unusable, 3),
               "otsu_threshold": round(thr, 3)}
        if unusable > MAX_WINDOW_CLOUD:
            row["dropped"] = "unusable pixels over the limit"
        else:
            row["alignment"] = alignment(it, ref, region, thr, thr_ref)
            if row["alignment"]["pass"]:
                used.append((w, c))
            else:
                row["dropped"] = "alignment"
        log["images"].append(row)
        print(row, flush=True)
    if not used:
        log["verdict"] = "FAIL: no 1977 image left"
        return None, log
    water, seen = vote(used)
    log["used"] = len(used)
    return (tidy(water, seen), water, seen), log


def tm_sea(cat, region, year):
    its = tm_items(cat, region, year)
    ms = [scene_mask(i, "tm", region) for i in its]
    water, seen = vote(ms)
    return (tidy(water, seen), water, seen), {"year": year, "scenes": [i.id for i in its],
                                               "otsu": [round(m[2], 3) for m in ms]}


def levels():
    out = {}
    for line in open("data/level.csv").read().split()[1:]:
        y, v, _ = line.split(",")
        out[int(y)] = float(v)
    return out


def cell_stats(sea_a, sea_b, valid):
    """Cross-shore shift of the sea edge, 1977 (a) to a recent year (b), by 1 km segments of the 1977 edge in boxes.

    shift = (area sea in a and land in b minus area land in a and sea in b, within 2 km of the a edge) / edge length,
    positive = the sea edge moved seaward. Edge length = pixels within 5 px of the a edge, divided by the band width of 11 px."""
    H, W = sea_a.shape
    edge = sea_a & ~ndimage.binary_erosion(sea_a, border_value=1)
    dist, (ir, ic) = ndimage.distance_transform_edt(~edge, return_indices=True)
    nr, nc = -(-H // SEG), -(-W // SEG)
    rr, cc = np.mgrid[0:H, 0:W]
    cell = (ir // SEG) * nc + (ic // SEG)  # every pixel joins the segment of its nearest edge pixel
    del ir, ic
    near, band = dist <= BAND_AREA_PX, dist <= BAND_LEN_PX
    cnt = lambda m: np.bincount(cell[m], minlength=nr * nc).astype(float)
    n_all, n_ok = cnt(near), cnt(near & valid)
    length = cnt(band & valid) * RES / (2 * BAND_LEN_PX + 1)
    gain = cnt(near & valid & sea_a & ~sea_b)
    loss = cnt(near & valid & ~sea_a & sea_b)
    shift = (gain - loss) * RES * RES / np.maximum(length, 1)
    er = cnt(edge)
    mean_r = np.bincount(cell[edge], rr[edge], nr * nc) / np.maximum(er, 1)
    mean_c = np.bincount(cell[edge], cc[edge], nr * nc) / np.maximum(er, 1)
    return length, shift, n_ok / np.maximum(n_all, 1), mean_r, mean_c, er


def stable_cells(W, mean_r, mean_c, er):
    """Which segments sit in a stretch of STABLE (by the middle of their 1977 edge)."""
    ok = er >= 6
    X = W.t.c + (mean_c[ok] + .5) * RES
    Y = W.t.f - (mean_r[ok] + .5) * RES
    lon, lat = warp_xy(CRS_UTM, "EPSG:4326", X.tolist(), Y.tolist())
    lon, lat = np.array(lon), np.array(lat)
    inside = np.zeros(ok.sum(), bool)
    for l0, b0, l1, b1 in STABLE.values():
        inside |= (lon >= l0) & (lon <= l1) & (lat >= b0) & (lat <= b1)
    out = np.zeros(len(er), bool)
    out[np.nonzero(ok)[0][inside]] = True
    return out


def stable_shift(W, sea_a, seen_a, sea_b, seen_b):
    length, shift, validfrac, mr, mc, er = cell_stats(sea_a, sea_b, seen_a & seen_b)
    use = stable_cells(W, mr, mc, er) & (length >= SEG_MIN_M) & (validfrac >= 0.9)
    v = shift[use]
    med = float(np.median(v))
    return {"segments": int(use.sum()), "length_km": round(float(length[use].sum()) / 1000, 1),
            "median_shift_m": round(med, 1), "spread_s_m": round(1.4826 * float(np.median(abs(v - med))), 1),
            "mean_shift_m": round(float(v.mean()), 1)}


def opened(region_mask, d_m):
    """The part of a region that is wider than d_m everywhere along it (morphological opening)."""
    r = d_m / 2 / RES
    core = ndimage.distance_transform_edt(region_mask) > r
    return region_mask & (ndimage.distance_transform_edt(~core) <= r)


def ground(m77, mb, d_m):
    """New ground (open sea in 1977, no water in year b) and lost ground (open sea in b, no water in 1977), km2."""
    valid = m77[2] & mb[2]
    new = opened(m77[0] & ~mb[1] & valid, d_m)
    lost = opened(mb[0] & ~m77[1] & valid, d_m)
    return new, lost, float(new.sum() * RES * RES / 1e6), float(lost.sum() * RES * RES / 1e6)


def spearman(a, b):
    ra, rb = (np.argsort(np.argsort(x)).astype(float) for x in (a, b))
    return float(np.corrcoef(ra, rb)[0, 1])


def stable_stage(cat):
    W = win(BOX["absheron"])
    coast_band(W, "absheron")
    m77, log = mss_sea(cat, "absheron")
    out = {"stretches": STABLE, "mss": log}
    if m77 is None:
        out["verdict"] = "FAIL: no 1977 image left at Absheron"
        return out
    lev = levels()
    years = {}
    for y in STABLE_YEARS:
        m, l = tm_sea(cat, "absheron", y)
        st = stable_shift(W, m77[0], m77[2], m[0], m[2])
        st.update(level_m=lev[y], **l)
        years[y] = st
        print(y, st, flush=True)
    med = np.array([years[y]["median_shift_m"] for y in STABLE_YEARS])
    lv = np.array([lev[y] for y in STABLE_YEARS])
    match = int(STABLE_YEARS[int(np.abs(med).argmin())])
    rho, span = spearman(med, lv), float(med.max() - med.min())
    gauge = bool(rho <= RHO_MAX and span >= SPAN_MIN_M)
    a = years[match]
    out.update(years=years, matching_year=match, spearman_shift_vs_level=round(rho, 2), span_m=round(span, 1),
               gauge_moves_with_level=gauge,
               A={"median_shift_m": a["median_shift_m"], "length_km": a["length_km"],
                  "pass": bool(abs(a["median_shift_m"]) <= PASS_A_M and a["length_km"] >= MIN_KM and gauge)})
    return out


def quicklook(item, region, m77, mb, new, lost, path):
    """The 1977 image in green / near-infrared, both shorelines, new ground shaded orange and lost ground violet."""
    W = win(BOX[region])
    idx, clear, nir = mss_index(item, W)
    g = read(item, "green", W.t, W.h, W.w, Resampling.bilinear).astype("f4")
    n = read(item, "nir09", W.t, W.h, W.w, Resampling.bilinear).astype("f4")
    st = lambda a: (np.clip((a - np.percentile(a[a > 0], 1)) / (np.percentile(a[a > 0], 99) - np.percentile(a[a > 0], 1)),
                            0, 1) * 255)
    rgb = np.stack([st(g), st(n), st(n)])
    for m, col in ((new, (255, 140, 0)), (lost, (180, 80, 255))):
        for b in range(3):
            rgb[b] = np.where(m, .45 * rgb[b] + .55 * col[b], rgb[b])
    for s, col in ((m77[0], (60, 140, 255)), (mb[0], (255, 225, 77))):
        e = s & ~ndimage.binary_erosion(s, border_value=1)
        for b in range(3):
            rgb[b][e] = col[b]
    with rasterio.open(path, "w", driver="PNG", width=W.w, height=W.h, count=3, dtype="uint8") as d:
        d.write(rgb.astype("u1"))


def kura_stage(cat):
    st = json.load(open(RESULT))["stable"]
    match = st["matching_year"]
    sp = st["years"][str(match)]["spread_s_m"]
    d_m = max(KURA_MIN_D_M, 3 * sp)
    coast_band(win(BOX["kura"]), "kura")
    m77, log = mss_sea(cat, "kura")
    out = {"matching_year": match, "min_edge_distance_m": round(d_m, 1), "mss": log}
    if m77 is None:
        out["verdict"] = "FAIL: no 1977 image left at Kura"
        return out
    years, maps = [y for y in (match - 1, match, match + 1) if y in STABLE_YEARS], {}
    for y in years:
        mb, l = tm_sea(cat, "kura", y)
        new, lost, a_new, a_lost = ground(m77, mb, d_m)
        maps[y] = (mb, new, lost)
        out.setdefault("years", {})[y] = {"new_ground_km2": round(a_new, 2), "lost_ground_km2": round(a_lost, 2), **l}
        print(y, out["years"][y], flush=True)
    me = out["years"][match]
    for k in ("new", "lost"):
        diffs = [abs(out["years"][y][f"{k}_ground_km2"] - me[f"{k}_ground_km2"]) for y in years if y != match]
        rng = max(diffs) if diffs else None
        out[f"{k}_ground_km2"] = me[f"{k}_ground_km2"]
        out[f"{k}_range_km2"] = None if rng is None else round(rng, 2)
        out[f"B_{k}_pass"] = bool(rng is not None and me[f"{k}_ground_km2"] > 2 * rng)
    ids = {r["id"] for r in log["images"] if "dropped" not in r}
    best = min((i for i in mss_items(cat, "kura") if i.id in ids),
               key=lambda i: next(r["unusable_in_window"] for r in log["images"] if r["id"] == i.id))
    out["quicklook_image"] = best.id
    os.makedirs("out", exist_ok=True)
    quicklook(best, "kura", m77, maps[match][0], maps[match][1], maps[match][2], "out/kura_ground_1977.png")
    A = st["A"]["pass"]
    out["A_pass"] = A
    out["new_ground_usable"] = bool(A and out["B_new_pass"])
    out["lost_ground_usable"] = bool(A and out["B_lost_pass"])
    return out


def save(key, value):
    cur = json.load(open(RESULT)) if os.path.exists(RESULT) else {}
    cur[key] = value
    json.dump(cur, open(RESULT, "w"), indent=1)


if __name__ == "__main__":
    cat = Client.open(CAT)
    if sys.argv[1:] == ["stable"]:
        save("stable", stable_stage(cat))
    elif sys.argv[1:] == ["kura"]:
        save("kura", kura_stage(cat))
