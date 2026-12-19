"""Data for the 1977 against 2024 exhibit (site/lab/kura77.js): the Kura delta, same water level, 47 years apart.

Uses caspian.lab.ground_1977 as it stands: the cached scene masks in out/ground_1977 (read only),
the same image lists, vote, open-sea rule and edge distance (140.4 m), and stops unless it gets the published
31.14 km2 of new ground. Needs the network for the two pictures (Planetary Computer) and the scene lists.

Both pictures are made by one recipe from the same two bands, green and near-infrared, on the 60 m grid
(Landsat 8 is averaged 2 x 2 to it, as in the vote): the water index of the scene against its own Otsu
threshold from the cache (the one the vote used) blends land into water over a short span; land is shaded
by its near-infrared light between two paper tones, water by its near-infrared light between two blues,
each image stretched on its own 2nd to 98th percentile, both blurred by one pixel so the older sensor's
striping and the newer one's fine grain read alike. Pixels the scene did not see clearly take the nearest
clear pixel. Pictures: 1977-08-21 (Landsat 2, the clearest) and 2024-08-27 (Landsat 8, the nearest date).

kura77_over.png (2 x the picture size, palette, mostly transparent) holds the new ground (sea in 1977, no
water in 2024, patches wider than 140 m) as red and the 1977 open-sea edge as yellow. The lost-ground
map is computed by ground() and is not written anywhere.

Run from the repo root: nice -n 19 uv run --frozen python -W ignore -m caspian.lab.lab_kura77
"""

import json

import numpy as np
import rasterio
from pystac_client import Client
from rasterio.shutil import copy as rcopy
from scipy import ndimage

from caspian.lab import ground_1977 as G

OUT = "site/lab/kura77"
PIC77, PIC24 = "LM02_L1TP_179033_19770821_02_T2", "LC08_L2SP_166033_20240827_02_T1"
LAND, WATER = ((214, 207, 192), (244, 241, 232)), ((62, 108, 174), (88, 132, 192))
SOFT = 1.0  # pixels of Gaussian blur on the index and the near-infrared light, the same for both pictures
SPAN = 0.06  # index span over which land turns to water
PUBLISHED = 31.14
CROP = 895  # rows kept: below this the window cuts a bay of 1977 water off from the open sea, so it is dry in 2024 but not counted


def stretch(v, m):
    lo, hi = np.percentile(v[m], (2, 98))
    return np.clip((v - lo) / (hi - lo + 1e-9), 0, 1)


def render(idx, clear, nir, thr):
    """Land and water blended by the index around the scene's own threshold, shaded by near-infrared light."""
    if not clear.all():  # unseen pixels take the nearest clear one
        _, (ri, ci) = ndimage.distance_transform_edt(~clear, return_indices=True)
        idx, nir = idx[ri, ci], nir[ri, ci]
    idx, nir = ndimage.gaussian_filter(idx, SOFT), ndimage.gaussian_filter(nir, SOFT)
    wet = np.clip((idx - thr) / SPAN * .5 + .5, 0, 1)[..., None]
    water, land = idx > thr, idx <= thr
    t = np.where(water, stretch(nir, water), stretch(nir, land))[..., None]
    mix = lambda pair: np.array(pair[0]) * (1 - t) + np.array(pair[1]) * t
    return np.clip(mix(LAND) * (1 - wet) + mix(WATER) * wet, 0, 255).astype("u1")


def jpeg(rgb, path, q=84):
    h, w, _ = rgb.shape
    with rasterio.MemoryFile() as mem:
        with mem.open(driver="GTiff", width=w, height=h, count=3, dtype="uint8") as d:
            d.write(rgb.transpose(2, 0, 1))
        with mem.open() as src:
            rcopy(src, path, driver="JPEG", quality=q)


def main():
    res = json.load(open(G.RESULT))
    kura, stable = res["kura"], res["stable"]
    d_m = kura["min_edge_distance_m"]
    cat = Client.open(G.CAT)
    used = {r["id"] for r in kura["mss"]["images"] if "dropped" not in r}
    items = [i for i in G.mss_items(cat, "kura") if i.id in used]
    assert len(items) == 3, [i.id for i in items]
    W = G.win(G.BOX["kura"])
    G.coast_band(W, "kura")
    ms = [G.scene_mask(i, "mss", "kura") for i in items]
    water, seen = G.vote(ms)
    m77 = (G.tidy(water, seen), water, seen)
    m24, _ = G.tm_sea(cat, "kura", 2024)
    new, lost, a_new, a_lost = G.ground(m77, m24, d_m)
    assert abs(a_new - PUBLISHED) < 0.01, f"new ground {a_new} km2, published {PUBLISHED}"
    print("gate: new ground", round(a_new, 2), "km2, as published", flush=True)
    assert not new[CROP:].any(), "the crop would remove counted new ground"
    cut = G.opened(m77[1] & ~m77[0] & ~m24[1] & m77[2] & m24[2], d_m)[CROP:]
    print("cropped away, not counted:", round(float(cut.sum() * G.RES * G.RES / 1e6), 2), "km2 of 1977 water cut off by the window edge", flush=True)
    del lost, a_lost, cut

    i77 = next(i for i in items if i.id == PIC77)
    i24 = next(i for i in G.tm_items_year(cat, "kura", 2024) if i.id == PIC24)
    idx, clear, nir = G.mss_index(i77, W)
    pic77 = render(idx, clear, nir, G.scene_mask(i77, "mss", "kura")[2])
    idx, clear, nir = G.tm_index(i24, W)
    pic24 = render(idx, clear, nir, G.scene_mask(i24, "tm", "kura")[2])
    jpeg(pic77[:CROP], f"{OUT}_1977.jpg")
    jpeg(pic24[:CROP], f"{OUT}_2024.jpg")

    up = lambda m: np.kron(m, np.ones((2, 2), bool))
    sea77 = up(m77[0])
    edge = sea77 & ~ndimage.binary_erosion(sea77, iterations=5, border_value=1)
    over = np.zeros((2 * CROP, sea77.shape[1]), "u1")
    over[up(new)[:2 * CROP]] = 1
    over[edge[:2 * CROP]] = 2
    with rasterio.open(f"{OUT}_over.png", "w", driver="PNG", width=over.shape[1], height=over.shape[0], count=1, dtype="uint8") as d:
        d.write(over, 1)
        d.write_colormap(1, {0: (0, 0, 0, 0), 1: (200, 85, 61, 120), 2: (240, 190, 0, 255)})

    y = stable["years"][str(stable["matching_year"])]
    out = {"width": int(W.w), "height": CROP, "new_km2": int(round(a_new)), "new_half_km2": int(round(kura["new_range_km2"])),
           "gauge_km": int(round(y["length_km"])), "gauge_m": int(np.ceil(abs(y["median_shift_m"]))),
           "gauge_spread_m": int(round(y["spread_s_m"], -1))}
    with open(f"{OUT}.json", "w") as f:
        json.dump(out, f, separators=(",", ":"))
    print(json.dumps(out), flush=True)


if __name__ == "__main__":
    main()
