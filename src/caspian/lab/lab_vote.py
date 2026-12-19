"""Data for the "how one pixel is decided" exhibit (site/lab/vote.js).

Takes the scenes series.py picks for summer 2026 that cover a 160x160 window
(60 m grid) on the Kura delta spit and saves, per scene, the raw green and
SWIR1 digital numbers plus the clear and USGS-water flags. The page redoes the
vote from those bytes in the browser; this script redoes it here too and
asserts it equals out/masks/2026.npz on the window, pixel for pixel.

Each site/lab/vote-NN.png is 320 x 160, RGB, no alpha, so a browser canvas
reads the bytes back unchanged:
  left half   R, G = green DN high, low byte   B = bit0 clear, bit1 QA water,
              bit2 no data here (outside the scene's footprint)
  right half  R, G = SWIR1 DN high, low byte   B = 0
DN is zeroed where the pixel is not clear (the vote never reads it).
"""

import json
import os
import sys

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.vrt import WarpedVRT
from rasterio.windows import Window
from rasterio.enums import Resampling

from caspian.maps import series

X0, Y0, N = 752 + 340, 4180 + 544, 160  # window on the full 60 m grid
OUT = "site/lab"
WIN = Window(X0, Y0, N, N)


def read(href):
    """series.read, restricted to the window (same grid, nearest resampling)."""
    with rasterio.open(href) as src, WarpedVRT(
        src, crs=series.CRS_UTM, transform=series.TRANSFORM, width=series.W, height=series.H,
        resampling=Resampling.nearest, nodata=0,
    ) as vrt:
        return vrt.read(1, window=WIN)


def window_scene(item):
    qa = read(item.assets["qa_pixel"].href)
    g = read(item.assets["green"].href)
    s = read(item.assets["swir16"].href)
    clear = (qa != 0) & ((qa & series.QA_BAD) == 0) & (g > 0) & (s > 0)
    return qa, g, s, clear


def decode(png):
    """What the browser sees: DN pairs and flags back out of the PNG."""
    with rasterio.open(png) as src:
        a = src.read().astype("u4")
    assert a.shape == (3, N, 2 * N)
    gl, sw = a[:, :, :N], a[:, :, N:]
    return (gl[0] << 8) | gl[1], (sw[0] << 8) | sw[1], (gl[2] & 1) != 0, (gl[2] & 2) != 0


def main():
    os.makedirs(OUT, exist_ok=True)
    catalog = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1",
                          modifier=planetary_computer.sign_inplace)
    items = series.pick(catalog, 2026)
    print(len(items), "scenes series.py uses for 2026", flush=True)
    kept, failed, outside = [], 0, 0
    for item in items:
        try:
            qa, g, s, clear = window_scene(item)
        except Exception as e:  # series.py drops a failing scene the same way
            failed += 1
            print("  scene failed:", item.id, e, flush=True)
            continue
        if not ((qa != 0) & ((qa & 1) == 0)).any():  # the window is fill: this scene's footprint misses it
            outside += 1
            continue
        kept.append((item.datetime.date().isoformat(), item.properties["platform"], item.id, qa, g, s, clear))
    kept.sort(key=lambda k: (k[0], k[2]))

    for f in os.listdir(OUT):
        if f.startswith("vote-") and f.endswith(".png"):
            os.remove(f"{OUT}/{f}")
    scenes = []
    for i, (date, platform, sid, qa, g, s, clear) in enumerate(kept, 1):
        gd, sd = np.where(clear, g, 0).astype("u4"), np.where(clear, s, 0).astype("u4")
        flags = (clear.astype("u1") | (clear & ((qa & 128) != 0)).astype("u1") << 1
                 | ((qa == 0) | ((qa & 1) != 0)).astype("u1") << 2)
        rgb = np.zeros((3, N, 2 * N), "u1")
        rgb[0, :, :N], rgb[1, :, :N], rgb[2, :, :N] = gd >> 8, gd & 255, flags
        rgb[0, :, N:], rgb[1, :, N:] = sd >> 8, sd & 255
        name = f"vote-{i:02d}.png"
        with rasterio.open(f"{OUT}/{name}", "w", driver="PNG", width=2 * N, height=N, count=3,
                           dtype="uint8", ZLEVEL=9) as dst:
            dst.write(rgb)
        scenes.append({"date": date, "sensor": platform.replace("landsat-", "Landsat "), "id": sid,
                       "file": name, "clear_px": int(clear.sum())})
    for f in os.listdir(OUT):
        if f.startswith("vote-") and f.endswith(".aux.xml"):
            os.remove(f"{OUT}/{f}")

    # the vote, redone from the saved files only
    wsum, csum = np.zeros((N, N), "u1"), np.zeros((N, N), "u1")
    for sc in scenes:
        gd, sd, clear, qaw = decode(f"{OUT}/{sc['file']}")
        g = gd.astype("f4") * 2.75e-5 - 0.2
        s = sd.astype("f4") * 2.75e-5 - 0.2
        water = clear & (((g - s) / np.maximum(g + s, 1e-6) > 0) | qaw)
        wsum += water
        csum += clear
    vote = wsum * 2 > csum

    z = np.load(f"{series.MASKS}/2026.npz")
    full, _, _ = series.load(2026)
    stored = full[Y0:Y0 + N, X0:X0 + N]
    mismatch = int((vote != stored).sum())
    # the window's own largest component must be the global open sea inside it,
    # so the flood fill the page runs over the window finds the same pixels
    sea = series.sea(stored)
    assert (sea == series.sea(full)[Y0:Y0 + N, X0:X0 + N]).all()
    print("scenes in window:", len(scenes), "| outside:", outside, "| failed:", failed,
          "| series.py total for 2026:", int(z["scenes"]))
    print("mismatch vs out/masks/2026.npz:", mismatch, "of", N * N)

    json.dump({"year": 2026, "x0": X0, "y0": Y0, "size": N, "res_m": series.RES,
               "scale": 2.75e-5, "offset": -0.2, "pixels_total": series.W * series.H,
               "years": len(series.YEARS), "scenes": scenes,
               "expect": {"water": int(stored.sum()), "sea": int(sea.sum()),
                          "disagree": int(((wsum > 0) & (wsum < csum)).sum())}},
              open(f"{OUT}/vote.json", "w"), separators=(",", ":"))
    print({f: os.path.getsize(f"{OUT}/{f}") for f in sorted(os.listdir(OUT)) if f.startswith("vote")})
    assert mismatch == 0, "vote from saved files differs from the stored mask"


if __name__ == "__main__":
    sys.exit(main())
