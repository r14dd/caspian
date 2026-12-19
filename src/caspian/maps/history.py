"""Per-pixel memory for the page's point probe: for every pixel of every region,
one bit per year saying whether the code saw water there (1) or land (0).

The bits for a region are packed into the red, green and blue bytes of two
PNGs (24 years in the first, the rest in the second), in the order of the
`years` list in site/history.json. No alpha channel, so a browser canvas reads
the bytes back unchanged.
"""

import json
import os

import numpy as np
import rasterio

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import MASKS, YEARS, load


def main():
    years, water, prev = [], [], None
    for y in YEARS:
        if not os.path.exists(f"{MASKS}/{y}.npz"):
            continue
        w, seen, _ = load(y)
        if prev is not None:  # unseen pixels keep last year's value, as everywhere else
            w = np.where(seen, w, prev)
        prev = w
        years.append(int(y))
        water.append(w)
    assert len(years) <= 48
    os.makedirs("site/history", exist_ok=True)
    for rid, (_, bbox, step) in REGIONS.items():
        r, c = window(bbox, step)
        bits = np.zeros(water[0][r, c].shape, "u8")
        for i, w in enumerate(water):
            bits |= w[r, c].astype("u8") << np.uint64(i)
        for name, shift in (("a", 0), ("b", 24)):
            part = (bits >> np.uint64(shift)) & np.uint64(0xFFFFFF)
            rgb = np.stack([(part >> np.uint64(8 * k)) & np.uint64(0xFF) for k in range(3)]).astype("u1")
            with rasterio.open(f"site/history/{rid}_{name}.png", "w", driver="PNG", width=rgb.shape[2],
                               height=rgb.shape[1], count=3, dtype="uint8") as dst:
                dst.write(rgb)
    json.dump({"years": years}, open("site/history.json", "w"))
    for junk in [os.path.join("site/history", f) for f in os.listdir("site/history") if f.endswith(".aux.xml")]:
        os.remove(junk)
    print(len(years), "years;", {f: os.path.getsize(f"site/history/{f}") // 1024 for f in sorted(os.listdir("site/history"))})


if __name__ == "__main__":
    main()
