"""What did the seabed uncovered since 1995 become? ESA WorldCover 2021 classes over the 644 km2 mask.

Reads:  out/masks/YEAR.npz (via caspian.maps.series), site/data.json (region windows),
        out/validate/worldcover_2021.npy (WorldCover v200 on the 60 m grid, written by
        caspian.checks.validate with mode resampling; 0 = no data).
        With --sensitivity it also reads the WorldCover tiles from Planetary Computer
        at 10 m and reduces them to 60 m by nearest and by mode.
Writes: out/became/became.json

The mask is frames.py's: open sea in 1995, within NEAR_KM of the 1995 sea edge, not water in 2026.
Water per year is built as frames.py does (unseen pixels keep last year's value). The pixel count
must be 178,888 (644.0 km2) or the script stops.

Run from the repo root: nice -n 19 uv run python -W ignore research/2026-12-20/became.py [--sensitivity]
"""

import json
import os
import sys

import numpy as np
from scipy import ndimage

from caspian.maps.frames import BASELINE, NEAR_KM, REGIONS, window
from caspian.maps.series import CRS_UTM, PX_KM2, RES, TRANSFORM, YEARS, H, W, load, sea

EXPECTED_PIXELS = 178_888
LAST, WC_YEAR = 2026, 2021
WC_PATH = "out/validate/worldcover_2021.npy"
OUT = "out/became/became.json"
CLASSES = {  # ESA WorldCover v200 legend
    0: "No data", 10: "Tree cover", 20: "Shrubland", 30: "Grassland", 40: "Cropland",
    50: "Built-up", 60: "Bare / sparse vegetation", 70: "Snow and ice",
    80: "Permanent water bodies", 90: "Herbaceous wetland", 95: "Mangroves", 100: "Moss and lichen",
}
SUBREGIONS = ("absheron", "kura", "gizil")


def yearly_water():
    """Water per year the way frames.py builds it."""
    water, prev = {}, None
    for y in YEARS:
        if not os.path.exists(f"out/masks/{y}.npz"):
            continue
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        water[y], prev = w, w
    return water


def table(cls, mask):
    """Area and share per WorldCover class over the pixels in mask."""
    counts = np.bincount(cls[mask].ravel(), minlength=256)
    n = int(counts.sum())
    rows = {}
    for code in sorted(set(CLASSES) | set(np.flatnonzero(counts).tolist())):
        if counts[code]:
            rows[str(code)] = {"class": CLASSES.get(code, f"code {code}"), "pixels": int(counts[code]),
                               "km2": round(float(counts[code] * PX_KM2), 2),
                               "share": round(float(counts[code] / n), 4)}
    return {"pixels": n, "km2": round(n * PX_KM2, 2), "classes": rows}


def read_full_res(where):
    """WorldCover 2021 from the 10 m pixels, resampled to the project grid by nearest and by mode.

    The mode path in validate.py lets GDAL read an overview; here 128 x 128 blocks of the 60 m
    grid that contain pixels of `where` are read at 10 m and reduced to 60 m directly.
    Returns two uint8 grids (nearest, mode) and the tile count.
    """
    import planetary_computer
    import rasterio
    from pystac_client import Client
    from rasterio.enums import Resampling
    from rasterio.transform import from_origin
    from rasterio.warp import reproject, transform_bounds
    from rasterio.windows import from_bounds
    from caspian.checks import validate as v

    plain = Client.open(v.STAC)
    catalog = Client.open(v.STAC, modifier=planetary_computer.sign_inplace)
    _, nodata, _ = v.codes("worldcover", plain.get_collection("esa-worldcover"))
    tiles = [i for i in catalog.search(collections=["esa-worldcover"], bbox=v.BBOX).items()
             if v.item_year(i) == WC_YEAR]
    out = {m: np.full((H, W), nodata, "u1") for m in ("nearest", "mode")}
    blk, left, top = 128, TRANSFORM.c, TRANSFORM.f
    for r0 in range(0, H, blk):
        for c0 in range(0, W, blk):
            sl = (slice(r0, min(r0 + blk, H)), slice(c0, min(c0 + blk, W)))
            if not where[sl].any():
                continue
            h, w = sl[0].stop - r0, sl[1].stop - c0
            dst_tf = from_origin(left + c0 * RES, top - r0 * RES, RES, RES)
            bounds = (dst_tf.c, dst_tf.f - h * RES, dst_tf.c + w * RES, dst_tf.f)
            for item in tiles:
                with rasterio.open(item.assets["map"].href) as src:
                    lb = transform_bounds(CRS_UTM, src.crs, *bounds)
                    if lb[0] >= src.bounds.right or lb[2] <= src.bounds.left \
                            or lb[1] >= src.bounds.top or lb[3] <= src.bounds.bottom:
                        continue
                    win = from_bounds(*lb, transform=src.transform).round_offsets().round_lengths()
                    arr = src.read(1, window=win, boundless=True, fill_value=nodata)
                    tf = src.window_transform(win)
                    for m, rs in (("nearest", Resampling.nearest), ("mode", Resampling.mode)):
                        dst = np.full((h, w), nodata, "u1")
                        reproject(arr, dst, src_transform=tf, src_crs=src.crs, src_nodata=nodata,
                                  dst_transform=dst_tf, dst_crs=CRS_UTM, dst_nodata=nodata, resampling=rs)
                        cur = out[m][sl]
                        fresh = (cur == nodata) & (dst != nodata)
                        cur[fresh] = dst[fresh]
    return out["nearest"], out["mode"], len(tiles)


def main():
    water = yearly_water()
    base_sea = sea(water[BASELINE])
    near = ndimage.distance_transform_edt(base_sea) <= NEAR_KM * 1000 / RES
    exposed = base_sea & near & ~water[LAST]
    count = int(exposed.sum())
    if count != EXPECTED_PIXELS:
        sys.exit(f"mask has {count} pixels, expected {EXPECTED_PIXELS}")
    print(f"mask {count} pixels = {count * PX_KM2:.1f} km2")

    data = json.load(open("site/data.json"))
    wins = {r["id"]: (slice(r["y0"], r["y0"] + r["height"]), slice(r["x0"], r["x0"] + r["width"]))
            for r in data["regions"] if r["id"] in SUBREGIONS}
    for rid in SUBREGIONS:  # the windows in data.json are the ones frames.py cuts
        rows, cols = window(REGIONS[rid][1], 1)
        assert (rows.start, rows.stop, cols.start, cols.stop) == (
            wins[rid][0].start, wins[rid][0].stop, wins[rid][1].start, wins[rid][1].stop), rid

    early = exposed & ~water[WC_YEAR]  # already not water in 2021
    late = exposed & water[WC_YEAR]  # water in 2021, uncovered 2022 to 2026
    assert (early | late).sum() == count and not (early & late).any()

    wc = np.load(WC_PATH)
    assert wc.shape == (H, W)
    result = {
        "mask": {"pixels": count, "km2": round(count * PX_KM2, 2), "baseline": BASELINE,
                 "last": LAST, "near_km": NEAR_KM, "res_m": RES},
        "worldcover": {"version": "v200", "year": WC_YEAR, "file": WC_PATH,
                       "resampling": "mode (GDAL WarpedVRT, 10 m to 60 m)"},
        "split": {"land_by_2021_pixels": int(early.sum()), "land_by_2021_km2": round(early.sum() * PX_KM2, 2),
                  "uncovered_2022_2026_pixels": int(late.sum()),
                  "uncovered_2022_2026_km2": round(late.sum() * PX_KM2, 2)},
        "main_land_by_2021": table(wc, early),
        "uncovered_2022_2026_not_a_result": table(wc, late),
        "whole_mask": table(wc, exposed),
        "by_region": {rid: {"land_by_2021": table(wc[sl], early[sl]),
                            "uncovered_2022_2026": {"pixels": int(late[sl].sum()),
                                                    "km2": round(late[sl].sum() * PX_KM2, 2)}}
                      for rid, sl in wins.items()},
    }
    outside, hits = early.copy(), np.zeros((H, W), "u1")
    for sl in wins.values():
        outside[sl] = False
        hits[sl] += 1
    # the kura and gizil windows overlap, so their tables share some pixels
    result["land_by_2021_in_two_windows_pixels"] = int((early & (hits > 1)).sum())
    result["land_by_2021_outside_the_three_windows"] = table(wc, outside)
    inside = sum(r["land_by_2021"]["pixels"] + r["uncovered_2022_2026"]["pixels"]
                 for r in result["by_region"].values())
    result["regions_cover_pixels_with_double_count"] = inside

    if "--sensitivity" in sys.argv:
        nearest, mode_full, ntiles = read_full_res(exposed)
        result["sensitivity"] = {"tiles": ntiles, "note": "full-res reads over 128 px blocks that hold mask pixels",
                                 "nearest": table(nearest, early), "mode_full_res": table(mode_full, early),
                                 "pixels_differing_from_main": {
                                     "nearest": int((nearest[early] != wc[early]).sum()),
                                     "mode_full_res": int((mode_full[early] != wc[early]).sum())}}
        show("sensitivity: nearest", result["sensitivity"]["nearest"])
        show("sensitivity: mode on 10 m pixels", result["sensitivity"]["mode_full_res"])
        print("pixels differing from main:", result["sensitivity"]["pixels_differing_from_main"])

    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    json.dump(result, open(OUT, "w"), indent=1)
    show("land by 2021 (main)", result["main_land_by_2021"])
    show("uncovered 2022-2026 (not a result)", result["uncovered_2022_2026_not_a_result"])
    for rid, r in result["by_region"].items():
        show(rid, r["land_by_2021"])
    print("split", result["split"], "regions cover", inside, "px")
    print(f"wrote {OUT}")


def show(title, t):
    print(f"\n{title}: {t['pixels']} px, {t['km2']} km2")
    for code, r in t["classes"].items():
        print(f"  {code:>3} {r['class']:<26} {r['km2']:>8.2f} km2  {100 * r['share']:5.1f}%")


if __name__ == "__main__":
    main()
