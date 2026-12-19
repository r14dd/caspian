"""Our 2021 summer water vote for the whole Caspian against ESA WorldCover 2021, per basin.

Metric as in validate.py: inside 5 km either side of our open-sea edge, pixels we
saw and WorldCover has a class for; offset_m = (our water area - theirs) / edge
length, so negative means we have less water. Water in WorldCover is class 80
(permanent water bodies). Basins are split at 44.5 N and 40.3 N as in whole_area.py.
The open sea is labelled on the full grid; the basin lines, the box below and the
coast box only decide which pixels are scored. For information the class make-up of
the pixels only we call water is printed per basin; it is not part of the pass mark.

PASS MARK: |offset_m| <= 60 in each of the three basins (one pixel). It was fixed
before the first run. No class, band width, box or mark changes after the numbers
are seen. This measures agreement between two maps, not truth.

Left out: Kara-Bogaz-Gol, because the 1995 sea in the exposed-seabed figure does not
include it. Box lon 52.95 to 55.0, lat 40.55 to 42.3, unchanged from the first guess.
The 1995 open sea inside it is computed and printed (sea_1995_in_box_km2); it was 0.0 km2.

Self-check: the same code inside the box of the Azerbaijani-coast map (series.BBOX).
validate.py logged net -25 km2, offset about -25 m, IoU 0.992 there; flagged if the
offset differs by more than 25 m. --coast-only prints only this.

Run from the repo root: nice -n 19 uv run --frozen python -W ignore -m caspian.whole.whole_check out/whole [--coast-only]
"""

import json
import os
import sys
import time

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform, transform_bounds
from scipy import ndimage

from caspian.maps.series import BBOX as COAST
from caspian.checks.validate import BAND_KM, STAC, codes, compare, item_year
from caspian.whole.whole import BBOX, CRS_EA, H, LEFT, PX_KM2, RES, TOP, W, scene_window
from caspian.whole.whole_area import open_sea, rows_at, vote

YEAR = 2021
PASS_M = 60
KBG = (52.95, 40.55, 55.0, 42.3)
LOGGED_OFFSET_M, FLAG_M = -25, 25
MARGIN = 90  # pixels; more than the 5 km band (84), so the band is right at the crop edge
CACHE, OUT = "out/whole/worldcover_2021.npy", "out/whole/check_2021.json"


def read_tile(href, win, nodata):
    r0, r1, c0, c1 = win
    t = from_origin(LEFT + c0 * RES, TOP - r0 * RES, RES, RES)
    for attempt in range(4):
        try:
            # signed here, not when the list was made: the links expire within the hour
            with rasterio.Env(GDAL_NUM_THREADS="4", GDAL_CACHEMAX=256, GDAL_HTTP_MAX_RETRY="3"):
                with rasterio.open(planetary_computer.sign(href)) as src:
                    if src.nodata is not None and int(src.nodata) != nodata:
                        raise ValueError(f"file nodata {src.nodata} differs from metadata {nodata}")
                    with WarpedVRT(src, crs=CRS_EA, transform=t, width=c1 - c0, height=r1 - r0,
                                   resampling=Resampling.mode, src_nodata=nodata, nodata=nodata) as vrt:
                        return vrt.read(1)
        except ValueError:
            raise
        except Exception as e:
            err = e
            time.sleep(5 * 2 ** attempt)
    raise RuntimeError(f"tile unreadable after 4 tries: {err}")


def worldcover(plain):
    """uint8 class mosaic on the grid (0 = no data), each tile warped into its own window."""
    asset = plain.get_collection("esa-worldcover").extra_fields["item_assets"]["map"]
    names = {c["value"]: c["description"] for c in asset["classification:classes"]}
    code, nodata, _ = codes("worldcover", plain.get_collection("esa-worldcover"))
    if os.path.exists(CACHE):
        return np.load(CACHE), code, names
    mosaic = np.full((H, W), nodata, "u1")
    for item in (i for i in plain.search(collections=["esa-worldcover"], bbox=BBOX).items() if item_year(i) == YEAR):
        t0, win = time.time(), scene_window(item)
        if win[1] <= win[0] or win[3] <= win[2]:
            continue
        tile = read_tile(item.assets["map"].href, win, nodata)  # a failed tile raises: no partial mosaic is cached
        part = mosaic[win[0]:win[1], win[2]:win[3]]
        fresh = (part == nodata) & (tile != nodata)
        part[fresh] = tile[fresh]
        print(f"    {item.id}: {time.time() - t0:.0f}s", flush=True)
    tmp = CACHE + ".tmp.npy"
    np.save(tmp, mosaic)
    os.replace(tmp, CACHE)
    return mosaic, code, names


def box_window(box, margin=0):
    l, b, r, t = transform_bounds("EPSG:4326", CRS_EA, *box, densify_pts=101)
    return (max(int((TOP - t) // RES) - margin, 0), min(int((TOP - b) // RES) + 1 + margin, H),
            max(int((l - LEFT) // RES) - margin, 0), min(int((r - LEFT) // RES) + 1 + margin, W))


def in_box(box, win, step=20):
    """Pixels of a window inside a lon/lat box, tested on 20-pixel blocks as whole_area.py does."""
    r0, r1, c0, c1 = win
    br, bc = np.arange(r0 // step, -(-r1 // step)), np.arange(c0 // step, -(-c1 // step))
    cols, rows = np.meshgrid(bc, br)
    lon, lat = map(np.array, transform(CRS_EA, "EPSG:4326", LEFT + (cols.ravel() + .5) * step * RES,
                                       TOP - (rows.ravel() + .5) * step * RES))
    m = ((lon > box[0]) & (lon < box[2]) & (lat > box[1]) & (lat < box[3])).reshape(cols.shape)
    m = np.repeat(np.repeat(m, step, 0), step, 1)
    return m[r0 - br[0] * step:r1 - br[0] * step, c0 - bc[0] * step:c1 - bc[0] * step]


def sea_1995_in_box():
    """km2 of the 1995 open sea inside the Kara-Bogaz-Gol box (near zero if the box is right)."""
    ids = [l.split(",")[0] for l in open("out/whole/lists/1995.csv")]
    root = "out/whole" if all(os.path.exists(f"out/whole/scenes/{i}.npz") for i in ids) else "out/whole_cloud"
    sea = open_sea(vote(root, 1995)[0])
    win = box_window(KBG)
    return root, round(float((sea[win[0]:win[1], win[2]:win[3]] & in_box(KBG, win)).sum() * PX_KM2), 1)


def band_edge(sea, seen):
    """The 5 km band and the shore of an already labelled open sea, as validate.band_and_edge."""
    reach = BAND_KM * 1000 / RES
    band = sea & (ndimage.distance_transform_edt(sea) <= reach)
    band |= ~sea & (ndimage.distance_transform_edt(~sea) <= reach)
    edge = sea & ~ndimage.binary_erosion(sea, border_value=1)  # the frame edge is not a shoreline
    edge &= ~ndimage.binary_dilation(~seen)  # nor is the rim of never-seen pixels
    return band & seen, edge


def region(water, seen, sea, wc, code, names, win, keep):
    sl = np.s_[win[0]:win[1], win[2]:win[3]]
    band, edge = band_edge(sea[sl], seen[sl])
    band &= keep
    edge &= keep
    ours, theirs, valid = water[sl], wc[sl] == code, wc[sl] != 0
    row = compare(ours, theirs, valid, band, edge, {})
    only = np.bincount(wc[sl][ours & ~theirs & band & valid], minlength=256) * PX_KM2
    return {"our_only_km2": row["proj_only_km2"], "their_only_km2": row["prod_only_km2"], "net_km2": row["net_km2"],
            "iou": row["iou"], "edge_km": row["edge_km"], "band_valid_frac": row["band_valid_frac"],
            "offset_m": row["offset_m"],
            "our_only_by_class_km2": {names[c]: round(float(only[c]), 1) for c in np.flatnonzero(only)}}


def main():
    root, coast_only = sys.argv[1], "--coast-only" in sys.argv
    plain = Client.open(STAC)  # metadata and search need no token
    out = {"year": YEAR, "root": root, "pass_mark_offset_m": PASS_M}
    if not coast_only:
        out["sea_1995_in_box_root"], out["sea_1995_in_box_km2"] = sea_1995_in_box()
    wc, code, names = worldcover(plain)
    water, seen = vote(root, YEAR)
    sea = open_sea(water)

    win = box_window(COAST, MARGIN)
    coast = region(water, seen, sea, wc, code, names, win, in_box(COAST, win))
    coast["flag"] = coast["offset_m"] is None or abs(coast["offset_m"] - LOGGED_OFFSET_M) > FLAG_M
    out["coast_check"] = coast
    print(json.dumps({"coast_check": coast}, indent=1), flush=True)
    if coast_only:
        return

    cols = np.flatnonzero(sea.any(0))
    c0, c1 = max(cols[0] - MARGIN, 0), min(cols[-1] + 1 + MARGIN, W)
    n, m = rows_at(44.5), rows_at(40.3)
    spans = {"north": (0, n.max()), "middle": (n.min(), m.max()), "south": (m.min(), H)}
    out["basins"] = {}
    for name, (a, b) in spans.items():
        win = (max(a - MARGIN, 0), min(b + 1 + MARGIN, H), c0, c1)
        rr = np.arange(win[0], win[1])[:, None]
        cut = {"north": rr < n[c0:c1], "middle": (rr >= n[c0:c1]) & (rr < m[c0:c1]), "south": rr >= m[c0:c1]}[name]
        keep = cut & ~in_box(KBG, win)
        out["basins"][name] = region(water, seen, sea, wc, code, names, win, keep)
        del keep, cut
    out["pass"] = {k: v["offset_m"] is not None and abs(v["offset_m"]) <= PASS_M for k, v in out["basins"].items()}
    out["all_pass"] = all(out["pass"].values())
    print(json.dumps(out, indent=1))
    json.dump(out, open(OUT, "w"), indent=1)


if __name__ == "__main__":
    main()
