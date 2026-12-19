"""s7_whole: one slow eased pull back from the Azerbaijan coast (Absheron centred) to the whole.png framing.
22 s at 30 fps (21 s slot plus a 1 s hold). Camera cubic-bezier(0.65, 0, 0.35, 1) over the first 19 s.
The 1995 outline and fill fade in over 2 s from 2 s; the type fades in over 1 s at 14 s.
Run from film/look: nice -n 19 out/film/.venv/bin/python seg_whole.py [--stills]"""
import json
import multiprocessing as mp
import os
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage import color, measure

import common as c
import grade
import render as r
import whole as w

FPS, N = 30, 660
CAM_S, FADE0, FADE_S, TYPE0, TYPE_S = 19.0, 2.0, 2.0, 14.0, 1.0
KP = 250.0                                       # plate: px per degree of latitude (1.05x the photograph in latitude)
KXP = KP * np.cos(np.radians(w.LAT_STD))
LAT_TOP = w.LATC + r.FH / 2 / w.K
PW, PH = int(round(r.FW / w.KX * KXP)), int(round(r.FH / w.K * KP))
K0, C0 = 300.0, (49.95, 40.40)                   # start: 1.26x the photograph in latitude, Absheron centred
K1, C1 = w.K, (w.LON_LEFT + r.FW / 2 / w.KX, w.LATC)
SEA = (46.0, 56.4, 47.8, 36.0)                   # lon W, lon E, lat N, lat S of the sea masks' region on the plate
OPACITY, VIGNETTE = w.OPACITY, 0.45
RANGE0, RANGE_S = TYPE0 + 1.5, 1.0               # the range arithmetic line: 1.5 s after the number
DATE0, DATE_HOLD, DATE_S = 2.0, 5.0, 1.0         # the date line: in at 2 s, 5 s visible, out over 1 s
RANGE_BASE = w.NUM_BASE - 172                    # above the number's cap height, same left edge


def lonlat_at(x, y):
    return w.LON_LEFT + (x + 0.5) / KXP, LAT_TOP - (y + 0.5) / KP


def sample_region(field, step=200):
    """Field (0..16 block means) at plate resolution inside SEA; returns (x0, y0, array 0..1)."""
    x0, x1 = int((SEA[0] - w.LON_LEFT) * KXP), int((SEA[1] - w.LON_LEFT) * KXP)
    y0, y1 = int((LAT_TOP - SEA[2]) * KP), int((LAT_TOP - SEA[3]) * KP)
    f = ndimage.gaussian_filter(field.astype("f4") / (w.BLK * w.BLK), 0.6)
    out = np.zeros((y1 - y0, x1 - x0), "f4")
    for a in range(0, y1 - y0, step):
        lon, lat = lonlat_at(np.arange(x0, x1), np.arange(y0 + a, min(y0 + a + step, y1)))
        x, y = w.laea(lon[None, :], lat[:, None])
        cr = np.stack([(w.TOP - y) / (w.RES * w.BLK) - 0.5, (x - w.LEFT) / (w.RES * w.BLK) - 0.5])
        out[a:a + step] = ndimage.map_coordinates(f, cr, order=1, mode="constant", cval=0.0)
    return x0, y0, out


def build_plate():
    z = np.load(w.FIELDS)
    im, _ = w.load_photo(f"{w.DOWNLOADS}/{w.SEAM_FILE}")
    p8f = w.frame_photo(im)                                      # frame-size look, for the colour tests and medians
    sea_f = w.sample_field(z["sea26"], 1, 0.6)
    water_f = (sea_f > 0.5) | w.other_water(p8f)
    lab = color.rgb2lab(p8f.astype("f4") / 255)
    core = ndimage.binary_erosion(sea_f > 0.5, iterations=8)
    med = [np.median(lab[..., k][core]) for k in range(3)]
    plate = np.asarray(im.resize((PW, PH), Image.LANCZOS, box=w.photo_box()))
    # sea alpha at plate resolution: the 2026 mask where we have it, the colour-found water elsewhere
    x0, y0, s26 = sample_region(z["sea26"])
    alpha = np.asarray(Image.fromarray(water_f.astype("f4"), "F").resize((PW, PH), Image.BILINEAR))
    alpha = np.clip((alpha - 0.5) * 1.6 + 0.5, 0, 1)
    sub = np.clip((s26 - 0.5) * 1.6 + 0.5, 0, 1)
    alpha[y0:y0 + sub.shape[0], x0:x0 + sub.shape[1]] = sub
    Lt, at, bt = grade.sea_tone_lab()
    out = np.empty_like(plate)
    for a in range(0, PH, 300):
        p = plate[a:a + 300].astype("f4") / 255
        lb = color.rgb2lab(p)
        L = Lt + (lb[..., 0] - med[0]) * 0.55
        sea = color.lab2rgb(np.stack([np.clip(L, 4, 90), at + (lb[..., 1] - med[1]) * 0.35, bt + (lb[..., 2] - med[2]) * 0.35], -1).astype("f8")).astype("f4")
        sa = alpha[a:a + 300, :, None]
        out[a:a + 300] = r.to8(grade.finish(p * (1 - sa) + sea * sa))
    # fill alpha (uint8) and the 1995 outline polylines, both in plate pixels
    fx, fy, ex = sample_region(z["exposed"])
    fill = np.zeros((PH, PW), "u1")
    fill[fy:fy + ex.shape[0], fx:fx + ex.shape[1]] = np.clip(ex * 255, 0, 255).astype("u1")
    gx, gy, s95 = sample_region(z["sea95_filled"])
    f = ndimage.gaussian_filter(s95, 0.8)
    polys = []
    for p in measure.find_contours(f, 0.5):
        pts = np.stack([p[:, 1] + gx + 0.5, p[:, 0] + gy + 0.5], 1).astype("f4")   # px-edge coordinates
        if np.hypot(*np.diff(pts, axis=0).T).sum() < 100:
            continue
        polys.append(r._chaikin(pts, bool(np.allclose(pts[0], pts[-1])), 1))
    return Image.fromarray(out), Image.fromarray(fill), polys


def cam(t):
    u = r.ease(min(t / CAM_S, 1.0), 0.65, 0.0, 0.35, 1.0)
    k = np.exp(np.log(K0) + (np.log(K1) - np.log(K0)) * u)
    clon, clat = C0[0] + (C1[0] - C0[0]) * u, C0[1] + (C1[1] - C0[1]) * u
    s = k / KP                                                    # output px per plate px
    wd, ht = r.FW / s, r.FH / s
    cx, cy = (clon - w.LON_LEFT) * KXP, (LAT_TOP - clat) * KP
    box = (cx - wd / 2, cy - ht / 2, cx + wd / 2, cy + ht / 2)
    return (max(box[0], 0.0), max(box[1], 0.0), min(box[2], float(PW)), min(box[3], float(PH))), s, u


def ramp(t, t0, dur):
    return r.ease((t - t0) / dur, 0.16, 1.0, 0.3, 1.0)


_S = {}


def frame(i):
    t = i / FPS
    box, s, u = cam(t)
    base, fill, polys = _S["plate"], _S["fill"], _S["polys"]
    img = np.asarray(base.resize((r.FW, r.FH), Image.LANCZOS, box=box), "f4") / 255
    x = np.clip(1 - np.arange(r.FW) / 1000.0, 0, 1)
    img = img * (1 - VIGNETTE * u * x * x * (3 - 2 * x))[None, :, None]
    fa, ta = ramp(t, FADE0, FADE_S), ramp(t, TYPE0, TYPE_S)
    if fa > 0:
        m = np.asarray(fill.resize((r.FW, r.FH), Image.BILINEAR, box=box), "f4") / 255
        m = (np.clip(m, 0, 1) * OPACITY * fa)[..., None]
        img = img * (1 - m) + img * grade.SEABED * m
        ko = 1 - (1 - _S["ko"]) * ta
        img = r.over(img, r.line_alpha(polys, box, s, 2.0) * ko, r.YELLOW, fa)
    img = img * (1 - r.scrim())
    if ta > 0:
        img = r.over(img, _S["type"], r.TEXT, ta)
    ra = ramp(t, RANGE0, RANGE_S)
    if ra > 0:
        img = r.over(img, _S["range"], r.TEXT, ra)
    da = ramp(t, DATE0, DATE_S) * (1 - ramp(t, DATE0 + DATE_HOLD, DATE_S))
    if da > 0:
        img = r.over(img, _S["date"], r.TEXT, da)
    return img + r.grain(np.random.default_rng(7 * 100003 + i))


def _work(i):
    return i, r.to8(frame(i)).tobytes()


def main():
    plate, fill, polys = build_plate()
    items = [("title160", r.MX, w.NUM_BASE, "22,600 km\u00b2"),
             ("mono", r.MX, r.YEAR_BASE, "THE WHOLE CASPIAN  \u00b7  GIVE OR TAKE 3,000")]
    rg = json.load(open(f"{c.ROOT}/out/whole/range_1995_2026.json"))["range"]["whole"]
    rnd = lambda x: f"{int(x + 0.5):,}"
    rline = f"1.96 \u00b7 SQRT(2) \u00b7 S / SHARE  =  {rnd(rg['random_half_km2'])}   60 M \u00d7 EDGE  =  {rnd(rg['bias_half_km2'])}"
    print(rline, rnd(rg["half_range_km2"]), flush=True)
    _S.update(range=r.text_layer([("mono", r.MX, RANGE_BASE, rline)]),
              date=r.text_layer([("mono", r.MX, r.YEAR_BASE, "22 AUG 2026  \u00b7  1995 SHORELINE IN YELLOW")]))
    _S.update(plate=plate, fill=fill, polys=polys, type=w.number_layer(items),
              ko=r.knockout(r.MX - 40, w.NUM_BASE - 150, r.MX + w._num_font().getlength(items[0][3]) + 60, r.YEAR_BASE + 30))
    print("plate", plate.size, "polylines", len(polys), flush=True)
    if "--stills" in sys.argv:
        for i in (90, 480, 659):
            Image.fromarray(r.to8(frame(i))).save(f"{w.V2}/seg_still_{i}.png")
        return
    os.makedirs(f"{w.V2}/seg", exist_ok=True)
    cmd = ["/usr/local/bin/ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{r.FW}x{r.FH}",
           "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "medium",
           "-crf", "19", "-maxrate", "20M", "-bufsize", "40M", "-pix_fmt", "yuv420p", "-threads", "2", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-an", "-movflags", "+faststart", f"{w.V2}/seg/s7_whole_new.mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with mp.get_context("fork").Pool(2) as pool:
        for i, b in pool.imap(_work, range(N), chunksize=2):
            p.stdin.write(b)
            if i % 60 == 0:
                print(i, flush=True)
    p.stdin.close()
    p.wait()


if __name__ == "__main__":
    main()
