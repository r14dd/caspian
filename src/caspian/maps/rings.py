"""Every year's detected shoreline drawn as one coloured line, pale pink for 1995
through deep magenta for the latest year, on a see-through layer that sits over a
single satellite photo. One image that shows the sea stepping back."""

import json
import os

import numpy as np
import rasterio
from scipy import ndimage

from caspian.maps.frames import BASELINE, REGIONS, window
from caspian.maps.series import MASKS, YEARS, load, sea

PHOTO_YEAR = 2026  # latest year; no pass edge in Kura, Absheron, Gizil-Aghaj (whole coast still has them)
# pink to magenta: yellow and red mean "this year's shoreline" and "exposed seabed" on the page
PALE, MID, DARK = np.array([253, 224, 221]), np.array([247, 104, 161]), np.array([122, 1, 119])


def fill_specks(open_sea, min_px=60):
    """Treat land specks under 0.2 km2 inside the sea as sea: mostly sensor stripes."""
    labels, n = ndimage.label(~open_sea)
    small = np.bincount(labels.ravel()) < min_px
    small[0] = False
    return open_sea | small[labels]


def main():
    years = [y for y in YEARS if y >= BASELINE and os.path.exists(f"{MASKS}/{y}.npz")]
    prev, seas = None, {}
    for y in [y for y in YEARS if os.path.exists(f"{MASKS}/{y}.npz")]:
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        if y in years:
            seas[y] = fill_specks(sea(w))
    # land that shows up in the sea for one year only is sensor noise, not shore
    seas = {y: seas[y] | (seas[y - 1] & seas[y + 1]) if y - 1 in seas and y + 1 in seas else seas[y]
            for y in years}
    colors = {}
    for i, y in enumerate(years):
        t = i / (len(years) - 1)
        a, b, u = (PALE, MID, t * 2) if t < 0.5 else (MID, DARK, t * 2 - 1)
        colors[y] = tuple(int(v) for v in np.round(a + (b - a) * u))
    for rid, (name, bbox, step) in REGIONS.items():
        r, c = window(bbox, step)
        shape = seas[years[0]][r, c].shape
        rgba = np.zeros((4, *shape), "u1")
        for y in years:  # later years on top
            m = seas[y][r, c]
            line = m & ~ndimage.binary_erosion(m, border_value=1)
            for b in range(3):
                rgba[b][line] = colors[y][b]
            rgba[3][line] = 255
        os.makedirs("site/rings", exist_ok=True)
        with rasterio.open(f"site/rings/{rid}.png", "w", driver="PNG", width=shape[1], height=shape[0],
                           count=4, dtype="uint8") as dst:
            dst.write(rgba)
    json.dump({"photo_year": PHOTO_YEAR, "years": years,
               "colors": {str(y): "#%02x%02x%02x" % colors[y] for y in years}},
              open("site/rings.json", "w"), indent=1)
    for junk in [os.path.join(d, f) for d, _, fs in os.walk("site") for f in fs if f.endswith(".aux.xml")]:
        os.remove(junk)


if __name__ == "__main__":
    main()
