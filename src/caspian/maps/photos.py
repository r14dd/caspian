"""Site assets for the satellite view: one photo per region per year, plus a
see-through layer with the shoreline the code detected that year (yellow) and
the 1995 shoreline (red)."""

import json
import os

import numpy as np
import rasterio
from scipy import ndimage

from caspian.maps.frames import BASELINE, REGIONS, window
from caspian.maps.series import MASKS, YEARS, load, sea

NOW_LINE, THEN_LINE = (0xFF, 0xE1, 0x4D), (0xC8, 0x55, 0x3D)


def edge(mask):
    """Two-pixel line along the inside edge of a mask."""
    return mask & ~ndimage.binary_erosion(mask, iterations=2, border_value=1)


def main():
    years = [y for y in YEARS if os.path.exists(f"{MASKS}/{y}.npz") and os.path.exists(f"out/rgb/{y}.npy")]
    water, prev = {}, None
    for y in [y for y in YEARS if os.path.exists(f"{MASKS}/{y}.npz")]:
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        water[y] = prev = w
    base = sea(water[BASELINE])
    for y in years:
        rgb = np.load(f"out/rgb/{y}.npy")
        now = sea(water[y])
        for rid, (name, bbox, step) in REGIONS.items():
            os.makedirs(f"site/photos/{rid}", exist_ok=True)
            os.makedirs(f"site/overlay/{rid}", exist_ok=True)
            r, c = window(bbox, step)
            img = rgb[:, r, c]
            with rasterio.open(f"site/photos/{rid}/{y}.jpg", "w", driver="JPEG", width=img.shape[2],
                               height=img.shape[1], count=3, dtype="uint8", QUALITY=82) as dst:
                dst.write(img)
            then_e, now_e = edge(base[r, c]), edge(now[r, c])
            rgba = np.zeros((4, *now_e.shape), "u1")
            for mask, col in ((then_e, THEN_LINE), (now_e, NOW_LINE)):
                for b in range(3):
                    rgba[b][mask] = col[b]
                rgba[3][mask] = 255
            with rasterio.open(f"site/overlay/{rid}/{y}.png", "w", driver="PNG", width=now_e.shape[1],
                               height=now_e.shape[0], count=4, dtype="uint8") as dst:
                dst.write(rgba)
        print(y, flush=True)
    for junk in [os.path.join(d, f) for d, _, fs in os.walk("site") for f in fs if f.endswith(".aux.xml")]:
        os.remove(junk)
    data = json.load(open("site/data.json"))
    data["photos"] = True
    data["photo_years"] = years
    json.dump(data, open("site/data.json", "w"), indent=1)


if __name__ == "__main__":
    main()
