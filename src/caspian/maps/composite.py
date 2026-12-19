"""Seam-free picture of the coast for every year, kept as real reflectance.

Per year and band (blue, green, red, near-infrared): the median of up to three
clear summer observations per pixel. Saved as out/refl/<year>.npy
(uint16 reflectance x 10000 + 1, 0 = no clear view) and as the 8-bit colour
picture out/rgb/<year>.npy that the site photos are cut from.
"""

import os
import sys
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import planetary_computer
from pystac_client import Client

from caspian.maps.series import H, QA_BAD, W, YEARS, pick, read

BANDS = ("blue", "green", "red", "nir08")
SLOTS = 3
LO, HI, GAMMA = 0.0, 0.30, 1 / 1.8


def scene(item):
    qa = read(item.assets["qa_pixel"].href)
    clear = (qa != 0) & ((qa & QA_BAD) == 0)
    out = []
    for name in BANDS:
        dn = read(item.assets[name].href)
        refl = np.clip(dn.astype("f4") * 2.75e-5 - 0.2, 0, 1)
        v = (refl * 10000 + 1).astype("u2")
        v[~clear | (dn == 0)] = 0
        out.append(v)
    return np.stack(out)


def median(slots):
    """Median over the filled slots (zeros are empty)."""
    s = np.sort(slots, 0)
    n = (s > 0).sum(0)
    two = ((s[1].astype("u4") + s[2]) // 2).astype("u2")
    return np.where(n == 3, s[1], np.where(n == 2, two, s[2]))


def build(catalog, year):
    if os.path.exists(f"out/refl/{year}.npy"):
        return
    items = pick(catalog, year)
    slots = np.zeros((len(BANDS), SLOTS, H, W), "u2")
    used = failed = 0
    with ThreadPoolExecutor(6) as pool:
        for f in [pool.submit(scene, i) for i in items]:
            try:
                v = f.result()
            except Exception as e:
                failed += 1
                print(f"  {year}: scene failed: {str(e)[:80]}", flush=True)
                continue
            used += 1
            new = v[0] > 0
            for k in range(SLOTS):
                take = new & (slots[0, k] == 0)
                slots[:, k][:, take] = v[:, take]
                new &= ~take
    refl = np.stack([median(slots[b]) for b in range(len(BANDS))])
    np.save(f"out/refl/{year}.npy", refl)
    rgb = np.zeros((3, H, W), "u1")
    for b, src in enumerate((2, 1, 0)):  # red, green, blue
        r = (refl[src].astype("f4") - 1) / 10000
        v = np.clip((r - LO) / (HI - LO), 0, 1) ** GAMMA
        rgb[b] = np.where(refl[src] > 0, (v * 254 + 1).astype("u1"), 0)
    np.save(f"out/rgb/{year}.npy", rgb)
    print(f"{year}: {used} scenes, {failed} failed, clear {(refl[0] > 0).mean():.0%}", flush=True)


def main():
    os.makedirs("out/refl", exist_ok=True)
    os.makedirs("out/rgb", exist_ok=True)
    catalog = Client.open(
        "https://planetarycomputer.microsoft.com/api/stac/v1",
        modifier=planetary_computer.sign_inplace,
    )
    years = [int(a) for a in sys.argv[1:]] or list(YEARS)
    for year in years:
        try:
            build(catalog, year)
        except Exception as e:
            print(f"{year}: FAILED {e}", flush=True)


if __name__ == "__main__":
    sys.exit(main())
