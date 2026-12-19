"""Compare the yearly water maps with independent land-cover products.

Products (Planetary Computer): Impact Observatory annual land cover
(io-lulc-annual-v02, 2017-2023) and ESA WorldCover (2020, 2021). Each is warped
onto the project grid, then compared inside a 5 km band around the project's
open-sea edge. Positive net = the project has more water than the product.
This measures agreement between maps, not truth: the products are annual
composites with their own errors and their own water definitions.

Run from the repo root: uv run python -W ignore -m caspian.checks.validate
"""

import json
import os
import re
import sys
import time

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.enums import Resampling
from rasterio.vrt import WarpedVRT
from scipy import ndimage

from caspian.maps.frames import REGIONS, window
from caspian.maps.series import CRS_UTM, H, MASKS, PX_KM2, RES, TRANSFORM, W, YEARS, load, sea

STAC = "https://planetarycomputer.microsoft.com/api/stac/v1"
BBOX = (48.60, 38.45, 50.70, 41.85)
BAND_KM = 5
CACHE = "out/validate"
OUT = "out/validate.json"
PRODUCTS = {  # name: (collection, years)
    "io-lulc": ("io-lulc-annual-v02", [2017, 2018, 2019, 2020, 2021, 2022, 2023]),
    "worldcover": ("esa-worldcover", [2020, 2021]),
}
SUBREGIONS = ("kura", "absheron", "gizil")


def codes(name, collection):
    """Water class code and nodata value, read from the collection metadata."""
    if name == "io-lulc":
        asset = collection.extra_fields["item_assets"]["data"]
        classes = {c["summary"]: c["values"][0] for c in asset["file:values"]}
        return classes["Water"], classes["No Data"], "Water"
    asset = collection.extra_fields["item_assets"]["map"]
    classes = {c["description"]: c["value"] for c in asset["classification:classes"]}
    return classes["Permanent water bodies"], asset["raster:bands"][0]["nodata"], "Permanent water bodies"


def item_year(item):
    start = item.properties.get("start_datetime") or (item.datetime and item.datetime.isoformat())
    if start:
        return int(start[:4])
    return int(re.findall(r"(20\d\d)", item.id)[-1])


def read_tile(href, nodata):
    last = None
    for attempt in range(3):
        try:
            with rasterio.Env(GDAL_NUM_THREADS="4", GDAL_CACHEMAX=256, GDAL_HTTP_MAX_RETRY="3"):
                with rasterio.open(href) as src:
                    if src.nodata is not None and int(src.nodata) != nodata:
                        raise ValueError(f"file nodata {src.nodata} differs from metadata {nodata}")
                    with WarpedVRT(
                        src, crs=CRS_UTM, transform=TRANSFORM, width=W, height=H,
                        resampling=Resampling.mode, src_nodata=nodata, nodata=nodata,
                    ) as vrt:
                        return vrt.read(1)
        except ValueError:
            raise
        except Exception as e:
            last = e
            print(f"    read failed ({attempt + 1}/3): {e}", flush=True)
            time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"tile unreadable after 3 tries: {last}")


def product_year(name, year, items, nodata):
    """uint8 class mosaic on the project grid, cached; nodata where no tile covers."""
    path = f"{CACHE}/{name}_{year}.npy"
    if os.path.exists(path):
        return np.load(path)
    mosaic = np.full((H, W), nodata, "u1")
    for item in items:
        asset = item.assets.get("data") or item.assets["map"]
        t0 = time.time()
        tile = read_tile(asset.href, nodata)
        fresh = (mosaic == nodata) & (tile != nodata)
        mosaic[fresh] = tile[fresh]
        del tile, fresh
        print(f"    {item.id}: {time.time() - t0:.0f}s", flush=True)
    tmp = path + ".tmp.npy"
    np.save(tmp, mosaic)
    os.replace(tmp, path)
    return mosaic


def project_maps(years):
    """Water per year the way series.py/frames.py build it: unseen pixels keep last year's value."""
    out, seen_out, prev = {}, {}, None
    for y in YEARS:
        if not os.path.exists(f"{MASKS}/{y}.npz"):
            continue
        w, seen, _ = load(y)
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        if y in years:
            out[y], seen_out[y] = w, seen
    return out, seen_out


def band_and_edge(water, seen):
    """Coastal band (<= BAND_KM from the open-sea edge, seen pixels only) and edge pixels."""
    s = sea(water)
    reach = BAND_KM * 1000 / RES
    d_in = ndimage.distance_transform_edt(s)  # sea pixels: distance to the nearest non-sea
    band = s & (d_in <= reach)
    del d_in
    d_out = ndimage.distance_transform_edt(~s)  # non-sea pixels: distance to the nearest sea
    band |= ~s & (d_out <= reach)
    del d_out
    # border_value=1: the frame edge is not a shoreline
    edge = s & ~ndimage.binary_erosion(s, border_value=1)
    edge &= ~ndimage.binary_dilation(~seen)  # nor is the rim of never-seen pixels
    return s, band & seen, edge


def compare(proj, prod, valid, band, edge, regions):
    b = band & valid
    p, q = proj & b, prod & b
    only_p, only_q = (p & ~q).sum() * PX_KM2, (q & ~p).sum() * PX_KM2
    union = (p | q).sum()
    edge_px = int((edge & valid).sum())
    net = only_p - only_q
    row = {
        "proj_only_km2": round(float(only_p), 1), "prod_only_km2": round(float(only_q), 1),
        "net_km2": round(float(net), 1),
        "iou": round(float((p & q).sum() / union), 4) if union else None,
        "band_km2": round(float(b.sum() * PX_KM2), 1),
        "band_valid_frac": round(float(b.sum() / max(band.sum(), 1)), 4),
        "edge_km": round(edge_px * RES / 1000, 1),
        "edge_km_all": round(float(edge.sum() * RES / 1000), 1),
        "offset_m": round(float(net * 1e6 / (edge_px * RES)), 1) if edge_px else None,
    }
    row["region_net_km2"] = {}
    row["region_offset_m"] = {}
    for key, sl in regions.items():
        n = ((p[sl] & ~q[sl]).sum() - (q[sl] & ~p[sl]).sum()) * PX_KM2
        e = int((edge & valid)[sl].sum())
        row["region_net_km2"][key] = round(float(n), 1)
        row["region_offset_m"][key] = round(float(n * 1e6 / (e * RES)), 1) if e else None
    return row


def main():
    os.makedirs(CACHE, exist_ok=True)
    plain = Client.open(STAC)  # signing a collection returns 404; metadata needs no token
    catalog = Client.open(STAC, modifier=planetary_computer.sign_inplace)
    regions = {k: window(REGIONS[k][1], 1) for k in SUBREGIONS}
    result = {"band_km": BAND_KM, "sign": "net = project water minus product water", "products": {}}

    # jrc-gsw: is there anything for a single recent year?
    jrc = plain.get_collection("jrc-gsw")
    jitems = list(catalog.search(collections=["jrc-gsw"], bbox=BBOX).items())
    result["jrc_gsw"] = {
        "temporal_extent": [str(t) for t in jrc.extent.temporal.intervals[0]],
        "assets": sorted({a for i in jitems for a in i.assets if a not in ("tilejson", "rendered_preview")}),
        "items": len(jitems),
        "usable": False,
        "note": "1984-2020 summaries (occurrence, change, transitions); no per-year water map for a recent year",
    }

    all_years = sorted({y for _, ys in PRODUCTS.values() for y in ys})
    proj, seen = project_maps(set(all_years))
    missing = [y for y in all_years if y not in proj]
    if missing:
        print(f"no project mask for {missing}", file=sys.stderr)

    geo, rows, classes = {}, [], {}
    for y in all_years:
        if y in proj:
            geo[y] = band_and_edge(proj[y], seen[y])
            print(f"project {y}: sea {geo[y][0].sum() * PX_KM2:.0f} km2, band {geo[y][1].sum() * PX_KM2:.0f} km2, "
                  f"edge {geo[y][2].sum() * RES / 1000:.0f} km", flush=True)

    prod_sea = {}  # (name, year) -> (product sea mask packed, valid packed) for the trend
    for name, (cid, years) in PRODUCTS.items():
        water_code, nodata, label = codes(name, plain.get_collection(cid))
        classes[name] = {"collection": cid, "water_label": label, "water_code": water_code, "nodata": nodata}
        items = list(catalog.search(collections=[cid], bbox=BBOX).items())
        for y in years:
            if y not in geo:
                continue
            tiles = [i for i in items if item_year(i) == y]
            print(f"{name} {y}: {len(tiles)} tiles", flush=True)
            cls = product_year(name, y, tiles, nodata)
            valid, water = cls != nodata, cls == water_code
            del cls
            s, band, edge = geo[y][0], geo[y][1], geo[y][2]
            row = compare(proj[y], water, valid, band, edge, regions)
            row.update(product=name, year=y, tiles=len(tiles),
                       valid_frac_grid=round(float(valid.mean()), 4))
            rows.append(row)
            if name == "io-lulc":
                prod_sea[y] = (sea(water), valid)
            print(f"  net {row['net_km2']:+.0f} km2, IoU {row['iou']}, offset {row['offset_m']} m, "
                  f"band valid {row['band_valid_frac']:.2f}", flush=True)
            del water, valid

    result["classes"] = classes
    result["rows"] = rows

    # trend: open-sea-connected water, io-lulc years, on pixels valid and seen in every year
    ys = sorted(prod_sea)
    if len(ys) >= 3:
        common = np.ones((H, W), bool)
        for y in ys:
            common &= prod_sea[y][1] & seen[y]
        series = {"project": [], "io-lulc": []}
        for y in ys:
            series["project"].append(float((geo[y][0] & common).sum() * PX_KM2))
            series["io-lulc"].append(float((prod_sea[y][0] & common).sum() * PX_KM2))
        # the same without the common-pixel mask: whole-grid open-sea area
        full = {"project": [float(geo[y][0].sum() * PX_KM2) for y in ys],
                "io-lulc": [float(prod_sea[y][0].sum() * PX_KM2) for y in ys]}
        trend = {"years": ys}
        for tag, d in (("common_pixels", series), ("whole_grid", full)):
            dp, dq = np.diff(d["project"]), np.diff(d["io-lulc"])
            r = float(np.corrcoef(dp, dq)[0, 1]) if dp.std() and dq.std() else None
            lev = float(np.corrcoef(d["project"], d["io-lulc"])[0, 1])
            trend[tag] = {
                "project_area_km2": [round(v, 1) for v in d["project"]],
                "io_area_km2": [round(v, 1) for v in d["io-lulc"]],
                "project_diff_km2": [round(float(v), 1) for v in dp],
                "io_diff_km2": [round(float(v), 1) for v in dq],
                "diff_correlation": None if r is None else round(r, 3),
                "level_correlation": round(lev, 3),
                "n_diffs": len(dp),
                "same_sign": int((np.sign(dp) == np.sign(dq)).sum()),
            }
        trend["common_pixel_frac"] = round(float(common.mean()), 4)
        result["trend"] = trend

    result["limitations"] = [
        "agreement not truth: annual composites vs June-September vote, different water definitions",
        "mode resampling reads GDAL overviews of the 10 m data, not every 10 m pixel",
        "WorldCover 2020 is v100 and 2021 is v200: their difference is not a trend",
        "band includes lagoons and inland water near the coast, so offset_m is not purely the sea edge",
        "pixels never seen by Landsat in a year are excluded from scoring",
        "io-lulc has no data over most of the open sea and part of the band; only pixels with data in both are scored (band_valid_frac)",
    ]
    with open(OUT, "w") as f:
        json.dump(result, f, indent=1)
    summary(result)


def summary(result):
    print("\nproduct      year  net_km2    IoU  offset_m  edge_km  band_valid")
    for r in result["rows"]:
        print(f"{r['product']:<11} {r['year']}  {r['net_km2']:>+8.1f}  {r['iou']:.3f}  {r['offset_m']:>+7.1f}"
              f"  {r['edge_km']:>7.0f}  {r['band_valid_frac']:.2f}")
    common = set.intersection(*({r["year"] for r in result["rows"] if r["product"] == n}
                                for n in {r["product"] for r in result["rows"]}))
    last = max(common)
    print(f"\nper-region net km2, {last}:")
    for r in result["rows"]:
        if r["year"] == last:
            print(f"  {r['product']}: {r['region_net_km2']}  offset_m {r['region_offset_m']}")
    t = result.get("trend")
    if t:
        for tag in ("common_pixels", "whole_grid"):
            d = t[tag]
            print(f"\ntrend ({tag}) {t['years'][0]}-{t['years'][-1]}: diff r = {d['diff_correlation']}, "
                  f"level r = {d['level_correlation']}, same sign {d['same_sign']}/{d['n_diffs']}")
            print(f"  project diffs {d['project_diff_km2']}\n  io diffs      {d['io_diff_km2']}")
    print(f"\njrc-gsw: {result['jrc_gsw']['note']}")
    print(f"wrote {OUT}")


if __name__ == "__main__":
    sys.exit(main())
