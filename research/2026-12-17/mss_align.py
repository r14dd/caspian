"""Gate for the 1977 coast: does a 1970s Landsat MSS image sit in the right place?

Near-infrared MSS (60 m files from a 79 m sensor) against near-infrared Landsat 5
of the same ground. The shift is measured by phase correlation on 4 km blocks of
image gradients over Absheron; blocks without a clear match are left out.
PASS, fixed first: median shift within 60 m in both directions, with at least 20
blocks matched. Run from the repo root.
"""
import json

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from scipy import ndimage

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import CRS_UTM, RES, TRANSFORM

BOX, N, STEP = REGIONS["absheron"][1], 64, 32
rows, cols = window(BOX, 1)
H, W = rows.stop - rows.start, cols.stop - cols.start
T = from_origin(TRANSFORM.c + cols.start * RES, TRANSFORM.f - rows.start * RES, RES, RES)


def read(item, band):
    with rasterio.open(planetary_computer.sign(item.assets[band].href)) as src, WarpedVRT(
            src, crs=CRS_UTM, transform=T, width=W, height=H, resampling=Resampling.bilinear, nodata=0) as v:
        return v.read(1).astype("f4")


def edges(a):
    hi = np.percentile(a[a > 0], 99)
    a = ndimage.gaussian_filter(np.minimum(a, hi), 1)
    return np.hypot(ndimage.sobel(a, 0), ndimage.sobel(a, 1))


def shifts(a, b):
    """Shift of b against a, metres (east, north), per block with a clear peak."""
    win, out = np.outer(np.hanning(N), np.hanning(N)), []
    va, vb, ea, eb = a > 0, b > 0, edges(a), edges(b)
    for r in range(0, H - N, STEP):
        for c in range(0, W - N, STEP):
            s = np.s_[r:r + N, c:c + N]
            if va[s].mean() < .99 or vb[s].mean() < .99:
                continue
            p, q = ((x - x.mean()) / (x.std() + 1e-6) * win for x in (ea[s], eb[s]))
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


cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
find = lambda col, dt, cc: sorted((i for i in cat.search(collections=[col], bbox=BOX, datetime=dt, query={
    "eo:cloud_cover": {"lt": cc}}).items() if i.bbox[0] < BOX[0] + .25 and i.bbox[2] > BOX[2] - .25),
    key=lambda i: i.properties["eo:cloud_cover"])
tm = find("landsat-c2-l2", "1986-05-01/1990-09-30", 10)
refs = tm[:2]
print("reference", [(i.id, i.properties["eo:cloud_cover"]) for i in refs])
ref = [read(i, "nir08") for i in refs]
out = {"control_two_landsat5": None, "mss": []}
d = shifts(*ref)
out["control_two_landsat5"] = {"blocks": len(d), "median_m": np.median(d, 0).round(1).tolist() if len(d) else None}
print("control", out["control_two_landsat5"], flush=True)
mss = find("landsat-c2-l1", "1977-01-01/1977-12-31", 20)
print(len(mss), "MSS candidates; assets", sorted(mss[0].assets)[:20] if mss else None)
l1tp = [i for i in mss if i.properties["landsat:correction"] == "L1TP"]
for i in (l1tp + [m for m in mss if m not in l1tp])[:6]:
    band = next(b for b in ("nir09", "nir08") if b in i.assets)
    d = shifts(ref[0], read(i, band))
    m = np.median(d, 0) if len(d) else np.array([np.nan, np.nan])
    row = {"id": i.id, "correction": i.properties["landsat:correction"], "cloud": i.properties["eo:cloud_cover"],
           "blocks": len(d), "median_east_north_m": m.round(1).tolist(),
           "spread_m": (1.4826 * np.median(abs(d - m), 0)).round(1).tolist() if len(d) else None,
           "pass": bool(len(d) >= 20 and np.all(abs(m) <= 60))}
    out["mss"].append(row)
    print(row, flush=True)
json.dump(out, open("research/2026-12-17/mss_align.json", "w"), indent=1)
