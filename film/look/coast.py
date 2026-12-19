"""Film v2 stills from the 60 m whole-coast arrays (out/rgb/YEAR.npy): the flight frames, the 640 frame,
the Nerimanabad frame, the seam test and the fill number check. Same grade, same lines, same type as the
approved look; the grade is measured and applied once per year on the whole coast (in row strips), saved as a
uint8 plate in out/film/v2/cache/, and every later render only crops that plate.

Usage: coast.py plates | numbers | flights | seams | 640 | neriman | gizilcheck"""
import json
import os
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage
from skimage import color

import common as c
import fonts
import grade
import render as r
import stills

V2 = f"{c.OUT}/v2"
CACHE2 = f"{V2}/cache"
H, W = c.H_FRAME, c.W_FRAME
PX_KM2 = 0.0036                       # one 60 m pixel
MIN_PX_60 = 32                        # the grade's 130 px speck limit at 30 m, on the 60 m grid
STRIP = 512
BARRIER = 1.2                         # luminance step per 4 px block that cuts a sea region (a path edge)
# camera centres on the 60 m grid (x, y): the Kura mouth and the Absheron peninsula
SOUTH = (1130, 4800)
NORTH = (2115, 2780)                 # whole peninsula in frame, the Baku bay (dark sea) lower left under the type
WORST = (900, 950)                    # top left of the 960x540 crop of the worst seam (2026, north-west coast)
WIDE_S = 0.62                         # frame shows the full 3075 px width (1920 / 3075 = 0.6244)


def rgb(year):
    return np.ascontiguousarray(np.load(f"{c.ROOT}/out/rgb/{year}.npy", mmap_mode="r").transpose(1, 2, 0))


def seas():
    """Filled open-sea masks of 1995 and 2026 on the whole coast, built exactly like the Gizil ones."""
    return c.sea_masks(c.COAST, "coast", keep={1995, 2026})


KEEP_LARGE = 0.0                     # share of the sea's large-scale luminance kept inside a path region


def flatten_sea(out, sea):
    """Inside the sea only: take out the large-scale luminance steps between Landsat paths. The sea's own luminance is
    low-passed (about 50 px) inside each path region (regions are cut at the detected steps, so no ringing at a seam),
    and the difference to the single sea tone is subtracted. Fine texture and land are untouched."""
    f = 4
    hh, ww = H // f * f, W // f * f
    p4 = np.asarray(out[:hh, :ww]).reshape(hh // f, f, ww // f, f, 3).mean((1, 3)) / 255
    lab4 = color.rgb2lab(p4)
    L4 = lab4[..., 0]
    m4 = ndimage.binary_erosion(sea[:hh, :ww].reshape(hh // f, f, ww // f, f).mean((1, 3)) > 0.99)
    den = ndimage.gaussian_filter(m4.astype("f4"), 1.5)
    g = 0
    for k in range(3):        # steps in lightness or in colour cut a region
        Ls = ndimage.gaussian_filter(lab4[..., k] * m4, 1.5) / np.maximum(den, 1e-3)
        g = g + (ndimage.sobel(Ls, 0) ** 2 + ndimage.sobel(Ls, 1) ** 2) / 64
    g = np.sqrt(g)
    B = ndimage.binary_dilation((g > BARRIER) & m4, iterations=2)
    lab, n = ndimage.label(m4 & ~B)
    sizes = np.bincount(lab.ravel())
    Lb = np.zeros(lab4.shape, "f4")
    ok = np.zeros(L4.shape, bool)
    for l in np.nonzero(sizes[1:] > 400)[0] + 1:
        mk = lab == l
        w = np.maximum(ndimage.gaussian_filter(mk.astype("f4"), 12), 1e-3)
        for k in range(3):
            v = ndimage.gaussian_filter(lab4[..., k] * mk, 12) / w
            Lb[..., k][mk] = v[mk]
        ok[mk] = True
    idx = ndimage.distance_transform_edt(~ok, return_indices=True)[1]
    Lb = Lb[idx[0], idx[1]]
    tone = np.array(grade.sea_tone_lab(), "f4")
    corr = np.stack([ndimage.zoom((Lb[..., k] - tone[k]) * (1 - KEEP_LARGE), f, order=1) for k in range(3)], -1).astype("f4")
    corr = np.pad(corr, ((0, H - corr.shape[0]), (0, W - corr.shape[1]), (0, 0)), mode="edge")
    sa = grade.up(sea, size=(W, H))
    for r0 in range(0, H, STRIP):
        r1 = min(r0 + STRIP, H)
        lab_ = color.rgb2lab(out[r0:r1].astype("f4") / 255)
        lab_ = lab_ - corr[r0:r1] * sa[r0:r1][..., None]
        lab_[..., 0] = np.clip(lab_[..., 0], 2, 98)
        out[r0:r1] = (np.clip(color.lab2rgb(lab_.astype("f8")), 0, 1) * 255 + 0.5).astype("u1")
    return B, lab


def plate(year, force=False, fill=None, tag=""):
    """Graded whole-coast plate (H, W, 3) uint8. The grade is measured on the Gizil window, against the approved
    hero photograph's references, so the flight cuts into the hero with the same land colour and sea tone; the
    same maps are then applied to the whole coast (slope 1 beyond the measured range). Nothing is evened out
    between Landsat paths: whatever steps the sources have stay."""
    path = f"{CACHE2}/plate_coast_{year}{tag}.npy"
    if os.path.exists(path) and not force:
        return np.load(path, mmap_mode="r")
    os.makedirs(CACHE2, exist_ok=True)
    S = seas()
    img = rgb(year)
    G = c.GIZIL
    win = (slice(G["y0"], G["y0"] + G["h"]), slice(G["x0"], G["x0"] + G["w"]))
    refs = grade.Refs(c.sea_masks())
    f = grade.fit(np.ascontiguousarray(img[win]), S[year][win], S[c.BASELINE][win], refs, extend=True)
    size = (W, H)
    sa = grade.up(S[year], size=size)
    m = grade.seabed_alpha(S[year], S[c.BASELINE], MIN_PX_60, size) if fill is None else grade.up(fill, size=size)
    out = np.empty((H, W, 3), "u1")
    for r0 in range(0, H, STRIP):
        r1 = min(r0 + STRIP, H)
        g = grade.apply(img[r0:r1], sa[r0:r1], f, m[r0:r1])
        out[r0:r1] = (g * 255 + 0.5).astype("u1")
    flatten_sea(out, S[year])
    np.save(path, out)
    return np.load(path, mmap_mode="r")


# ---------------------------------------------------------------- camera
def box_at(cx, cy, s):
    """Camera box in 60 m pixels for output scale s (output px per source px), centred on (cx, cy), kept inside the plate."""
    w, h = r.FW / s, r.FH / s
    x0 = min(max(cx - w / 2, 0), W - w)
    y0 = min(max(cy - h / 2, 0), H - h)
    return (x0, y0, x0 + w, y0 + h)


def crop(pl, box, s):
    """Float 0..1 frame from the plate. At s = 1 with an integer box this is a straight copy of source pixels."""
    x0, y0, x1, y1 = box
    if s == 1.0:
        xi, yi = int(round(x0)), int(round(y0))
        return np.asarray(pl[yi:yi + r.FH, xi:xi + r.FW], dtype="f4") / 255, (xi, yi, xi + r.FW, yi + r.FH)
    X0, Y0, X1, Y1 = int(np.floor(x0)) - 2, int(np.floor(y0)) - 2, int(np.ceil(x1)) + 2, int(np.ceil(y1)) + 2
    X0, Y0, X1, Y1 = max(X0, 0), max(Y0, 0), min(X1, W), min(Y1, H)
    sub = np.ascontiguousarray(pl[Y0:Y1, X0:X1])
    b = (x0 - X0, y0 - Y0, x1 - X0, y1 - Y0)
    return np.asarray(Image.fromarray(sub).resize((r.FW, r.FH), Image.BICUBIC, box=b), dtype="f4") / 255, box


_CONT = {}


def lines(year):
    if year not in _CONT:
        m = seas()[year]
        if year == c.BASELINE:        # open sea only: river channels (thin water arms) drop out of the line, the coast stays
            m = ndimage.binary_opening(m, iterations=3)
        _CONT[year] = r.contours(m, min_perimeter=18.0, k=1)
    return _CONT[year]


def frame(year, cx, cy, s=1.0, line=True, text=(), seed=1, ko_w=None):
    """One flight/frame still. line: the 1995 shoreline in #f0be00 (2026 frames only)."""
    pl = plate(year)
    img, box = crop(pl, box_at(cx, cy, s), s)
    if line:
        ko = stills.ko_for(ko_w) if ko_w else 1.0
        img = r.over(img, r.line_alpha(lines(c.BASELINE), box, s, 2.0) * ko, r.YELLOW)
    return stills.finish(img, list(text), seed), box


# ---------------------------------------------------------------- numbers
def numbers():
    """Whole-coast fill in km2, before and after the look's speck cleanup, plus the data.json definition."""
    S = seas()
    s95, s26 = S[1995], S[2026]
    raw = s95 & ~s26
    n_raw = int(raw.sum())
    size = (W, H)
    hard = (grade.up(s95, size=size) > 0.5) & (grade.up(s26, size=size) < 0.5)
    n_soft = int(hard.sum())
    m = grade.seabed_alpha(s26, s95, MIN_PX_60, size)
    n_clean = int((m > 0.5).sum())
    # data.json: sea() of the unfilled 1995 water, within 10 km of its edge, minus ALL 2026 water
    prev, w95, w26 = None, None, None
    for y in range(1990, 2027):
        z = np.load(f"{c.ROOT}/out/masks/{y}.npz")
        un = lambda a: np.unpackbits(a)[: H * W].reshape(H, W).astype(bool)
        w, seen = un(z["water"]), un(z["seen"])
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        if y == 1995:
            w95 = w
        if y == 2026:
            w26 = w
    sea95 = c._sea(w95)
    near = ndimage.distance_transform_edt(sea95) <= 10000 / 60
    n_data = int((sea95 & near & ~w26).sum())
    n_near = int((raw & near).sum())
    n_clean_near = int(((m > 0.5) & near).sum())
    res = dict(look_fill_raw_within_10km_km2=round(n_near * PX_KM2, 1), look_fill_cleanup_within_10km_km2=round(n_clean_near * PX_KM2, 1),
               look_fill_raw_km2=round(n_raw * PX_KM2, 1), look_fill_after_soft_threshold_km2=round(n_soft * PX_KM2, 1),
               look_fill_after_cleanup_km2=round(n_clean * PX_KM2, 1), data_json_definition_km2=round(n_data * PX_KM2, 1),
               px_raw=n_raw, px_clean=n_clean, px_data=n_data)
    json.dump(res, open(f"{V2}/numbers.json", "w"), indent=1)
    return res


def flights():
    """The four 1.0x flight frames (names as asked) and the four 0.62x ones (suffix _wide)."""
    for scale, suffix in ((1.0, ""), (r.FW / W, "_wide")):
        for name, (cx, cy) in (("south", SOUTH), ("north", NORTH)):
            for year in (1995, 2026):
                img, _ = frame(year, cx, cy, scale, line=year == 2026, seed=7)
                img.save(f"{V2}/flight_{year}_{name}{suffix}.png")


def coast_640():
    """Last frame of the 2026 flight (north framing) with the one peak number."""
    label = "SEABED UNCOVERED SINCE 1995  \u00b7  GIVE OR TAKE 150"
    big = "640 km\u00b2"
    f = ImageFont.truetype(fonts.path("Manrope-600-prop"), r.BIG_PX)
    ko = r.knockout(r.MX - 40, r.YEAR_BASE - 24 - 40 - r.BIG_PX, r.MX + max(f.getlength(big), r.mono_width(label)) + 60,
                    r.YEAR_BASE + 30)
    img, box = crop(plate(2026), box_at(*NORTH, 1.0), 1.0)
    img = r.over(img, r.line_alpha(lines(c.BASELINE), box, 1.0, 2.0) * ko, r.YELLOW)
    # the coast runs into the lower left corner: a soft local shade (no hue) keeps the number readable on bright land
    yy, xx = np.mgrid[0:r.FH, 0:r.FW].astype("f4")
    shade = 0.42 * np.exp(-(((xx - 330) / 520) ** 2 + ((yy - 900) / 190) ** 2))
    img = img * (1 - shade[..., None])
    stills.finish(img, [("big", r.MX, r.YEAR_BASE - 24 - 48, big), ("mono", r.MX, r.YEAR_BASE, label)],
                  11).save(f"{V2}/coast_640.png")


def transect(ax, ay, s26, s95):
    """The village's measurement: from the 1995 shore pixel (ax, ay) along the shortest way to the open sea of 2026.
    Returns the unit direction, the two edge crossings (t in 60 m pixels from the anchor centre) and the
    retreat the repo's method gives (median of the distance over the 5 nearest 1995 shore pixels)."""
    from scipy.spatial import cKDTree
    pad = 60
    sl = (slice(ay - pad, ay + pad + 1), slice(ax - pad, ax + pad + 1))
    m26, m95 = s26[sl], s95[sl]
    dist, idx = ndimage.distance_transform_edt(~m26, return_indices=True)
    cy, cx = pad, pad
    ty, tx = idx[0][cy, cx], idx[1][cy, cx]
    d = np.array([tx - cx, ty - cy], float)
    d /= np.hypot(*d)
    shore = m95 & ~ndimage.binary_erosion(m95, border_value=1)
    pts = np.argwhere(shore)
    k5 = pts[cKDTree(pts).query([cy, cx], k=5)[1]]
    median_m = float(np.median(dist[k5[:, 0], k5[:, 1]])) * 60
    sm = lambda m: ndimage.gaussian_filter(m.astype("f4"), 1.3)
    f95, f26 = sm(m95), sm(m26)
    ts = np.arange(-3, 60, 0.02)
    xs, ys = cx + d[0] * ts, cy + d[1] * ts
    v95 = ndimage.map_coordinates(f95, [ys, xs], order=1)
    v26 = ndimage.map_coordinates(f26, [ys, xs], order=1)
    t95 = ts[np.where((v95[:-1] >= 0.5) & (v95[1:] < 0.5) | (v95[:-1] < 0.5) & (v95[1:] >= 0.5))[0][0]]
    t26 = ts[np.where((v26[:-1] < 0.5) & (v26[1:] >= 0.5) & (ts[1:] > t95))[0][0]]
    return d, t95, t26, median_m


def neriman():
    P = [p for p in json.load(open(f"{c.SITE}/places.json"))["places"] if p["name_en"] == "N\u0259rimanabad"][0]
    S = seas()
    G = c.GIZIL
    ax, ay = P["x"], P["y"]
    d, t95, t26, median_m = transect(ax, ay, S[2026], S[1995])
    print("transect: median 5-px retreat %.0f m (places.json %d), edge to edge %.0f m, direction %s"
          % (median_m, P["retreat_m"], (t26 - t95) * 60, np.round(d, 2)))
    t26 = t95 + P["retreat_m"] / 60               # the bar is the published 1440 m, from the 1995 edge
    # photo coordinates (30 m @2x photo of the Gizil window): pixel centre of 60 m pixel i is 2 i + 1
    lx, ly = ax - G["x0"], ay - G["y0"]
    p0 = np.array([2 * lx + 1 + 2 * d[0] * t95, 2 * ly + 1 + 2 * d[1] * t95])
    p1 = np.array([2 * lx + 1 + 2 * d[0] * t26, 2 * ly + 1 + 2 * d[1] * t26])
    s_out = 1.3                                   # output px per photo px: the most a 30 m photo may be enlarged
    zoom = s_out / r.COVER
    mid = (p0 + p1) / 2
    # keep the bar clear of the type block: centre the camera right and below the bar's middle
    box, s = r.camera(zoom, cy=mid[1] + 90, cx=mid[0] - 120)
    dx = max(0 - box[0], 0) - max(box[2] - grade.W2, 0)          # the photo ends at its edge: slide the box inside
    dy = max(0 - box[1], 0) - max(box[3] - grade.H2, 0)
    box = (box[0] + dx, box[1] + dy, box[2] + dx, box[3] + dy)
    pl = grade.plates([2026])[2026]
    img = r.crop(pl, box)
    seas_g = c.sea_masks()
    label = "N\u018fRIMANABAD"
    ko = r.knockout(r.MX - 40, r.LABEL_BASE - 40, r.MX + r.mono_width(label) + 60, r.YEAR_BASE + 30)
    img = r.over(img, r.line_alpha(r.contours(seas_g[1995]), box, s, 2.0) * ko, r.YELLOW)
    # measure bar in output px, 1995 edge to 2026 edge
    q0, q1 = (p0 - [box[0], box[1]]) * s, (p1 - [box[0], box[1]]) * s
    length = float(np.hypot(*(q1 - q0)))
    bar = Image.new("L", (r.FW * r.SS, r.FH * r.SS), 0)
    dr = ImageDraw.Draw(bar)
    n = np.array([-d[1], d[0]])
    a, b = q0 * r.SS, q1 * r.SS
    dr.line([tuple(a), tuple(b)], fill=255, width=2 * r.SS)
    for e in (a, b):
        dr.line([tuple(e - n * 9 * r.SS), tuple(e + n * 9 * r.SS)], fill=255, width=2 * r.SS)
    alpha = np.asarray(bar.resize((r.FW, r.FH), Image.BOX), dtype="f4") / 255
    img = r.over(img, alpha, r.TEXT)
    # bar label sits on the side of the bar away from the sea, beside its middle
    mid_o = (q0 + q1) / 2
    lab_xy = mid_o + n * 26 * np.sign(n[0] if abs(n[0]) > 0.2 else 1) + [0, 0]
    items = [("mono", r.MX, r.YEAR_BASE, label), ("monol", float(lab_xy[0]), float(lab_xy[1]) + 8, "1.4 km")]
    stills.finish(img * 1.0, items, 12).save(f"{V2}/neriman.png")
    print("bar: from %s to %s, %.1f output px" % (np.round(q0), np.round(q1), length))
    print("box (photo px)", np.round(box, 1), "scale", round(s, 3))
    return length


def contour_proof():
    """The 1995 contour drawn on the raw (ungraded) 1995 out/rgb pixels, 3x nearest-neighbour."""
    x0, y0, w, h = 330, 5120, 640, 360
    raw = np.ascontiguousarray(np.load(f"{c.ROOT}/out/rgb/1995.npy", mmap_mode="r")[:, y0:y0 + h, x0:x0 + w].transpose(1, 2, 0))
    k = 3
    im = Image.fromarray(raw).resize((w * k, h * k), Image.NEAREST)
    d = ImageDraw.Draw(im)
    for polys, col in ((lines(1995), (240, 190, 0)),):
        for p in polys:
            q = (p - [x0, y0]) * k
            if q[:, 0].max() < 0 or q[:, 1].max() < 0 or q[:, 0].min() > w * k or q[:, 1].min() > h * k:
                continue
            d.line([tuple(v) for v in q.tolist()], fill=col, width=2)
    im.save(f"{c.OUT}/v2/proof_contour_raw1995.png")


def sharpness_compare():
    """Approved frame_a (30 m photo) next to the whole-coast plate rendered into the same camera box (60 m, 2.19x enlarged)."""
    G = c.GIZIL
    s = r.FW / G["w"]
    cy = G["y0"] + G["h"] / 2
    img, _ = frame(2026, G["x0"] + G["w"] / 2, cy, s, line=True, seed=1, ko_w=None)
    a = Image.open(f"{c.OUT}/frame_a.png").convert("RGB")
    box = (780, 330, 1380, 730)
    sh = Image.new("RGB", (1210, 400), (0, 0, 0))
    sh.paste(a.crop(box), (0, 0))
    sh.paste(img.convert("RGB").crop(box), (610, 0))
    sh.save(f"{V2}/sharpness_compare.png")


def worst_spot():
    """flight_worst.png: the hardest path edge in the open sea along the 2026 flight corridor, 2x nearest neighbour."""
    x0, y0 = WORST
    pl = plate(2026)
    crop_ = np.asarray(pl[y0:y0 + 540, x0:x0 + 960])
    Image.fromarray(crop_).resize((1920, 1080), Image.NEAREST).save(f"{V2}/flight_worst.png")


def published_fill():
    """The 644 km2 definition of src/caspian/maps/frames.py: open sea of 1995 (unfilled), within 10 km of its edge,
    and not water in 2026 (any water). 178,888 px."""
    path = f"{CACHE2}/pub_fill.npy"
    if os.path.exists(path):
        return np.load(path)
    prev, w95, w26 = None, None, None
    for y in range(1990, 2027):
        z = np.load(f"{c.ROOT}/out/masks/{y}.npz")
        un = lambda a: np.unpackbits(a)[: H * W].reshape(H, W).astype(bool)
        w, seen = un(z["water"]), un(z["seen"])
        if prev is not None:
            w = np.where(seen, w, prev)
        prev = w
        if y == 1995:
            w95 = w
        if y == 2026:
            w26 = w
    sea95 = c._sea(w95)
    near = ndimage.distance_transform_edt(sea95) <= 10000 / 60
    m = sea95 & near & ~w26
    np.save(path, m)
    return m


def lab_medians(img, s26, s95, size):
    """Median Lab of the sea core and of stable land, the way the grade measures them."""
    a = grade.up(s26, size=size) > 0.5
    core = ndimage.binary_erosion(a, iterations=8)
    st = ndimage.binary_erosion(grade.up(s26 | s95, size=size) < 0.5, iterations=6)
    out = {}
    for n, m in (("sea", core), ("land", st)):
        lab = color.rgb2lab(img[m].astype("f4").reshape(-1, 1, 3) / 255)[:, 0]
        out[n] = np.round(np.median(lab, 0), 1).tolist()
    return out


def gizilcheck():
    """Sea and land Lab medians in the Gizil window: approved hero plates against the whole-coast plates."""
    G = c.GIZIL
    sg, S = c.sea_masks(), seas()
    sl = (slice(G["y0"], G["y0"] + G["h"]), slice(G["x0"], G["x0"] + G["w"]))
    for y in (2026, 1995):
        ap = np.asarray(Image.open(grade.plate_path("gizil", y)))
        print(y, "approved", lab_medians(ap, sg[y], sg[1995], (grade.W2, grade.H2)))
        pl = np.asarray(plate(y)[sl])
        print(y, "coast   ", lab_medians(pl, S[y][sl], S[1995][sl], (G["w"], G["h"])))


if __name__ == "__main__":
    os.makedirs(CACHE2, exist_ok=True)
    for a in sys.argv[1:]:
        if a == "numbers":
            print(numbers())
        elif a == "proof":
            contour_proof()
        elif a == "sharp":
            sharpness_compare()
        elif a == "worst":
            worst_spot()
        elif a == "640":
            coast_640()
        elif a == "neriman":
            neriman()
        elif a == "flights":
            flights()
        elif a == "gizilcheck":
            gizilcheck()
        elif a == "plates":
            for y in (2026, 1995):
                plate(y, force=True)
