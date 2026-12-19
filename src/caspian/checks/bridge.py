"""How far apart do Landsat 5, 7 and 8 draw the same shoreline?

1995 is Landsat 5 and 2026 is Landsat 8/9. They never flew together, but
Landsat 7 flew beside both. For every pair of passes on the same satellite path
at most MAX_DAYS apart, both scenes get the series.py water rule at 30 m, and the
signed area between the two waterlines is divided by the shoreline length:

    offset = (water of the older sensor minus water of the newer one) / edge length

in metres, positive = the older sensor draws the shoreline further inland. Only
ground clear in both scenes and within BAND_M of that year's open-sea edge counts.
The sea moves a little between the two dates, so offset is fitted against the
altimeter level difference and the sensor offset is the value at zero difference.

Fixed before any number was read:
  links    Landsat 5 to 7, 1999-2002; Landsat 7 to 8, 2013-2019 (Landsat 7 left
           its normal orbit later). May to October, under 40% cloud.
  a pair counts if at least 30% of the window's shoreline is clear in both.
  PASS     the scatter (SD of the residuals) is under 30 m for both links, in
           each of the three windows.
The 1995-to-2026 correction is offset(5-7) + offset(7-8), per window.

First run, 2026-12-17: FAIL (research/2026-12-17/bridge_run1.json). Landsat 7 to 8
scattered 54 m in Kura and 66 m in Gizil-Aghaj. The worst pair was bright cloud
that the quality flags missed: MNDWI > 0 at a green reflectance of 0.56.

Retest, registered before it was run:
  rule     MNDWI > 0 at green >= BRIGHT (0.3) is missed cloud, so not seen;
           Tier 1 scenes only (Tier 2 positions are not guaranteed).
  pairs    Landsat 7 to 8: only pairs the first run never read, ranks PER_LINK+1
           to 2 x PER_LINK per window and path (cloudier, so a harder test).
           Landsat 5 to 7: every pair was already used, so it is scored again on
           the same pairs and is not fresh evidence.
  PASS     the same bar, under 30 m in every window of both links, with at least
           10 pairs each. No pair is dropped for its result. No third try.

Run from the repo root: nice -n 19 uv run python -W ignore -m caspian.checks.bridge
"""

import json
import os
import time
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from datetime import date

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from scipy import ndimage

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import BRIGHT, CRS_UTM, QA_BAD, RES, TRANSFORM, sea
from caspian.checks.validate import project_maps

FINE = 30
MAX_DAYS = 8
BAND_M = 1000
MIN_EDGE = 0.30
PASS_SD_M = 30
PER_LINK = 40  # pairs per window and path, clearest first
LINKS = {"5-7": ("landsat-5", "landsat-7", range(1999, 2003)),
         "7-8": ("landsat-7", "landsat-8", range(2013, 2020))}
WINDOWS = ("kura", "absheron", "gizil")
MIN_PAIRS = 10
CACHE = "out/bridge_retest"
OUT = "out/bridge_retest.json"


def grid(region):
    rows, cols = window(REGIONS[region][1], 1)
    k = RES // FINE
    t = from_origin(TRANSFORM.c + cols.start * RES, TRANSFORM.f - rows.start * RES, FINE, FINE)
    return rows, cols, t, (rows.stop - rows.start) * k, (cols.stop - cols.start) * k


def read(href, t, h, w):
    for attempt in range(4):
        try:
            with rasterio.open(planetary_computer.sign(href)) as src, WarpedVRT(
                    src, crs=CRS_UTM, transform=t, width=w, height=h,
                    resampling=Resampling.nearest, nodata=0) as vrt:
                return vrt.read(1)
        except Exception as e:
            err = e
            time.sleep(3 * (attempt + 1))
    raise RuntimeError(f"unreadable after 4 tries: {err}")


def passes(region, key, items):
    """Water and clear masks of one satellite pass over a window, its rows merged."""
    path = f"{CACHE}/{region}_{'_'.join(key)}.npz"
    _, _, t, h, w = grid(region)
    if os.path.exists(path):
        z = np.load(path)
        return tuple(np.unpackbits(z[k])[: h * w].reshape(h, w).astype(bool) for k in ("water", "clear"))
    water, clear = np.zeros((h, w), bool), np.zeros((h, w), bool)
    for i in items:
        qa, g, s = (read(i.assets[b].href, t, h, w) for b in ("qa_pixel", "green", "swir16"))
        ok = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (s > 0) & ~clear
        g, s = g * 2.75e-5 - 0.2, s * 2.75e-5 - 0.2
        index = (g - s) / np.maximum(g + s, 1e-6) > 0
        ok &= ~(index & (g >= BRIGHT))
        water |= ok & (index | ((qa & 128) != 0))
        clear |= ok
    np.savez_compressed(path, water=np.packbits(water), clear=np.packbits(clear))
    return water, clear


def levels():
    d, h = [], []
    for line in open("data/level_raw.txt"):
        p = line.split()
        if len(p) == 16 and p[2].isdigit() and float(p[14]) < 9000:
            d.append(date(int(p[2][:4]), int(p[2][4:6]), int(p[2][6:])).toordinal())
            h.append(float(p[14]))
    o = np.argsort(d)
    return np.array(d)[o], np.array(h)[o]


def fit(rows):
    """offset = a + b * level difference; a is the sensor offset."""
    y, x = np.array([r["offset_m"] for r in rows]), np.array([r["dlevel_m"] for r in rows])
    A = np.c_[np.ones_like(x), x]
    beta, *_ = np.linalg.lstsq(A, y, rcond=None)
    res = y - A @ beta
    sd = float(np.sqrt(res @ res / max(len(y) - 2, 1)))
    # one pass can sit in several pairs, so resample whole years-and-dates of the newer sensor
    groups = defaultdict(list)
    for i, r in enumerate(rows):
        groups[r["new_date"]].append(i)
    g, rng, boot = list(groups.values()), np.random.default_rng(0), []
    for _ in range(2000):
        idx = np.concatenate([g[j] for j in rng.integers(0, len(g), len(g))])
        boot.append(np.linalg.lstsq(A[idx], y[idx], rcond=None)[0][0])
    lo, hi = np.percentile(boot, [2.5, 97.5])
    return {"pairs": len(rows), "dates": len(g), "offset_m": round(float(beta[0]), 1),
            "offset_95": [round(float(lo), 1), round(float(hi), 1)],
            "median_raw_m": round(float(np.median(y)), 1),
            "m_per_m_level": round(float(beta[1]), 1), "scatter_sd_m": round(sd, 1), "pass": sd < PASS_SD_M and len(rows) >= MIN_PAIRS}


def main():
    os.makedirs(CACHE, exist_ok=True)
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    ld, lh = levels()
    used = {(x["link"], x["region"], x["path"], x["old_date"], x["new_date"])
            for x in json.load(open("research/2026-12-17/bridge_run1.json"))["pairs"]}
    rows = []
    for link, (old, new, years) in LINKS.items():
        edges = {}
        maps, _ = project_maps(set(years))
        for y in years:
            s = sea(maps[y])
            for r in WINDOWS:
                big = np.repeat(np.repeat(s[grid(r)[0], grid(r)[1]], RES // FINE, 0), RES // FINE, 1)
                edge = big & ~ndimage.binary_erosion(big, border_value=1)
                edges[r, y] = edge, ndimage.distance_transform_edt(~edge) <= BAND_M / FINE
        del maps
        for region in WINDOWS:
            found = defaultdict(list)
            for y in years:
                for i in catalog.search(collections=["landsat-c2-l2"], bbox=REGIONS[region][1],
                                        datetime=f"{y}-05-01/{y}-10-31",
                                        query={"eo:cloud_cover": {"lt": 40}}).items():
                    p = i.properties
                    if (p["platform"] in (old, new) and "swir16" in i.assets
                            and p["landsat:collection_category"] == "T1"):
                        found[p["platform"], p["landsat:wrs_path"], i.datetime.date().isoformat()].append(i)
            cloud = {k: np.mean([i.properties["eo:cloud_cover"] for i in v]) for k, v in found.items()}
            pairs = defaultdict(list)
            for a in found:
                for b in found:
                    gap = (date.fromisoformat(b[2]) - date.fromisoformat(a[2])).days
                    if a[0] == old and b[0] == new and a[1] == b[1] and abs(gap) <= MAX_DAYS:
                        pairs[a[1]].append((cloud[a] + cloud[b], a, b, gap))
            fresh = slice(PER_LINK, 2 * PER_LINK) if link == "7-8" else slice(0, PER_LINK)
            todo = [p for v in pairs.values() for p in sorted(v)[fresh]]
            todo = [p for p in todo if (link, region, p[1][1], p[1][2], p[2][2]) not in used or link == "5-7"]
            need = sorted({k for _, a, b, _ in todo for k in (a, b)})
            print(f"{link} {region}: {len(todo)} pairs, {len(need)} passes", flush=True)
            got = {}
            with ThreadPoolExecutor(4) as pool:
                jobs = {k: pool.submit(passes, region, k, found[k]) for k in need}
                for k, j in jobs.items():
                    try:
                        got[k] = tuple(np.packbits(m) for m in j.result())
                    except Exception as e:
                        print(f"  {k} skipped: {e}", flush=True)
            _, _, _, h, w = grid(region)
            for _, a, b, gap in todo:
                if a not in got or b not in got:
                    continue
                (wa, ca), (wb, cb) = (tuple(np.unpackbits(m)[: h * w].reshape(h, w).astype(bool) for m in got[k])
                                      for k in (a, b))
                edge, band = edges[region, int(a[2][:4])]
                both = ca & cb
                share = float((edge & both).sum() / max(edge.sum(), 1))
                if share < MIN_EDGE:
                    continue
                net = int((wa & ~wb & both & band).sum()) - int((wb & ~wa & both & band).sum())
                la, lb = (float(np.interp(date.fromisoformat(k[2]).toordinal(), ld, lh)) for k in (a, b))
                rows.append({"link": link, "region": region, "path": a[1], "old_date": a[2], "new_date": b[2],
                             "gap_days": gap, "edge_share": round(share, 3), "dlevel_m": round(la - lb, 3),
                             "offset_m": round(net * FINE / int((edge & both).sum()), 2)})
    out = {"pass_bar_sd_m": PASS_SD_M, "links": {}, "pairs": rows}
    for link in LINKS:
        out["links"][link] = {}
        for region in WINDOWS:
            r = [x for x in rows if x["link"] == link and x["region"] == region]
            out["links"][link][region] = fit(r) if len(r) >= 5 else {"pairs": len(r), "pass": False}
            print(link, region, out["links"][link][region], flush=True)
    out["pass"] = all(v["pass"] for d in out["links"].values() for v in d.values())
    json.dump(out, open(OUT, "w"), indent=1)
    print("PASS" if out["pass"] else "FAIL", flush=True)


if __name__ == "__main__":
    main()
