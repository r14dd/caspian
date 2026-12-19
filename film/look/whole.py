"""whole.png and whole_plain.png: the whole Caspian on a NASA true-colour photograph, the 1995 open-sea
outline in yellow and the seabed uncovered since in terracotta, both from the per-year masks
out/whole/votes/whole_cloud_YYYY.npz (60 m, Lambert azimuthal equal-area, see src/caspian/whole/whole.py).

Stages (run from film/look, with out/film/.venv/bin/python):
  whole.py fields    masks to 240 m fields + the km2 check   -> out/film/v2/whole_fields.npz, whole_fields.json
  whole.py fetch DATE [LAYER]   one Worldview snapshot         -> out/film/v2/downloads/
  whole.py render [PHOTO]       the two frames                 -> out/film/v2/whole.png, whole_plain.png
"""
import json
import os
import sys
import urllib.request

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage import color, measure

import common as c
import fonts
import grade
import render as r

V2 = f"{c.OUT}/v2"
DOWNLOADS = f"{V2}/downloads"
VOTES = f"{c.ROOT}/out/whole/votes"
FIELDS = f"{V2}/whole_fields.npz"

# the grid of src/caspian/whole/whole.py: BBOX (46.5, 36.5, 55.0, 47.2), laea lat_0=42 lon_0=51, 60 m
W60, H60, LEFT, TOP, RES = 12700, 19954, -403380.0, 586800.0, 60.0
BLK = 4                                  # fields are block means of 4 x 4 px = 240 m
A, E2 = 6378137.0, 0.00669437999014      # WGS84
LAT0, LON0 = 42.0, 51.0
PX_KM2 = RES * RES / 1e6


# ---------------------------------------------------------------- projection
def _q(phi):
    e = np.sqrt(E2)
    s = np.sin(phi)
    return (1 - E2) * (s / (1 - E2 * s * s) - np.log((1 - e * s) / (1 + e * s)) / (2 * e))


def laea(lon, lat):
    """Ellipsoidal Lambert azimuthal equal-area (Snyder), as PROJ's +proj=laea. Metres; lon, lat in degrees."""
    phi, lam = np.radians(lat), np.radians(lon - LON0)
    p1 = np.radians(LAT0)
    qp = _q(np.pi / 2)
    rq = A * np.sqrt(qp / 2)
    b1 = np.arcsin(_q(p1) / qp)
    m1 = np.cos(p1) / np.sqrt(1 - E2 * np.sin(p1) ** 2)
    d = A * m1 / (rq * np.cos(b1))
    b = np.arcsin(np.clip(_q(phi) / qp, -1, 1))
    bb = rq * np.sqrt(2 / (1 + np.sin(b1) * np.sin(b) + np.cos(b1) * np.cos(b) * np.cos(lam)))
    x = bb * d * np.cos(b) * np.sin(lam)
    y = bb / d * (np.cos(b1) * np.sin(b) - np.sin(b1) * np.cos(b) * np.cos(lam))
    return x, y


def self_check():
    """Against PROJ's numbers for the same grid (rasterio.warp.transform, taken once)."""
    x, y = laea(np.array([47.0, 51.0, 54.0]), np.array([37.0, 42.0, 46.0]))
    ref_x = np.array([-356191.3130682969, 0.0, 232484.73895814098])
    ref_y = np.array([-546886.4739587145, 0.0, 448479.0051862823])
    err = max(np.abs(x - ref_x).max(), np.abs(y - ref_y).max())
    assert err < 0.01, err
    return err


# ---------------------------------------------------------------- stage 1: fields and the km2 check
def _load(year):
    z = np.load(f"{VOTES}/whole_cloud_{year}.npz")
    return [np.unpackbits(z[k], count=H60 * W60).reshape(H60, W60).view(bool) for k in ("water", "seen")]


def _open_sea(water):
    """Largest 4-connected water patch, as whole_area.open_sea."""
    lab, _ = ndimage.label(water)
    return lab == np.bincount(lab.ravel())[1:].argmax() + 1


def _block(mask):
    n = H60 // BLK * BLK, W60 // BLK * BLK
    m = mask[:n[0], :n[1]].reshape(n[0] // BLK, BLK, n[1] // BLK, BLK)
    return m.sum((1, 3), dtype="u2").astype("u1")        # 0..16


def fields():
    err = self_check()
    w95, s95 = _load(1995)
    sea95 = _open_sea(w95)
    out = {"sea95": _block(sea95), "seen95": _block(s95)}
    # the outline only: pixels no scene saw in 1995 (one swath in the north) take the water that both
    # neighbouring summers agree on, as whole_range.py extra (c) does; the km2 figure is not touched
    w94, _ = _load(1994)
    w96, _ = _load(1996)
    filled = np.where(s95, w95, w94 & w96)
    del w94, w96
    sea95f = _open_sea(filled)
    out["sea95_filled"] = _block(sea95f)
    filled_km2 = round(float((sea95f & ~sea95).sum() * PX_KM2), 1)
    del filled, sea95f
    w26, s26 = _load(2026)
    sea26 = _open_sea(w26)
    exposed = sea95 & ~w26 & s95 & s26                  # whole_area.py: open sea in 1995, not water in 2026, both seen
    out["sea26"], out["exposed"] = _block(sea26), _block(exposed)
    km2 = float(exposed.sum() * PX_KM2)
    info = {"exposed_km2": round(km2, 1), "published_km2": 22636.4, "open_sea_km2": {"1995": round(float(sea95.sum() * PX_KM2), 1),
            "2026": round(float(sea26.sum() * PX_KM2), 1)}, "laea_max_error_m": err,
            "sea95_not_water_2026_not_counted_km2": round(float((sea95 & ~w26 & ~exposed).sum() * PX_KM2), 1),
            "outline_only_sea_added_by_the_1994_1996_fill_km2": filled_km2}
    os.makedirs(V2, exist_ok=True)
    np.savez_compressed(FIELDS, **out)
    json.dump(info, open(f"{V2}/whole_fields.json", "w"), indent=1)
    print(json.dumps(info, indent=1))


# ---------------------------------------------------------------- stage 2: photograph
LAYERS = {"terra": "MODIS_Terra_CorrectedReflectance_TrueColor", "aqua": "MODIS_Aqua_CorrectedReflectance_TrueColor",
          "viirs": "VIIRS_SNPP_CorrectedReflectance_TrueColor"}
UA = "film-still-script/1.0"


def snapshot_url(date, layer, bbox, size):
    s, w, n, e = bbox                                   # EPSG:4326 axis order for this API: lat, lon
    return ("https://wvs.earthdata.nasa.gov/api/v1/snapshot?REQUEST=GetSnapshot&TIME=%s&BBOX=%s,%s,%s,%s&CRS=EPSG:4326"
            "&LAYERS=%s&WRAP=none&FORMAT=image/jpeg&WIDTH=%d&HEIGHT=%d" % (date, s, w, n, e, LAYERS[layer], size[0], size[1]))


def fetch(date, layer="terra"):
    os.makedirs(DOWNLOADS, exist_ok=True)
    url = snapshot_url(date, layer, PHOTO_BBOX, PHOTO_SIZE)
    path = f"{DOWNLOADS}/{layer}_{date}.jpg"
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=300) as f, open(path, "wb") as g:
        g.write(f.read())
    print(path, url)


PHOTO_BBOX = (35.5, 31.5, 48.5, 61.8)                    # lat S, lon W, lat N, lon E: the frame plus a margin
PHOTO_SIZE = (7214, 3095)                                # 0.0042 deg per px: about 470 m in latitude, 350 m in longitude


# ---------------------------------------------------------------- stage 3: the frame
K = 88.0                                  # frame px per degree of latitude
LAT_STD = 42.0                            # one frame px is the same length E-W and N-S at this latitude
LATC, LON_LEFT = 41.9, 31.9               # frame centre latitude; longitude of the left frame edge
KX = K * np.cos(np.radians(LAT_STD))      # frame px per degree of longitude
SSF = 2                                   # supersampling of the mask fields


def frame_lonlat(ss=1):
    u = (np.arange(r.FW * ss) + 0.5) / ss
    v = (np.arange(r.FH * ss) + 0.5) / ss
    return LON_LEFT + u / KX, LATC - (v - r.FH / 2) / K


def photo_box():
    """Box in photo pixels of the frame, for PIL's resize."""
    s, w, n, e = PHOTO_BBOX
    dlon, dlat = (e - w) / PHOTO_SIZE[0], (n - s) / PHOTO_SIZE[1]
    lon1 = LON_LEFT + r.FW / KX
    latt, latb = LATC + r.FH / 2 / K, LATC - r.FH / 2 / K
    return ((LON_LEFT - w) / dlon, (n - latt) / dlat, (lon1 - w) / dlon, (n - latb) / dlat)


def seam_fix(rgb, seam=None):
    """The one-day mosaic has a swath edge left of the Caspian (hazier, flatter on its west side). Match
    mean and spread of the west side to the east side per colour channel, in bands along the seam, on land
    only. The line is found from the image itself: the column of strongest brightness step near the expected
    place, per band, then a quadratic through the strong ones."""
    lum = rgb.mean(-1)
    h, w = lum.shape
    ys, xs = [], []
    for y in range(0, h - 40, 60):
        row = lum[y:y + 40].mean(0)
        pred = 1754 + 0.38 * (y + 20)                        # read off a 1/4-scale look at the mosaic
        cand = np.arange(int(pred - 140), int(pred + 140))
        d = np.array([abs(row[x + 3:x + 9].mean() - row[x - 8:x - 2].mean()) for x in cand])
        if d.max() / (np.median(d) + 1e-3) > 6:
            ys.append(y + 20)
            xs.append(cand[d.argmax()])
    ys, xs = np.array(ys, "f8"), np.array(xs, "f8")
    keep = np.ones(len(ys), bool)
    for _ in range(4):
        co = np.polyfit(ys[keep], xs[keep], 2)
        res = np.abs(np.polyval(co, ys) - xs)
        keep = res < max(25.0, 2.5 * np.median(res[keep]))
    co = np.polyfit(ys[keep], xs[keep], 2)
    # refine: the quadratic is off by up to 30 px, so search again within 45 px of it, every 30 rows, and fit a cubic
    ry, rx = [], []
    for y in range(0, h - 30, 30):
        row = lum[y:y + 30].mean(0)
        c0 = int(np.polyval(co, y + 15))
        cand = np.arange(c0 - 45, c0 + 45)
        d = np.array([abs(row[x + 3:x + 9].mean() - row[x - 8:x - 2].mean()) for x in cand])
        if d.max() / (np.median(d) + 1e-3) > 3:
            ry.append(y + 15)
            rx.append(cand[d.argmax()])
    ry, rx = np.array(ry, "f8"), np.array(rx, "f8")
    keep = np.ones(len(ry), bool)
    for _ in range(4):
        co = np.polyfit(ry[keep], rx[keep], 3)
        res = np.abs(np.polyval(co, ry) - rx)
        keep = res < max(4.0, 2.5 * np.median(res[keep]))
    co = np.polyfit(ry[keep], rx[keep], 3)
    rows = np.arange(h)
    sx = np.polyval(co, rows)                                # seam column per row
    cols = np.arange(w)[None, :]
    dist = cols - sx[:, None]                                # < 0 west of the seam
    land = (rgb[..., 2] - rgb[..., 0] < 8) & (lum < 215)     # no deep water, no cloud
    band, half = 400, 300
    centres = np.arange(band // 2, h, band // 2)
    A = np.zeros((len(centres), 3)); B = np.zeros((len(centres), 3))
    for i, cy in enumerate(centres):
        y0, y1 = max(0, cy - half), min(h, cy + half)
        wst = (dist[y0:y1] > -150) & (dist[y0:y1] < -8) & land[y0:y1]
        est = (dist[y0:y1] > 8) & (dist[y0:y1] < 150) & land[y0:y1]
        for k in range(3):
            a, b = rgb[y0:y1, :, k][wst], rgb[y0:y1, :, k][est]
            if len(a) < 2000 or len(b) < 2000:
                A[i, k], B[i, k] = np.nan, np.nan
                continue
            A[i, k] = b.std() / a.std()
            B[i, k] = b.mean() - A[i, k] * a.mean()
    for k in range(3):
        ok = ~np.isnan(A[:, k])
        A[:, k] = np.interp(centres, centres[ok], A[ok, k])
        B[:, k] = np.interp(centres, centres[ok], B[ok, k])
    out = rgb.copy()
    gain = np.stack([np.interp(rows, centres, A[:, k]) for k in range(3)], 1)    # per row
    off = np.stack([np.interp(rows, centres, B[:, k]) for k in range(3)], 1)
    wgt = np.clip(0.5 - dist / 4.0, 0, 1)                    # 1 west of the seam, 0 east, 4 px feather (the line is found to under 1 px)
    cx0 = int(max(0, np.floor(sx.min()) - 20))
    cx1 = int(np.ceil(sx.max()) + 20)
    for k in range(3):
        fixed = rgb[..., k] * gain[:, k:k + 1] + off[:, k:k + 1]
        out[..., k] = rgb[..., k] * (1 - wgt) + fixed * wgt
    # the mosaic leaves a dark 1 to 2 px hairline on the seam itself: interpolate across +-3 px
    c0 = np.round(sx).astype(int)
    ri = np.arange(h)
    for k in range(-3, 4):
        t = (k + 4) / 8.0
        out[ri, np.clip(c0 + k, 0, w - 1)] = (1 - t) * out[ri, np.clip(c0 - 4, 0, w - 1)] + t * out[ri, np.clip(c0 + 4, 0, w - 1)]
    return np.clip(out, 0, 255), {"seam_cubic": co.tolist(), "bands_used": int(keep.sum()), "of": int(len(ry)), "median_residual_px": float(np.median(res[keep])), "gain": A.mean(0).round(3).tolist()}


def sample_field(field, ss=1, blur=1.0):
    """A 240 m block-mean field (0..16) as 0..1 on the frame grid at `ss` times the frame size."""
    f = ndimage.gaussian_filter(field.astype("f4") / (BLK * BLK), blur)
    lon, lat = frame_lonlat(ss)
    x, y = laea(lon[None, :], lat[:, None])
    cr = np.stack([(TOP - y) / (RES * BLK) - 0.5, (x - LEFT) / (RES * BLK) - 0.5])
    return ndimage.map_coordinates(f, cr, order=1, mode="constant", cval=0.0).astype("f4")


SEAM_FILE = "viirs_2026-08-22.jpg"        # seam_fix knows this mosaic's swath edge only


def load_photo(path):
    Image.MAX_IMAGE_PIXELS = None
    rgb = np.asarray(Image.open(path).convert("RGB")).astype("f4")
    if os.path.basename(path) != SEAM_FILE:
        return Image.fromarray(rgb.astype("u1")), None
    rgb, info = seam_fix(rgb)
    return Image.fromarray((rgb + 0.5).astype("u1")), info


def frame_photo(im):
    box = photo_box()
    return np.asarray(im.resize((r.FW, r.FH), Image.LANCZOS, box=box))


def other_water(p8):
    """Dark blue water outside the Caspian masks (Black Sea, Van, Aral...), found by colour, only so the
    grade can pull it to the same sea tone; nothing is drawn from it."""
    p = p8.astype("f4") / 255
    lum = p.mean(-1)
    w = (p[..., 2] - p[..., 0] > 0.05) & (lum < 0.42)
    w = ndimage.binary_closing(ndimage.binary_opening(w, iterations=1), iterations=3)
    lab, n = ndimage.label(w)
    big = np.bincount(lab.ravel()) >= 120
    big[0] = False
    w = big[lab]
    # Lake Urmia is pink and teal brine, not dark blue: found by Lab colour inside its box, so it joins the other lakes
    lon, lat = frame_lonlat(1)
    box = ((lon > 44.6) & (lon < 46.2))[None, :] & ((lat > 36.8) & (lat < 38.5))[:, None]
    lab_ = color.rgb2lab(p)
    brine = box & (((lab_[..., 1] > 7.5) & (lab_[..., 2] < 14)) | ((lab_[..., 1] < -1.5) & (lab_[..., 2] < 7) & (lab_[..., 0] > 25)))
    brine = ndimage.binary_dilation(ndimage.binary_closing(brine, iterations=2), iterations=1)
    lab2, n2 = ndimage.label(brine)
    keep = np.bincount(lab2.ravel()) >= 15
    keep[0] = False
    return w | keep[lab2]


def frame_lines(sea95f):
    f = ndimage.gaussian_filter(sample_field(sea95f, SSF), 0.8)
    polys = []
    for p in measure.find_contours(f, 0.5):
        pts = np.stack([p[:, 1], p[:, 0]], 1).astype("f4") / SSF
        if np.hypot(*np.diff(pts, axis=0).T).sum() < 60:           # specks and river threads
            continue
        closed = bool(np.allclose(pts[0], pts[-1]))
        polys.append(r._chaikin(pts, closed, 1))
    return polys


def render(photo_path):
    z = np.load(FIELDS)
    im, seam_info = load_photo(photo_path)
    p8 = frame_photo(im)
    sea26 = sample_field(z["sea26"], 1, 0.6)
    water = (sea26 > 0.5) | other_water(p8)
    base = grade_sea(p8, water, sea26 > 0.5) * edge_falloff()[..., None]
    os.makedirs(V2, exist_ok=True)
    plain_img = r.to8(base * (1 - r.scrim()) + r.grain(np.random.default_rng(7)))
    Image.fromarray(plain_img).save(f"{V2}/whole_plain.png")

    img = base
    ex = sample_field(z["exposed"], 1, 0.6)
    m = np.clip(ex * 1.0, 0, 1)
    img = img * (1 - OPACITY * m[..., None]) + img * grade.SEABED * OPACITY * m[..., None]
    items = [("title160", r.MX, NUM_BASE, "22,600 km\u00b2"),
             ("mono", r.MX, r.YEAR_BASE, "THE WHOLE CASPIAN  \u00b7  GIVE OR TAKE 3,000")]
    ko = r.knockout(r.MX - 40, NUM_BASE - 150, r.MX + _num_font().getlength(items[0][3]) + 60, r.YEAR_BASE + 30)
    img = r.over(img, r.line_alpha(frame_lines(z["sea95_filled"]), (0, 0), 1.0, 2.0) * ko, r.YELLOW)
    img = img * (1 - r.scrim())
    img = r.over(img, number_layer(items), r.TEXT)
    img = img + r.grain(np.random.default_rng(7))
    Image.fromarray(r.to8(img)).save(f"{V2}/whole.png")
    return seam_info


OPACITY = 0.7


def grade_sea(p8, water, caspian, l_gain=0.55):
    """grade.grade_single's recipe with the sea medians taken on the Caspian core only (the Black Sea and the
    lakes are pulled to the same tone), and a gentler luminance gain, 0.55 against 0.8."""
    p = p8.astype("f4") / 255
    sa = grade.up(water, size=(p.shape[1], p.shape[0]))
    core = ndimage.binary_erosion(caspian, iterations=8)
    lab = color.rgb2lab(p)
    Lt, at, bt = grade.sea_tone_lab()
    med = [np.median(lab[..., k][core]) for k in range(3)]
    L = Lt + (lab[..., 0] - med[0]) * l_gain
    a_ = at + (lab[..., 1] - med[1]) * 0.35
    b_ = bt + (lab[..., 2] - med[2]) * 0.35
    sea = color.lab2rgb(np.stack([np.clip(L, 4, 90), a_, b_], -1).astype("f8")).astype("f4")
    return grade.finish(p * (1 - sa[..., None]) + sea * sa[..., None])


def edge_falloff():
    """Left of the sea the frame is the Black Sea and Anatolia: darken it toward the left edge (to 55%) so
    the Caspian is the bright thing and the type has a quiet ground."""
    x = np.clip(1 - np.arange(r.FW) / 1000.0, 0, 1)
    return np.broadcast_to((1 - 0.45 * x * x * (3 - 2 * x))[None, :], (r.FH, r.FW)).astype("f4")
NUM_PX = 160
NUM_BASE = r.YEAR_BASE - 24 - 40


def _num_font():
    from PIL import ImageFont
    return ImageFont.truetype(fonts.path("Manrope-600"), NUM_PX)


def number_layer(items):
    from PIL import ImageDraw
    big = [i for i in items if i[0] == "title160"]
    rest = [i for i in items if i[0] != "title160"]
    a = r.text_layer(rest)
    im = Image.new("L", (r.FW, r.FH), 0)
    d = ImageDraw.Draw(im)
    for _, x, y, t in big:
        d.text((x, y), t, font=_num_font(), fill=255, anchor="ls")
    return np.maximum(a, np.asarray(im, "f4") / 255)


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "render"
    if cmd == "fields":
        fields()
    elif cmd == "fetch":
        fetch(*sys.argv[2:])
    else:
        print(render(sys.argv[2] if len(sys.argv) > 2 else f"{DOWNLOADS}/viirs_2026-08-22.jpg"))
