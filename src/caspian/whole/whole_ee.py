"""Whole-Caspian yearly water vote on Google Earth Engine instead of this Mac.

Same scenes (whole.pick), same water rule, same vote and same 60 m grid as
whole.py, but the Landsat images stay on Google's side and only the result comes
down: per pixel, how many clear looks there were and how many said water.
Earth Engine averages 30 m pixels to 60 m where whole.py takes the nearest one,
so the two are compared on 1995 (--check) before this is used for other years.

Run from the repo root, after `earthengine authenticate`:
  uv run --with earthengine-api python -W ignore -m caspian.whole.whole_ee PROJECT [year ...]
  uv run --with earthengine-api python -W ignore -m caspian.whole.whole_ee PROJECT --check
"""

import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import ee
import numpy as np
from pystac_client import Client

from caspian.maps.series import BRIGHT, QA_BAD
from caspian.whole.whole import CRS_EA, H, LEFT, PX_KM2, RES, TOP, W, YEARS, pick

TILE = 2500
THREADS = 8
OUT = "out/whole/votes"


def looks(scene_id):
    """Water and clear bands (0/1) of one Landsat scene, by the whole.py rule."""
    sensor, _, place, day, _, tier = scene_id.split("_")
    img = ee.Image(f"LANDSAT/{sensor}/C02/{tier}_L2/{sensor}_{place}_{day}")
    g, s = ("SR_B3", "SR_B6") if sensor in ("LC08", "LC09") else ("SR_B2", "SR_B5")
    qa, gr, sw = img.select("QA_PIXEL"), img.select(g), img.select(s)
    good = qa.neq(0).And(qa.bitwiseAnd(QA_BAD).eq(0)).And(gr.gt(0)).And(sw.gt(0))
    gr, sw = gr.multiply(2.75e-5).subtract(0.2), sw.multiply(2.75e-5).subtract(0.2)
    index = gr.subtract(sw).divide(gr.add(sw).max(1e-6)).gt(0)
    good = good.And(index.And(gr.gte(BRIGHT)).Not())
    water = good.And(index.Or(qa.bitwiseAnd(128).neq(0)))
    return water.rename("water").addBands(good.rename("clear")).unmask(0).toByte()


def vote(ids):
    total = ee.ImageCollection([looks(i) for i in ids]).sum().unmask(0).toByte()
    out = np.zeros((2, H, W), "u1")

    def tile(rc):
        r, c = rc
        h, w = min(TILE, H - r), min(TILE, W - c)
        req = {"expression": total, "fileFormat": "NUMPY_NDARRAY", "grid": {
            "dimensions": {"width": w, "height": h}, "crsCode": CRS_EA.to_wkt(),
            "affineTransform": {"scaleX": RES, "shearX": 0, "translateX": LEFT + c * RES,
                                "shearY": 0, "scaleY": -RES, "translateY": TOP - r * RES}}}
        for attempt in range(5):
            try:
                a = ee.data.computePixels(req)
                out[0, r:r + h, c:c + w], out[1, r:r + h, c:c + w] = a["water"], a["clear"]
                return
            except Exception as e:
                err = e
                time.sleep(5 * 2 ** attempt)
        raise RuntimeError(f"tile {r},{c}: {err}")

    with ThreadPoolExecutor(THREADS) as pool:
        list(pool.map(tile, [(r, c) for r in range(0, H, TILE) for c in range(0, W, TILE)]))
    return out


def run(year, ids):
    path = f"{OUT}/{year}.npz"
    if os.path.exists(path):
        return
    t0 = time.time()
    water, clear = vote(ids)
    np.savez_compressed(f"{path}.tmp.npz", water=water, clear=clear, scenes=len(ids))
    os.replace(f"{path}.tmp.npz", path)
    print(f"{year}: {len(ids)} scenes, {(time.time() - t0) / 60:.1f} min, seen {(clear > 0).mean():.0%}", flush=True)


def check(year=1995):
    """Earth Engine vote against the vote from the scene masks whole.py saved."""
    w, c = np.zeros((H, W), "u1"), np.zeros((H, W), "u1")
    ids = [line.split(",")[0] for line in open(f"out/whole/lists/{year}.csv")]
    for i in ids:
        z = np.load(f"out/whole/scenes/{i}.npz")
        r0, r1, c0, c1 = z["window"]
        u = lambda k: np.unpackbits(z[k])[:(r1 - r0) * (c1 - c0)].reshape(r1 - r0, c1 - c0)
        w[r0:r1, c0:c1] += u("index") | u("flag")
        c[r0:r1, c0:c1] += u("clear")
    run(year, ids)
    z = np.load(f"{OUT}/{year}.npz")
    both = (c > 0) & (z["clear"] > 0)
    a, b = w[both] * 2 > c[both], z["water"][both] * 2 > z["clear"][both]
    print(f"{year}: seen in both {both.mean():.1%}, only here {((c > 0) & (z['clear'] == 0)).mean():.2%}, "
          f"only there {((c == 0) & (z['clear'] > 0)).mean():.2%}")
    print(f"same answer {(a == b).mean():.3%}; water here {a.sum() * PX_KM2:.0f} km2, there {b.sum() * PX_KM2:.0f} km2")


def main():
    os.makedirs(OUT, exist_ok=True)
    ee.Initialize(project=sys.argv[1], opt_url="https://earthengine-highvolume.googleapis.com")
    if "--check" in sys.argv:
        return check()
    years = [int(y) for y in sys.argv[2:]] or list(YEARS)
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    for year in sorted(years, key=lambda y: (y not in (1995, 2021, 2026), y)):
        run(year, [i.id for i in pick(catalog, year)])


if __name__ == "__main__":
    main()
