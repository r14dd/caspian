"""Caspian coast lost between two years, from Landsat C2 L2 on Planetary Computer.

Water = MNDWI > 0 on a cloud-masked summer scene. Pixels cloudy or empty in
either year are excluded and reported as coverage.
"""

import sys

import numpy as np
import planetary_computer
import rasterio
from pystac_client import Client
from rasterio.crs import CRS
from scipy import ndimage
from rasterio.enums import Resampling
from rasterio.transform import from_origin
from rasterio.vrt import WarpedVRT
from rasterio.warp import transform_bounds

AOIS = {  # lon/lat bbox
    "kura_delta": (49.10, 39.10, 49.70, 39.60),
    "absheron": (49.40, 40.20, 50.40, 40.65),
    "gizil_aghaj": (48.80, 38.85, 49.40, 39.15),
}
YEARS = {1990: ["landsat-5"], 2025: ["landsat-8", "landsat-9"]}
CRS_UTM = CRS.from_epsg(32639)
RES = 30
QA_BAD = 0b11111  # fill, dilated cloud, cirrus, cloud, shadow

catalog = Client.open(
    "https://planetarycomputer.microsoft.com/api/stac/v1",
    modifier=planetary_computer.sign_inplace,
)


def grid(bbox):
    left, bottom, right, top = transform_bounds("EPSG:4326", CRS_UTM, *bbox)
    w, h = int((right - left) // RES), int((top - bottom) // RES)
    return from_origin(left, top, RES, RES), w, h


def read(href, transform, w, h):
    with rasterio.open(href) as src, WarpedVRT(
        src, crs=CRS_UTM, transform=transform, width=w, height=h,
        resampling=Resampling.nearest, nodata=src.nodata if src.nodata is not None else 0,
    ) as vrt:
        return vrt.read(1)


def scene(item, transform, w, h):
    qa = read(item.assets["qa_pixel"].href, transform, w, h)
    g = read(item.assets["green"].href, transform, w, h).astype("f4")
    s = read(item.assets["swir16"].href, transform, w, h).astype("f4")
    clear = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (s > 0)
    g, s = g * 2.75e-5 - 0.2, s * 2.75e-5 - 0.2
    water = (g - s) / np.maximum(g + s, 1e-6) > 0
    return water, clear


def best(bbox, year, platforms, transform, w, h):
    items = catalog.search(
        collections=["landsat-c2-l2"], bbox=bbox,
        datetime=f"{year - 1}-06-01/{year + 1}-09-30",
        query={"eo:cloud_cover": {"lt": 20}, "platform": {"in": platforms}},
    ).item_collection()
    items = [i for i in items if 6 <= i.datetime.month <= 9]
    items.sort(key=lambda i: (abs(i.datetime.year - year), i.properties["eo:cloud_cover"]))
    top = None
    for item in items[:6]:
        water, clear = scene(item, transform, w, h)
        frac = clear.mean()
        if top is None or frac > top[3]:
            top = (item, water, clear, frac)
        if frac > 0.95:
            break
    if top is None:
        sys.exit(f"no scene for {bbox} {year}")
    return top


def sea(water):
    """Largest connected body of water: the open sea."""
    labels, n = ndimage.label(water)
    if n == 0:
        return water
    return labels == (np.bincount(labels.ravel())[1:].argmax() + 1)


def main():
    px_km2 = RES * RES / 1e6
    (y0, p0), (y1, p1) = YEARS.items()
    for name, bbox in AOIS.items():
        transform, w, h = grid(bbox)
        i0, w0, c0, f0 = best(bbox, y0, p0, transform, w, h)
        i1, w1, c1, f1 = best(bbox, y1, p1, transform, w, h)
        ok = c0 & c1
        s0 = sea(w0 & ok)
        lost = s0 & ~w1  # open sea in y0, land in y1
        lake_lost = ok & w0 & ~s0 & ~w1  # inland water in y0, land in y1
        gained = ok & ~w0 & w1
        print(f"{name}: {i0.id} ({i0.datetime:%Y-%m-%d}) vs {i1.id} ({i1.datetime:%Y-%m-%d})")
        print(f"  clear in both: {ok.mean():.0%} of {w * h * px_km2:.0f} km2")
        print(f"  open sea {y0}: {s0.sum() * px_km2:.1f} km2")
        print(f"  sea -> land: {lost.sum() * px_km2:.1f} km2   inland water -> land: {lake_lost.sum() * px_km2:.1f} km2   land -> water: {gained.sum() * px_km2:.1f} km2")
        rgb = np.full((3, h, w), 235, "u1")  # no data: light grey
        for mask, col in ((ok & ~w0 & ~w1, (90, 90, 90)), (ok & w0 & w1, (40, 90, 200)),
                          (lost, (220, 40, 40)), (lake_lost, (240, 160, 40)),
                          (gained, (40, 180, 80))):
            for b in range(3):
                rgb[b][mask] = col[b]
        with rasterio.open(f"out/{name}.png", "w", driver="PNG", width=w, height=h,
                           count=3, dtype="uint8") as dst:
            dst.write(rgb)


if __name__ == "__main__":
    main()
