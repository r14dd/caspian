"""Look at every "new" island (and the ten biggest old ones) in Sentinel-2 10 m.

For each island in site/islands.json with "new": true, plus the ten largest with
"new": false: cut a true-colour chip around its latest box from the least cloudy
June-September Sentinel-2 L2A scene of its last year, and cut the same area from
the project's own 60 m pictures (out/rgb/<year>.npy) for its birth and last year.
Images land in out/islands_review/. The kind of each island (natural / man-made /
unclear) was decided by eye from those images and is kept in VERDICTS; the script
writes site/islands_review.json from them once every island has one.
"""

import json
import os
import time

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import Affine
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform as warp_transform

from caspian.maps.series import CRS_UTM, TRANSFORM

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
OUT = "out/islands_review"
RGB = "out/rgb"
REVIEWED = "2026-12-15"
MIN_SPAN_M = 2000  # chip is at least 2 km x 2 km
MARGIN_PX = 10  # 60 m pixels of context around the box
S2_FIRST_YEAR = 2016  # earlier islands are viewed in the earliest good Sentinel-2 year
S2_UP = 3
PROJECT_UP = 8
MAX_SIDE = 1800  # keep big chips viewable
OUTLINE = (255, 0, 255)
OLD_TOP = 10

# id -> (kind, note); filled in after looking at the chips
VERDICTS: dict[str, tuple[str, str]] = {
    # new islands
    "636": ("natural", "Soft-edged mud flat island of the delta coast in the 60 m pictures (1996, 2010), now part of the mainland; a straight shore embankment and salt ponds lie beside it, not on it. Viewed in 2016, the earliest good Sentinel-2 summer."),
    "653": ("natural", "Irregular sand and shell spit complex with lagoons and sediment colours, grown from a thin bar chain in 1996; a few straight parallel bars on its flank, no structures."),
    "655": ("natural", "Reed and marsh strip on the delta front, now joined to land; viewed in 2016, after it merged."),
    "4227": ("natural", "Pale shell and sand bar with vegetated flats and curved, soft outline, in open shoal water."),
    "656": ("natural", "Long curved sandy ridge off the coast, soft outline; a causeway crosses the neighbouring land tongue just beside the box, not the ridge itself. Viewed in 2018."),
    "677": ("natural", "Small sand spit fragment in a chain of parallel sand bars; viewed in 2016 after it merged."),
    "767": ("natural", "Vegetated mud island with irregular, soft outline between marsh lobes; viewed in 2018."),
    "4296": ("natural", "Narrow sand spit with a small pond, curved outline, no structures."),
    "693": ("natural", "Beach-ridge sand spit with curved ridges and a soft outline; viewed in 2016 after it merged."),
    "4341": ("unclear", "Long thin white sand bar in deep dark water with hair-thin straight tails running past both ends; could be a barrier bar or a dredged-fill causeway, not decidable at 10 m."),
    "3952": ("natural", "Triangular mud and reed island in turbid river-mouth water, soft outline."),
    "1931": ("natural", "Gravel and mud edge of the delta coast with beach ridges, now joined to land; viewed in 2016."),
    "806": ("unclear", "Sand spit with a thin straight finger and a small built-looking junction at one end; could be a pier or a natural spit tip."),
    "3955": ("natural", "Vegetated mud island with soft, irregular edges next to turbid inflow; viewed in 2021."),
    "4247": ("unclear", "Row of near-rectangular brown blocks with straight parallel gaps beside a sand spit, unchanged 2015-2020; next to a mud-volcano island complex, so could be mud flows or compartments."),
    "4363": ("natural", "Narrow vegetated sand and mud spit with soft outline in turbid water."),
    "694": ("natural", "Soft-edged mud flat on the delta coast (60 m pictures 1997, 2003), now part of the mainland; viewed in 2016."),
    "4358": ("natural", "Vegetated sand and mud bar along a channel, soft elongated outline, no straight edges."),
    "3887": ("natural", "Sand and shell spit fragment in a chain of parallel bars, soft outline."),
    "3979": ("unclear", "Irregular crescent mud bank, but its lower part shows pale flat rectangular platforms; they start as soft round patches in 2012 and square off by 2018, same complex as 4247 and 33. Viewed in 2018."),
    "3794": ("natural", "Gravel and sand tip on the edge of a mud flat, soft outline; viewed in 2016 after it joined the land."),
    # ten largest old islands, labels only
    "1": ("natural", "Large sandy delta-front island with beach ridges and lagoons; natural."),
    "4300": ("unclear", "Large island, natural land but heavily built over: a town, oil-field roads and pads, piers, and a road bridge to the mainland."),
    "6": ("natural", "Large natural sand-spit island with a small village and one short pier."),
    "5": ("unclear", "Same large built-over island as 4300 (town, oil-field structures, road bridge); viewed in 2016."),
    "9": ("natural", "Vegetated delta land now joined to the mainland, next to a highway; viewed in 2016."),
    "33": ("natural", "Spit with mud-volcano cone and mud-flow banks; a row of dark rectangular blocks hangs off its side."),
    "11": ("natural", "Mud-volcano island with domes and ridged shoreline; a small harbour basin sits at one corner."),
    "21": ("natural", "Reed and marsh margin on the delta front, now joined to land; viewed in 2016."),
    "10": ("unclear", "Tiny shoal that went under water; nothing visible at 10 m in 2016."),
    "42": ("natural", "Rounded pale sand and clay island with a thin sand tail, soft outline."),
}


def pick_islands(isl):
    new = [i for i in isl if i["new"]]
    old = sorted((i for i in isl if not i["new"]), key=lambda i: -i["peak_km2"])[:OLD_TOP]
    return new + old


def chip_geometry(box):
    """Chip rectangle in 60 m grid pixels, centred on the box: (col0, row0, cols, rows)."""
    x0, y0, x1, y1 = box
    min_px = -(-MIN_SPAN_M // 60)
    cols = max(min_px, x1 - x0 + 2 * MARGIN_PX)
    rows = max(min_px, y1 - y0 + 2 * MARGIN_PX)
    cx, cy = (x0 + x1) // 2, (y0 + y1) // 2
    return cx - cols // 2, cy - rows // 2, cols, rows


def centre_lonlat(box):
    x0, y0, x1, y1 = box
    e, n = TRANSFORM * ((x0 + x1) / 2, (y0 + y1) / 2)
    lon, lat = warp_transform(CRS_UTM, "EPSG:4326", [e], [n])
    return lon[0], lat[0]


def write_png(path, arr):
    with rasterio.open(path, "w", driver="PNG", width=arr.shape[2], height=arr.shape[1],
                       count=3, dtype="uint8") as dst:
        dst.write(arr)


def draw_box(img, x0, y0, x1, y1):
    h, w = img.shape[1:]
    x0, x1 = max(0, x0), min(w - 1, x1)
    y0, y1 = max(0, y0), min(h - 1, y1)
    for c, v in enumerate(OUTLINE):
        img[c, y0, x0:x1 + 1] = v
        img[c, y1, x0:x1 + 1] = v
        img[c, y0:y1 + 1, x0] = v
        img[c, y0:y1 + 1, x1] = v


def read_chip(href, col0, row0, cols, rows):
    """10 m RGB window on the project grid (60 m pixel multiples), retried 3 times."""
    tf = Affine(10, 0, TRANSFORM.c + col0 * 60, 0, -10, TRANSFORM.f - row0 * 60)
    last = None
    for attempt in range(3):
        try:
            with rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR",
                              CPL_VSIL_CURL_ALLOWED_EXTENSIONS=".tif,.tiff"):
                with rasterio.open(href) as src, WarpedVRT(
                    src, crs=CRS_UTM, transform=tf, width=cols * 6, height=rows * 6,
                    resampling=Resampling.nearest, src_nodata=0, nodata=0,
                ) as vrt:
                    return vrt.read([1, 2, 3])
        except Exception as e:  # network hiccup: wait and try again
            last = e
            time.sleep(2 * (attempt + 1))
    raise last


def chip_quality(chip):
    """(empty share, bright-cloud share) of a chip; both should be near zero."""
    empty = float((chip.max(axis=0) == 0).mean())
    cloud = float((chip.min(axis=0) > 175).mean())
    return empty, cloud


def best_chip(catalog, lon, lat, first_year, geom):
    """Least cloudy usable summer scene, starting at first_year and moving later."""
    col0, row0, cols, rows = geom
    for year in range(first_year, 2027):
        items = catalog.search(
            collections=["sentinel-2-l2a"],
            bbox=(lon - 0.005, lat - 0.005, lon + 0.005, lat + 0.005),
            datetime=f"{year}-06-01/{year}-09-30",
            query={"eo:cloud_cover": {"lt": 60}},
        ).item_collection()
        items = sorted(items, key=lambda i: i.properties["eo:cloud_cover"])[:6]
        best = None
        for it in items:
            try:
                chip = read_chip(it.assets["visual"].href, col0, row0, cols, rows)
            except Exception as e:
                print(f"    read failed {it.id}: {e}")
                continue
            empty, cloud = chip_quality(chip)
            score = empty * 3 + cloud
            if best is None or score < best[0]:
                best = (score, chip, it.id, year)
            if empty < 0.02 and cloud < 0.05:
                break
        if best and best[0] < 0.3:
            return best[1], best[2], best[3]
    return None


def s2_image(chip, box, geom):
    col0, row0, cols, rows = geom
    up = max(1, min(S2_UP, MAX_SIDE // chip.shape[2]))
    img = np.repeat(np.repeat(chip, up, axis=1), up, axis=2)
    k = 6 * up
    draw_box(img, (box[0] - col0) * k, (box[1] - row0) * k, (box[2] - col0) * k, (box[3] - row0) * k)
    return img


def project_image(year, geom):
    path = f"{RGB}/{year}.npy"
    if not os.path.exists(path):
        return None
    col0, row0, cols, rows = geom
    a = np.load(path, mmap_mode="r")
    h, w = a.shape[1:]
    out = np.zeros((3, rows, cols), "u1")
    r0, r1 = max(row0, 0), min(row0 + rows, h)
    c0, c1 = max(col0, 0), min(col0 + cols, w)
    out[:, r0 - row0:r1 - row0, c0 - col0:c1 - col0] = a[:, r0:r1, c0:c1]
    up = max(1, min(PROJECT_UP, MAX_SIDE // cols))
    return np.repeat(np.repeat(out, up, axis=1), up, axis=2)


def review(isl, catalog):
    iid = str(isl["id"])
    years = sorted(isl["years"], key=int)
    born, last = int(years[0]), int(years[-1])
    box = isl["years"][years[-1]]["box"]
    lon, lat = centre_lonlat(box)
    geom = chip_geometry(box)
    info = {"lon": round(lon, 5), "lat": round(lat, 5), "born": born, "last": last,
            "w_m": (box[2] - box[0]) * 60, "h_m": (box[3] - box[1]) * 60,
            "km2": isl["years"][years[-1]]["km2"], "image_year": None, "s2_scene": None}
    s2_path = f"{OUT}/{iid}_s2.png"
    meta_path = f"{OUT}/{iid}_s2.json"
    if os.path.exists(s2_path) and os.path.exists(meta_path):
        info.update(json.load(open(meta_path)))
    else:
        got = best_chip(catalog, lon, lat, max(last, S2_FIRST_YEAR), geom)
        if got:
            chip, scene, year = got
            write_png(s2_path, s2_image(chip, box, geom))
            info["image_year"], info["s2_scene"] = year, scene
            json.dump({"image_year": year, "s2_scene": scene}, open(meta_path, "w"))
    for y in sorted({born, last}):
        p = project_image(y, geom)
        if p is not None:
            write_png(f"{OUT}/{iid}_{y}.png", p)
    return iid, info


def main():
    os.makedirs(OUT, exist_ok=True)
    isl = json.load(open("site/islands.json"))["islands"]
    catalog = Client.open(STAC, modifier=planetary_computer.sign_inplace)
    infos = {}
    for i in pick_islands(isl):
        iid, info = review(i, catalog)
        infos[iid] = info
        print(f"#{iid} new={i['new']} {info['born']}-{info['last']} {info['w_m']}x{info['h_m']} m "
              f"lon {info['lon']} lat {info['lat']} s2 {info['image_year']} {info['s2_scene']}", flush=True)
    json.dump(infos, open(f"{OUT}/index.json", "w"), indent=1)
    missing = [k for k in infos if k not in VERDICTS]
    if missing:
        print("no verdict yet for:", ", ".join(missing))
        return
    res = {}
    for iid, info in infos.items():
        kind, note = VERDICTS[iid]
        res[iid] = {"kind": kind, "lon": info["lon"], "lat": info["lat"], "note": note,
                    "image_year": info["image_year"]}
    with open("site/islands_review.json", "w") as f:
        json.dump({"reviewed": REVIEWED, "method": "Sentinel-2 10 m true-colour chips, viewed one by one",
                   "islands": res}, f, indent=1)
    print("wrote site/islands_review.json")


if __name__ == "__main__":
    main()
