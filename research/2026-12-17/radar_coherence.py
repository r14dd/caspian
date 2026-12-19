"""Does radar coherence draw the same 1996 shoreline as our Landsat water rule?

ERS-1 (15 May 1996 07:29 UTC) and ERS-2 (16 May) imaged the same Azerbaijani-coast frame
one day apart, 124 to 126 m apart across the look direction (radar_baseline.py). Over a day
land keeps its radar phase pattern (high coherence) and open water does not (low). Landsat 5
imaged the frame on 17 May 1996. Same sea edge or not?

Stage 1, `radar`: no Landsat anywhere in it. Coregister ERS-2 to ERS-1, estimate
coherence on 60 m ground blocks, geocode it onto the whole.py grid.
Stage 2, `compare`: Landsat of 17 May and the score. Run once, after the stage-1 rules are
committed. Run from the repo root: nice -n 19 uv run --frozen python -W ignore
research/2026-12-17/radar_coherence.py radar|compare

PASS MARK (fixed before any radar shoreline was compared with Landsat). Inside 2 km either
side of the Landsat open-sea edge (the largest connected water body of the 17 May image, as
whole_area.open_sea), on pixels the radar covers and Landsat saw, at 60 m, BOTH must hold:
  (1) |net offset| <= 60 m: radar water minus Landsat water, area over edge length
      (validate.compare, "proj" = radar, so positive means radar has more water);
  (2) median unsigned distance from each Landsat edge pixel to the nearest radar edge pixel
      <= 60 m.
Reported with it: gross disagreement both ways, IoU, 90th percentile of that distance, and
the same for Kura and Gizil-Aghaj (frames.REGIONS boxes). Absheron lies north of the frame
(it ends near 39.78 N) and is not scored. The pass mark is judged with the inland position
correction if it was found reliable (rule in `shift_rule`), without it otherwise; both are
reported. No threshold, window, band or mark changes after the comparison.

RULES, all fixed at the commit of this file, before the comparison:
- Coregistration: amplitude cross-correlation on a grid of 512 x 256 pixel patches, peak found
  to 1/32 pixel, order-3 polynomial offsets with 3-MAD outlier rejection, ERS-2 resampled
  with a 5th-order spline on the azimuth-demodulated complex data. Wanted: residual scatter
  well under 0.2 pixel.
- Fringes: one smooth phase surface (order 3 polynomial in row and column) fitted to the
  fringe frequencies of the strong 256 x 128 (azimuth x range) patches, applied everywhere. Never a per-window
  frequency, which would lift coherence over water.
- Coherence: |sum s1 conj(s2) e^(-j phi)| / sqrt(sum |s1|^2 sum |s2|^2) over 3 range x 15
  azimuth pixels (about 60 x 60 m on the ground), blocks not overlapping.
- Ground position: ERS-1 control points are at zero ellipsoid height (checked: the orbit puts
  them at zero Doppler). A cell is put at the height max(Copernicus DEM, 1996 sea level) plus
  the EGM2008 undulation there (PROJ grid, -14 to +14 m across the frame; the 90 m DEM, as the
  30 m one is withheld for Azerbaijan; sea level -26.17 m from data/level.csv), moved toward
  the satellite track by height / tan(incidence). That is 2 to 3 m per metre, so the sea sits
  about 90 m off the control points' version of the map and the correction matters.
- Threshold: Otsu on the coherence histogram of cells within 5 km of the 1996 yearly-mask
  shore (out/masks, 1995 where 1996 was not seen); the 17 May image is never read for it.
  Water = coherence below it. Sea = largest 4-connected water area; land holes inside the sea
  of up to 50 cells (0.18 km2) are filled. Nothing else is patched: reeds, crops, wet mud,
  salt flats, forest and offshore structures that read as the wrong class stay wrong.
- Scored objects: radar open sea (the sea above) against Landsat open sea (largest connected
  water body of the 17 May vote). Edges are the sea pixels next to non-sea; edges within 2
  pixels of the rim of what the radar does not cover or Landsat did not see are dropped.
- Inland position shift (stage 2, `shift_rule`): band-passed Landsat MNDWI against band-passed
  minus-coherence on 8 km tiles of land more than 3 km from the 1996 yearly-mask shore and
  under 150 m high (DEM), shifts to +-8 pixels. A tile counts at normalised correlation 0.20
  or more with at least 3,000 usable pixels. RELIABLE only with at least 10 counted tiles and a
  robust spread of their shifts of 1.0 pixel or less in both directions; the shift is then the
  median over tiles, applied to the coherence field (bilinear) before the same threshold.
  Otherwise the comparison is judged without it. Both versions are reported. The shoreline is
  never used to find the shift.

Changes from the first plan, all before any radar-versus-Landsat number existed: seed offset
from a block-intensity correlation (ERS-2 starts 568 lines and 9 pixels away, not the 1,767
lines the header times suggest); ground height from the 90 m DEM instead of a flat sea
plane everywhere (the flat-plane version is kept in out/radar/ground.npz for the record).
"""
import json
import os
import sys
import time

import numpy as np
import rasterio
from scipy import ndimage

E1, E2 = "out/radar/ers1.E1", "out/radar/ers2.E2"
OUT = "out/radar"
REG = f"{OUT}/ers2_on_ers1.c64"  # ERS-2 resampled onto the ERS-1 grid (memmap, not committed)
PRF = 1679.902344
SEED = (568, 9)  # ERS-2 row, column minus ERS-1's: from a block-mean intensity cross-correlation
PATCH = (512, 256)
STRIP = 1500  # rows per block of work
LOOKS = (15, 3)  # azimuth x range pixels per coherence cell
FRINGE_PATCH = (256, 128)
ORDER = 3
UTC_FIRST = 26942.669561  # ERS-1 first line, seconds of day (SPH_FIRST_LINE_TIME)
LINE_DT = 5.95272693e-4
SNR_MIN = 8.0  # coregistration peak against the noise around it


def read(ds, r0, r1, c0=0, c1=None):
    return ds.read(1, window=((r0, r1), (c0, c1 or ds.width))).astype("c8")


def design(r, c, shape, order=ORDER):
    """Polynomial terms in row and column, scaled to about -1..1."""
    y, x = (np.asarray(r, "f8") - shape[0] / 2) / (shape[0] / 2), (np.asarray(c, "f8") - shape[1] / 2) / (shape[1] / 2)
    return np.stack([x ** p * y ** q for p in range(order + 1) for q in range(order + 1 - p)], -1)


def robust_fit(A, y, k=3.0, rounds=6):
    keep = np.ones(len(y), bool)
    for _ in range(rounds):
        coef = np.linalg.lstsq(A[keep], y[keep], rcond=None)[0]
        res = y - A @ coef
        sd = 1.4826 * np.median(np.abs(res[keep] - np.median(res[keep])))
        new = np.abs(res) <= k * max(sd, 1e-6)
        if (new == keep).all():
            break
        keep = new
    return coef, keep, res


# ---------------------------------------------------------------- 1. coregistration

def upsampled_peak(F, start, n=4, step=32):
    """Cross-correlation values on a fine grid around an integer peak, by direct DFT."""
    na, nr = F.shape
    ua = start[0] + np.arange(-n * step, n * step + 1) / step
    ur = start[1] + np.arange(-n * step, n * step + 1) / step
    ea = np.exp(2j * np.pi * np.outer(ua, np.fft.fftfreq(na)))
    er = np.exp(2j * np.pi * np.outer(np.fft.fftfreq(nr), ur))
    C = (ea @ F @ er).real
    i = np.unravel_index(C.argmax(), C.shape)
    return ua[i[0]], ur[i[1]]


def patch_offset(d1, d2, r, c):
    """(rows, columns) to add to an ERS-1 position to land on ERS-2, and the peak's quality."""
    h, w = PATCH
    a = np.abs(read(d1, r, r + h, c, c + w))
    b = np.abs(read(d2, r + SEED[0], r + SEED[0] + h, c + SEED[1], c + SEED[1] + w))
    a, b = a - a.mean(), b - b.mean()
    F = np.fft.fft2(a) * np.conj(np.fft.fft2(b))
    C = np.fft.ifft2(F).real
    i = np.unravel_index(C.argmax(), C.shape)
    k = [(i[j] + s // 2) % s - s // 2 for j, s in enumerate(C.shape)]
    ring = C.copy()  # quality: the peak against the correlation noise away from it
    ring[np.ix_([(k[0] + j) % h for j in range(-4, 5)], [(k[1] + j) % w for j in range(-4, 5)])] = np.nan
    snr = float(C.max() / np.nanstd(ring))
    ka, kr = upsampled_peak(F, k)
    # a(x + k) = b(x), so the ERS-2 position is the ERS-1 position minus k
    return SEED[0] - ka, SEED[1] - kr, snr


def coregister(log):
    """Offsets on a grid of patches, polynomial fit, residuals."""
    d1, d2 = rasterio.open(E1), rasterio.open(E2)
    H, W = d1.height, d1.width
    rows = np.arange(400, H - 1400, 1100)
    cols = np.arange(100, W - PATCH[1] - 100, 600)
    pts = []
    for r in rows:
        for c in cols:
            if r + SEED[0] + PATCH[0] + 100 > d2.height:
                continue
            dr, dc, snr = patch_offset(d1, d2, int(r), int(c))
            pts.append((r + PATCH[0] / 2, c + PATCH[1] / 2, dr, dc, snr))
    p = np.array(pts)
    good = p[:, 4] >= SNR_MIN
    A = design(p[:, 0], p[:, 1], (H, W))
    out = {"patches_tried": len(p), "patches_peak_ok": int(good.sum())}
    coef, used = [], good.copy()
    for j, name in ((2, "rows"), (3, "columns")):
        cf, keep, res = robust_fit(A[good], p[good, j])
        keep_all = np.zeros(len(p), bool)
        keep_all[np.flatnonzero(good)[keep]] = True
        used &= keep_all
        coef.append(cf)
        out[f"residual_rms_{name}_px"] = round(float(np.sqrt(np.mean(res[keep] ** 2))), 3)
        out[f"residual_mad_{name}_px"] = round(float(1.4826 * np.median(np.abs(res[keep]))), 3)
        out[f"fit_{name}_px_range"] = [round(float((A @ cf).min()), 2), round(float((A @ cf).max()), 2)]
    out["patches_used"] = int(used.sum())
    log(out)
    return np.array(coef), (H, W), out


def fdc_of(ds, rows=(2000, 6000)):
    """Mean Doppler centroid (Hz) from the phase step between neighbouring azimuth lines."""
    a = read(ds, *rows)
    return float(np.angle((a[1:] * np.conj(a[:-1])).sum()) / (2 * np.pi) * PRF)


def resample(coef, shape, log):
    """ERS-2 onto the ERS-1 grid: complex spline on azimuth-demodulated data, written to REG."""
    d1, d2 = rasterio.open(E1), rasterio.open(E2)
    H, W = shape
    f2 = fdc_of(d2, (3000, 7000))
    log({"ers2_doppler_hz": round(f2, 1)})
    reg = np.lib.format.open_memmap(REG + ".npy", "w+", "c8", (H, W))
    cc, rr_ = np.meshgrid(np.arange(W), np.arange(STRIP), indexing="xy")
    for r0 in range(0, H, STRIP):
        r1 = min(r0 + STRIP, H)
        r = np.arange(r0, r1)[:, None] + np.zeros((1, W))
        c = np.arange(W)[None, :] + np.zeros((r1 - r0, 1))
        A = design(r, c, shape)
        sr, sc = r + A @ coef[0], c + A @ coef[1]  # where each ERS-1 pixel is in ERS-2
        a0, a1 = int(np.floor(sr.min())) - 12, int(np.ceil(sr.max())) + 13
        c0, c1 = max(int(np.floor(sc.min())) - 12, 0), min(int(np.ceil(sc.max())) + 13, d2.width)
        pad_top = max(-a0, 0)
        src = np.zeros((a1 - a0, c1 - c0), "c8")
        lo, hi = max(a0, 0), min(a1, d2.height)
        src[lo - a0:hi - a0] = read(d2, lo, hi, c0, c1)
        k = np.arange(a0, a1)[:, None]
        src *= np.exp(-2j * np.pi * f2 / PRF * k)  # to baseband in azimuth
        coords = np.stack([sr - a0, sc - c0])
        re = ndimage.map_coordinates(src.real, coords, order=5, mode="constant", cval=0.0, output=np.float32)
        im = ndimage.map_coordinates(src.imag, coords, order=5, mode="constant", cval=0.0, output=np.float32)
        out = (re + 1j * im).astype("c8") * np.exp(2j * np.pi * f2 / PRF * sr).astype("c8")
        reg[r0:r1] = out
        print(f"  resampled rows {r0}-{r1}", flush=True)
    reg.flush()


# ---------------------------------------------------------------- 2. fringes and coherence

PEAK_MIN = 40.0  # fringe spectral peak over the median of the spectrum


def fringe_samples(log):
    """Fringe frequency (cycles per pixel, azimuth and range) on a grid of patches, with a quality."""
    d1 = rasterio.open(E1)
    reg = np.load(REG + ".npy", mmap_mode="r")
    H, W = reg.shape
    h, w = FRINGE_PATCH
    win = np.outer(np.hanning(h), np.hanning(w))
    pts = []
    for r in range(300, H - 300 - h, 700):
        s1 = d1.read(1, window=((r, r + h), (0, W))).astype("c8")
        s2 = np.asarray(reg[r:r + h])
        for c in range(100, W - 100 - w, 300):
            a, b = s1[:, c:c + w], s2[:, c:c + w]
            if (a != 0).mean() < 0.98 or (b != 0).mean() < 0.98:
                continue
            P = np.abs(np.fft.fft2(a * np.conj(b) * win, (2 * h, 2 * w))) ** 2
            i = np.unravel_index(P.argmax(), P.shape)
            q = float(P.max() / np.median(P))
            fa, fr = [(i[j] + n // 2) % n - n // 2 for j, n in enumerate(P.shape)]
            sub = []
            for j, n in enumerate(P.shape):  # parabola through the peak and its two neighbours
                lo, hi = [list(i) for _ in range(2)]
                lo[j], hi[j] = (i[j] - 1) % n, (i[j] + 1) % n
                y0, y1, y2 = np.log(P[tuple(lo)] + 1e-30), np.log(P[i] + 1e-30), np.log(P[tuple(hi)] + 1e-30)
                sub.append(0.5 * (y0 - y2) / (y0 - 2 * y1 + y2 + 1e-30))
            pts.append((r + h / 2, c + w / 2, (fa + sub[0]) / (2 * h), (fr + sub[1]) / (2 * w), q))
    return np.array(pts)


def fringe_model(shape, log):
    """Phase surface whose gradient fits the strongest fringe-frequency samples."""
    p = fringe_samples(log)
    good = p[:, 4] >= PEAK_MIN
    y, x = (p[:, 0] - shape[0] / 2) / (shape[0] / 2), (p[:, 1] - shape[1] / 2) / (shape[1] / 2)
    terms = [(a, b) for a in range(ORDER + 1) for b in range(ORDER + 1 - a)]  # x**a * y**b

    def grad(x, y):  # d/dcolumn and d/drow of each term, per pixel
        dx = np.stack([a * x ** max(a - 1, 0) * y ** b if a else 0 * x for a, b in terms], -1) / (shape[1] / 2)
        dy = np.stack([b * x ** a * y ** max(b - 1, 0) if b else 0 * x for a, b in terms], -1) / (shape[0] / 2)
        return dx, dy
    dx, dy = grad(x, y)
    A, t = np.concatenate([dy, dx]), np.concatenate([p[:, 2], p[:, 3]]) * 2 * np.pi  # rows first, then columns
    keep = np.tile(good, 2)
    coef = np.zeros(len(terms))
    for _ in range(6):
        coef = np.linalg.lstsq(A[keep][:, 1:], t[keep], rcond=None)[0]
        coef = np.concatenate([[0.0], coef])
        res = t - A @ coef
        sd = 1.4826 * np.median(np.abs(res[keep]))
        new = np.tile(good, 2) & (np.abs(res) <= 3 * max(sd, 1e-4))
        if (new == keep).all():
            break
        keep = new
    n = len(p)
    out = {"fringe_patches": n, "fringe_patches_strong": int(good.sum()), "fringe_patches_used": int(keep[:n].sum()),
           "fringe_range_cycles_per_px": [round(float(np.median(p[good, 3])), 4),
                                           round(float(p[good, 3].std()), 4)],
           "fringe_residual_rms_cycles_per_px": round(float(np.sqrt(np.mean((res[keep] / 2 / np.pi) ** 2))), 4)}
    log(out)

    def phase(r, c):
        yy, xx = (np.asarray(r, "f8") - shape[0] / 2) / (shape[0] / 2), (np.asarray(c, "f8") - shape[1] / 2) / (shape[1] / 2)
        return sum(cf * xx ** a * yy ** b for cf, (a, b) in zip(coef, terms))
    return phase, out, p


def coherence(shape, phase, log):
    """Coherence and mean ERS-1 intensity per LOOKS block, whole frame."""
    d1 = rasterio.open(E1)
    reg = np.load(REG + ".npy", mmap_mode="r")
    H, W = shape
    la, lr = LOOKS
    nb, nc = H // la, W // lr
    coh, amp, ok = np.zeros((nb, nc), "f4"), np.zeros((nb, nc), "f4"), np.zeros((nb, nc), bool)
    step = (STRIP // la) * la
    for r0 in range(0, nb * la, step):
        r1 = min(r0 + step, nb * la)
        s1 = d1.read(1, window=((r0, r1), (0, nc * lr))).astype("c8")
        s2 = np.asarray(reg[r0:r1, :nc * lr])
        r = np.arange(r0, r1)[:, None] + np.zeros((1, nc * lr))
        c = np.arange(nc * lr)[None, :] + np.zeros((r1 - r0, 1))
        x = s1 * np.conj(s2) * np.exp(-1j * phase(r, c)).astype("c8")
        blk = lambda z: z.reshape((r1 - r0) // la, la, nc, lr).sum((1, 3))
        i1, i2 = blk(np.abs(s1) ** 2), blk(np.abs(s2) ** 2)
        full = blk((np.abs(s1) > 0) & (np.abs(s2) > 0)) == la * lr
        g = np.abs(blk(x)) / np.sqrt(np.maximum(i1 * i2, 1e-12))
        a, b = r0 // la, r1 // la
        coh[a:b], amp[a:b], ok[a:b] = np.where(full, g, 0), i1 / (la * lr), full
    return coh, amp, ok


# ---------------------------------------------------------------- 3. onto the ground

A_WGS, E2_WGS = 6378137.0, 6.69437999014e-3
EGM = "https://cdn.proj.org/us_nga_egm08_25.tif"  # EGM2008 undulation, read by window


def ecef(lon, lat, h=0.0):
    lo, la = np.radians(lon), np.radians(lat)
    n = A_WGS / np.sqrt(1 - E2_WGS * np.sin(la) ** 2)
    return np.stack([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo),
                     (n * (1 - E2_WGS) + h) * np.sin(la)], -1)


def orbit(tags):
    """Sensor position and velocity at the line times, as polynomials through the 5 state vectors."""
    k = "RECORDS:MAIN_PROCESSING_PARAMS_ADS_ORBIT_STATE_VECTORS.{}.{}_1"
    t, p, v = [], [], []
    for i in range(1, 6):
        d, s, u = (int(x) for x in tags[k.format(i, "STATE_VECT_TIME")].split(","))
        t.append(s + u / 1e6)
        p.append([int(tags[k.format(i, f"{a}_POS")]) / 100 for a in "XYZ"])
        v.append([int(tags[k.format(i, f"{a}_VEL")]) / 1e5 for a in "XYZ"])
    t, p = np.array(t), np.array(p)
    fit = [np.polyfit(t - t[2], p[:, j], 4) for j in range(3)]
    pos = lambda tt: np.stack([np.polyval(f, tt - t[2]) for f in fit], -1)
    vel = lambda tt: np.stack([np.polyval(np.polyder(f), tt - t[2]) for f in fit], -1)
    return pos, vel


def egm_undulation(lon, lat):
    with rasterio.open(EGM) as d:
        return np.array([v[0] for v in d.sample(list(zip(np.ravel(lon), np.ravel(lat))))]).reshape(np.shape(lon))


def look_geometry():
    """Per control point: pixel, ground lon/lat at zero height, horizontal unit vector toward the
    satellite track (east, north) and cot(incidence)."""
    with rasterio.open(E1) as d:
        g = d.gcps[0]
        tags = {f"{n}:{a}": b for n in d.tag_namespaces() for a, b in d.tags(ns=n).items()}
    pos, vel = orbit(tags)
    row, col = np.array([q.row for q in g]), np.array([q.col for q in g])
    lon, lat = np.array([q.x for q in g]), np.array([q.y for q in g])
    t = UTC_FIRST + row * LINE_DT
    P, V = pos(t), vel(t)
    G = ecef(lon, lat)
    los = G - P  # satellite to ground
    la, lo = np.radians(lat), np.radians(lon)
    up = np.stack([np.cos(la) * np.cos(lo), np.cos(la) * np.sin(lo), np.sin(la)], -1)
    east = np.stack([-np.sin(lo), np.cos(lo), 0 * lo], -1)
    north = np.cross(up, east)
    down = -(los * up).sum(-1)
    hor = los + down[:, None] * up
    hn = np.linalg.norm(hor, axis=-1)
    toward = -hor / hn[:, None]  # horizontal, toward the satellite track
    U = np.stack([(toward * east).sum(-1), (toward * north).sum(-1)], -1)
    inc = np.degrees(np.arctan2(hn, down))
    doppler = (los * V).sum(-1) / np.linalg.norm(los, axis=-1) / np.linalg.norm(V, axis=-1)
    return dict(row=row, col=col, lon=lon, lat=lat, U=U, cot=down / hn, inc=inc,
                range_m=np.linalg.norm(los, axis=-1), cos_squint=doppler)


LEVEL_1996 = -26.17  # m above EGM2008, data/level.csv, summer 1996 (May is a decimetre or so lower)
LON_LAT = (48.0, 38.4, 49.6, 39.85)  # box round the ERS-1 control points
DEG_M = 111320.0


class Geometry:
    """Ground (lon, lat, ellipsoid height) -> ERS-1 (row, column), from the control points."""

    def __init__(self):
        self.g = look_geometry()
        g = self.g
        self.lon0, self.lat0 = g["lon"].mean(), g["lat"].mean()
        self.shape = (29648, 4991)
        A = design(g["row"], g["col"], self.shape, 2)
        self.field = {k: np.linalg.lstsq(A, v, rcond=None)[0]
                      for k, v in (("ue", g["U"][:, 0]), ("un", g["U"][:, 1]), ("cot", g["cot"]))}
        B = self.ll_design(g["lon"], g["lat"])
        self.inv = [np.linalg.lstsq(B, g[k], rcond=None)[0] for k in ("row", "col")]
        res = [B @ self.inv[0] - g["row"], B @ self.inv[1] - g["col"]]
        self.fit_rms_px = [float(np.sqrt(np.mean(x ** 2))) for x in res]

    def ll_design(self, lon, lat, order=4):
        x, y = (np.asarray(lon) - self.lon0) / 0.7, (np.asarray(lat) - self.lat0) / 0.65
        return np.stack([x ** p * y ** q for p in range(order + 1) for q in range(order + 1 - p)], -1)

    def pixel(self, lon, lat, h):
        """Row and column of a point at height h (m, ellipsoid): same range and Doppler as the control
        point at zero height that lies h / tan(incidence) farther from the satellite track."""
        lon0, lat0 = lon, lat
        for _ in range(3):
            B = self.ll_design(lon0, lat0)
            r, c = B @ self.inv[0], B @ self.inv[1]
            A = design(r, c, self.shape, 2)
            s = h * (A @ self.field["cot"])
            lon0 = lon + s * (A @ self.field["ue"]) / (DEG_M * np.cos(np.radians(lat)))
            lat0 = lat + s * (A @ self.field["un"]) / DEG_M
        B = self.ll_design(lon0, lat0)
        return B @ self.inv[0], B @ self.inv[1]


def ground_window():
    """The part of the whole.py grid (60 m, equal-area) the frame covers: rows, columns, transform."""
    from rasterio.transform import from_origin
    from rasterio.warp import transform_bounds
    from caspian.whole.whole import CRS_EA, LEFT, RES, TOP
    l, b, r, t = transform_bounds("EPSG:4326", CRS_EA, *LON_LAT, densify_pts=101)
    r0, r1 = int((TOP - t) // RES), int((TOP - b) // RES) + 1
    c0, c1 = int((l - LEFT) // RES), int((r - LEFT) // RES) + 1
    return (r0, r1, c0, c1), from_origin(LEFT + c0 * RES, TOP - r0 * RES, RES, RES)


def read_dem(win, transform):
    """Copernicus DEM (EGM2008 heights; the 90 m one, the 30 m is withheld for Azerbaijan) on the 60 m window, NaN where none."""
    import planetary_computer
    from pystac_client import Client
    from rasterio.enums import Resampling
    from rasterio.vrt import WarpedVRT
    from caspian.whole.whole import CRS_EA
    r0, r1, c0, c1 = win
    cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    out = np.full((r1 - r0, c1 - c0), np.nan, "f4")
    for item in cat.search(collections=["cop-dem-glo-90"], bbox=LON_LAT).items():
        with rasterio.open(planetary_computer.sign(item.assets["data"].href)) as src, WarpedVRT(
                src, crs=CRS_EA, transform=transform, width=c1 - c0, height=r1 - r0,
                resampling=Resampling.average, nodata=-32767) as vrt:
            a = vrt.read(1).astype("f4")
        fresh = np.isnan(out) & (a != -32767) & np.isfinite(a)
        out[fresh] = a[fresh]
    return out


def ground_coherence(coh, amp, ok, log):
    """Coherence, mean intensity and covered-flag on the ground window, at 60 m."""
    from rasterio.warp import transform
    from caspian.whole.whole import CRS_EA, LEFT, RES, TOP
    win, tr = ground_window()
    r0, r1, c0, c1 = win
    xs = LEFT + (np.arange(c0, c1) + 0.5) * RES
    ys = TOP - (np.arange(r0, r1) + 0.5) * RES
    X, Y = np.meshgrid(xs, ys)
    lon, lat = transform(CRS_EA, "EPSG:4326", X.ravel(), Y.ravel())
    lon, lat = np.array(lon).reshape(X.shape), np.array(lat).reshape(X.shape)
    with rasterio.open(EGM) as d:
        ra, ca = d.index(LON_LAT[0] - 0.2, LON_LAT[3] + 0.2)
        rb, cb = d.index(LON_LAT[2] + 0.2, LON_LAT[1] - 0.2)
        grid = d.read(1, window=((ra, rb + 1), (ca, cb + 1)))
        fc, fr = ~d.transform * (lon.ravel(), lat.ravel())
    N = ndimage.map_coordinates(grid, [fr - 0.5 - ra, fc - 0.5 - ca], order=1).reshape(lon.shape).astype("f4")
    dem = read_dem(win, tr)
    ortho = np.maximum(np.nan_to_num(dem, nan=-99.0), LEVEL_1996).astype("f4")  # water sits at the 1996 level
    G = Geometry()
    log({"geometry_fit_rms_px_row_col": [round(x, 3) for x in G.fit_rms_px],
         "undulation_m_min_max": [round(float(N.min()), 1), round(float(N.max()), 1)],
         "dem_covered_frac": round(float(np.isfinite(dem).mean()), 3)})
    out = {}
    for name, height in (("sea", np.full_like(N, LEVEL_1996) + N), ("dem", ortho + N)):
        row, col = G.pixel(lon, lat, height)
        bi, bj = np.floor(row / LOOKS[0]).astype(int), np.floor(col / LOOKS[1]).astype(int)
        inside = (bi >= 0) & (bi < coh.shape[0]) & (bj >= 0) & (bj < coh.shape[1])
        bi, bj = np.clip(bi, 0, coh.shape[0] - 1), np.clip(bj, 0, coh.shape[1] - 1)
        covered = inside & ok[bi, bj]
        out[name] = dict(coh=np.where(covered, coh[bi, bj], np.nan).astype("f4"),
                         amp=np.where(covered, amp[bi, bj], np.nan).astype("f4"))
    return win, tr, out, ortho, N


# ---------------------------------------------------------------- 4. sea from coherence, checks without Landsat

BAND_KM = 5  # Otsu is read from cells this close to the 1996 yearly-mask shore
HOLE_PX = 50  # land holes up to this size inside the sea are filled
WORLDCOVER = "out/whole/worldcover_2021.npy"
WC_NAMES = {10: "trees", 20: "shrub", 30: "grass", 40: "crops", 50: "built", 60: "bare/sparse", 80: "water", 90: "herbaceous wetland"}


def yearly_sea(win, tr):
    """The 1996 yearly-mask open sea (1995 where 1996 was not seen) and its seen mask, on the window."""
    from rasterio.warp import Resampling, reproject
    from caspian.maps.series import CRS_UTM, TRANSFORM, load, sea
    from caspian.whole.whole import CRS_EA
    w96, s96, _ = load(1996)
    w95, _, _ = load(1995)
    sea96 = sea(np.where(s96, w96, w95))
    out = np.zeros((win[1] - win[0], win[3] - win[2]), "u1")
    reproject(sea96.astype("u1"), out, src_transform=TRANSFORM, src_crs=CRS_UTM, dst_transform=tr, dst_crs=CRS_EA,
              resampling=Resampling.nearest)
    return out.astype(bool)


def otsu(values, bins=128):
    h, e = np.histogram(values, bins=bins, range=(0, 1))
    p = h / h.sum()
    w0, m = np.cumsum(p), np.cumsum(p * (e[:-1] + e[1:]) / 2)
    var = (m[-1] * w0 - m) ** 2 / np.maximum(w0 * (1 - w0), 1e-12)
    return float(e[1:][var.argmax()])


def radar_sea(coh, thr):
    """Largest 4-connected area below the threshold, small land holes closed. Not-covered cells are land."""
    water = np.nan_to_num(coh, nan=1.0) < thr
    lab, n = ndimage.label(water)
    sea = lab == (np.bincount(lab.ravel())[1:].argmax() + 1)
    holes, nh = ndimage.label(~sea)
    size = np.bincount(holes.ravel())
    small = np.isin(holes, [i for i in range(1, nh + 1) if size[i] <= HOLE_PX])
    return sea | small


def stage1_checks(win, tr, coh, covered):
    """Coherence over open sea and over dry land, and the threshold. No Landsat of 17 May is read."""
    ys = yearly_sea(win, tr)
    d_in = ndimage.distance_transform_edt(ys)
    d_out = ndimage.distance_transform_edt(~ys)
    band = (d_in <= BAND_KM * 1000 / 60) | (d_out <= BAND_KM * 1000 / 60)
    thr = otsu(coh[band & covered])
    out = {"otsu_threshold": round(thr, 3), "otsu_cells": int((band & covered).sum())}
    deep = ys & (d_in > 5000 / 60) & covered
    out["open_sea_median_coherence"] = round(float(np.median(coh[deep])), 3)
    out["open_sea_cells"] = int(deep.sum())
    out["open_sea_p95_coherence"] = round(float(np.percentile(coh[deep], 95)), 3)
    inland = ~ys & (d_out > 3000 / 60) & covered
    out["inland_median_coherence"] = round(float(np.median(coh[inland])), 3)
    if os.path.exists(WORLDCOVER):
        wc = np.load(WORLDCOVER, mmap_mode="r")[win[0]:win[1], win[2]:win[3]]
        out["inland_median_coherence_by_worldcover_2021"] = {
            WC_NAMES.get(k, str(k)): {"median": round(float(np.median(coh[inland & (wc == k)])), 3),
                                      "cells": int((inland & (wc == k)).sum())}
            for k in np.unique(wc[inland]) if (inland & (wc == k)).sum() > 2000}
    return out, thr, ys


# ---------------------------------------------------------------- 5. Landsat of 17 May 1996 and the comparison

LANDSAT_DATE = "1996-05-17"
BOXES = {"kura": (49.10, 39.10, 49.70, 39.60), "gizil": (48.80, 38.85, 49.40, 39.15)}  # frames.REGIONS
SCORE_KM = 2
PASS_OFFSET_M, PASS_MEDIAN_M = 60, 60
# inland position rule: tiles of 133 px (8 km), shifts searched to +-8 px, on band-passed fields
TILE, SEARCH, TILE_MIN_PX, TILE_MIN_NCC, MIN_TILES, MAX_SPREAD_PX = 133, 8, 3000, 0.20, 10, 1.0
INLAND_KM, INLAND_MAX_M = 3, 150  # features this far from the shore, on ground below this height


def landsat_water(win):
    """Water, seen and MNDWI of the 17 May 1996 scenes on the window; the rule of whole.scene."""
    from pystac_client import Client
    from caspian.maps.series import BRIGHT, QA_BAD
    from caspian.whole.whole import read
    cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
    items = [i for i in cat.search(collections=["landsat-c2-l2"], bbox=LON_LAT, datetime=LANDSAT_DATE).items()
             if "swir16" in i.assets and "green" in i.assets]
    shape = (win[1] - win[0], win[3] - win[2])
    w, c = np.zeros(shape, "u1"), np.zeros(shape, "u1")
    msum, mn = np.zeros(shape, "f4"), np.zeros(shape, "u1")
    for item in items:
        qa, g, s = (read(item.assets[b].href, win) for b in ("qa_pixel", "green", "swir16"))
        clear = (qa != 0) & ((qa & QA_BAD) == 0) & (g > 0) & (s > 0)
        g, s = g.astype("f4") * 2.75e-5 - 0.2, s.astype("f4") * 2.75e-5 - 0.2
        flag = clear & ((qa & 128) != 0)
        mndwi = (g - s) / np.maximum(g + s, 1e-6)
        index = clear & (mndwi > 0)
        cloud = index & (g >= BRIGHT)
        clear, index, flag = clear & ~cloud, index & ~cloud, flag & ~cloud
        w += (index | flag)
        c += clear
        msum += np.where(clear, np.clip(mndwi, -1, 1), 0)
        mn += clear
    water = w * 2 > c  # the vote of whole_area.vote
    mndwi = np.where(mn > 0, msum / np.maximum(mn, 1), np.nan)
    return water, c > 0, mndwi.astype("f4"), [i.id for i in items]


def open_sea(water):
    lab, _ = ndimage.label(water)
    return lab == np.bincount(lab.ravel())[1:].argmax() + 1


def bandpass(a, valid):
    f = np.where(valid, a, 0.0)
    w = ndimage.gaussian_filter(valid.astype("f4"), 8)
    lo = ndimage.gaussian_filter(f, 8) / np.maximum(w, 1e-3)
    return np.where(valid, ndimage.gaussian_filter(np.where(valid, a - lo, 0.0), 1.5), 0.0)


def tile_shift(L, R, V, r, c):
    """Shift (rows, columns) to apply to R to match L in one tile, best normalised correlation."""
    s = SEARCH
    core = (slice(r, r + TILE), slice(c, c + TILE))
    if r < s or c < s or r + TILE + s > L.shape[0] or c + TILE + s > L.shape[1]:
        return None
    v = V[core]
    if v.sum() < TILE_MIN_PX:
        return None
    l = L[core] * v
    ncc = np.full((2 * s + 1, 2 * s + 1), -1.0)
    for i in range(-s, s + 1):
        for j in range(-s, s + 1):
            rr = R[r - i:r - i + TILE, c - j:c - j + TILE] * v  # R(y - k) for shift k = (i, j)
            d = np.sqrt((l ** 2).sum() * (rr ** 2).sum())
            ncc[i + s, j + s] = (l * rr).sum() / d if d > 0 else -1
    i, j = np.unravel_index(ncc.argmax(), ncc.shape)
    if i in (0, 2 * s) or j in (0, 2 * s):
        return None
    sub = []
    for a, b, k in ((ncc[i - 1, j], ncc[i + 1, j], i), (ncc[i, j - 1], ncc[i, j + 1], j)):
        y0, y1, y2 = a, ncc[i, j], b
        sub.append(0.5 * (y0 - y2) / (y0 - 2 * y1 + y2) if y0 - 2 * y1 + y2 < 0 else 0.0)
    return (i - s + sub[0], j - s + sub[1], float(ncc.max()))


def shift_rule(coh, covered, mndwi, seen, ys, ortho):
    """Constant radar-to-Landsat shift from inland features only; reliable or not by the written rule."""
    d_out = ndimage.distance_transform_edt(~ys)
    inland = (~ys) & (d_out > INLAND_KM * 1000 / 60) & (ortho < INLAND_MAX_M)
    V = inland & covered & seen & np.isfinite(mndwi)
    L = bandpass(np.clip(np.nan_to_num(mndwi), -0.6, 0.6), V)
    R = bandpass(-np.nan_to_num(coh), V)
    tiles = []
    for r in range(0, V.shape[0] - TILE, TILE):
        for c in range(0, V.shape[1] - TILE, TILE):
            t = tile_shift(L, R, V, r, c)
            if t is not None:
                tiles.append(t)
    t = np.array(tiles).reshape(-1, 3)
    good = t[:, 2] >= TILE_MIN_NCC
    out = {"tiles_with_enough_inland_pixels": int(len(t)), "tiles_matched": int(good.sum()),
           "inland_cells": int(V.sum())}
    if good.sum():
        dy, dx = np.median(t[good, 0]), np.median(t[good, 1])
        spread = [float(1.4826 * np.median(np.abs(t[good, k] - m))) for k, m in ((0, dy), (1, dx))]
        out.update(shift_rows_px=round(float(dy), 2), shift_cols_px=round(float(dx), 2),
                   spread_rows_px=round(spread[0], 2), spread_cols_px=round(spread[1], 2),
                   median_peak_ncc=round(float(np.median(t[good, 2])), 3))
        out["reliable"] = bool(good.sum() >= MIN_TILES and max(spread) <= MAX_SPREAD_PX)
        out["shift_m_east_north"] = [round(float(dx) * 60, 1), round(-float(dy) * 60, 1)]
    else:
        out["reliable"] = False
    return out


def planted_inland_test(coh, covered, ys, ortho):
    """The shift code on the radar's own field standing in for Landsat, moved by a known (3, -2) pixels."""
    rng = np.random.default_rng(1)
    c = np.where(covered, coh, 1.0)
    fake = 1 - 2 * ndimage.shift(c, (3, -2), order=1, mode="nearest") + rng.normal(0, 0.15, c.shape)
    out = shift_rule(coh, covered, fake.astype("f4"), np.ones(c.shape, bool), ys, ortho)
    return {k: out.get(k) for k in ("shift_rows_px", "shift_cols_px", "tiles_matched", "reliable")}


def edges(sea, valid):
    e = sea & ~ndimage.binary_erosion(sea, border_value=1)  # the frame edge is not a shoreline
    return e & ~ndimage.binary_dilation(~valid, iterations=2)  # nor is the rim of what is not seen by both


def score(radar, ls, valid, keep):
    """Pass-mark numbers for radar open sea against Landsat open sea inside 2 km of the Landsat edge."""
    from caspian.checks.validate import compare
    reach = SCORE_KM * 1000 / 60
    band = (ls & (ndimage.distance_transform_edt(ls) <= reach)) | (~ls & (ndimage.distance_transform_edt(~ls) <= reach))
    el, er = edges(ls, valid) & keep, edges(radar, valid)
    row = compare(radar, ls, valid, band & keep, el, {})
    d = ndimage.distance_transform_edt(~er)[el] * 60 if er.any() else np.array([np.nan])
    row.update(median_edge_distance_m=round(float(np.median(d)), 1), p90_edge_distance_m=round(float(np.percentile(d, 90)), 1),
               mean_edge_distance_m=round(float(d.mean()), 1), landsat_edge_pixels=int(el.sum()))
    row["pass_offset"] = row["offset_m"] is not None and abs(row["offset_m"]) <= PASS_OFFSET_M
    row["pass_median"] = row["median_edge_distance_m"] <= PASS_MEDIAN_M
    row["pass"] = bool(row["pass_offset"] and row["pass_median"])
    return row


def planted_shift_test():
    """The metric code on a straight coast: radar sea moved 3 pixels (180 m) seaward must read +180 m."""
    ls = np.zeros((400, 400), bool)
    ls[:, :200] = True
    radar = np.zeros_like(ls)
    radar[:, :203] = True
    valid = np.ones_like(ls)
    valid[:, :5] = valid[:, -5:] = valid[:3] = valid[-3:] = False
    r = score(radar, ls, valid, np.ones_like(ls))
    return {"offset_m": r["offset_m"], "median_edge_distance_m": r["median_edge_distance_m"]}


# ---------------------------------------------------------------- stages

STAGE1_JSON = "research/2026-12-17/radar_stage1.json"
GROUND = f"{OUT}/ground.npz"
RESULT_JSON = "research/2026-12-17/radar_coherence.json"
QUICKLOOK = f"{OUT}/coherence_shorelines.png"


def stage_radar():
    t0 = time.time()
    log = lambda d: print(json.dumps(d), flush=True)
    coef, shape, co = coregister(log)
    if not os.path.exists(REG + ".npy"):
        resample(coef, shape, log)
    phase, fr, _ = fringe_model(shape, log)
    coh, amp, ok = coherence(shape, phase, log)
    win, tr, out, ortho, N = ground_coherence(coh, amp, ok, log)
    c = out["dem"]["coh"]
    covered = np.isfinite(c)
    checks, thr, ys = stage1_checks(win, tr, np.nan_to_num(c), covered)
    np.savez_compressed(GROUND, win=np.array(win), coh=c, amp=out["dem"]["amp"], coh_sea_plane=out["sea"]["coh"],
                        ortho=ortho, undulation=N, thr=thr)
    np.savez_compressed(f"{OUT}/coh_blocks.npz", coh=coh, amp=amp, ok=ok)
    res = {"coregistration": co, "fringe": fr, "checks": checks, "planted_shift_test": planted_shift_test(),
           "planted_inland_test_expect_3_-2": planted_inland_test(c, covered, ys, ortho),
           "minutes": round((time.time() - t0) / 60, 1)}
    json.dump(res, open(STAGE1_JSON, "w"), indent=1)
    print(json.dumps(res, indent=1))


def stage_compare():
    from caspian.whole.whole_check import in_box
    z = np.load(GROUND)
    win, coh, thr, ortho = tuple(int(x) for x in z["win"]), z["coh"], float(z["thr"]), z["ortho"]
    covered = np.isfinite(coh)
    _, tr = ground_window()
    ys = yearly_sea(win, tr)
    water, seen, mndwi, ids = landsat_water(win)
    ls = open_sea(water)
    shift = shift_rule(coh, covered, mndwi, seen, ys, ortho)
    print(json.dumps(shift), flush=True)
    keeps = {"frame": np.ones(ls.shape, bool), **{k: in_box(b, win) for k, b in BOXES.items()}}
    res = {"landsat_scenes": ids, "threshold": thr, "inland_shift": shift, "pass_mark_m": [PASS_OFFSET_M, PASS_MEDIAN_M],
           "absheron": "not covered: the frame ends near 39.78 N", "variants": {}}
    fields = {}
    dy, dx = (shift.get("shift_rows_px", 0.0), shift.get("shift_cols_px", 0.0))
    for name, (a, b) in (("without_shift", (0.0, 0.0)), ("with_shift", (dy, dx))):
        f = ndimage.shift(np.where(covered, coh, 1.0), (a, b), order=1, mode="constant", cval=1.0)
        cv = ndimage.shift(covered.astype("f4"), (a, b), order=1, mode="constant", cval=0.0) > 0.99
        radar = radar_sea(np.where(cv, f, np.nan), thr)
        valid = seen & cv
        fields[name] = (f, cv, radar)
        res["variants"][name] = {k: score(radar, ls, valid, keep) for k, keep in keeps.items()}
    judged = "with_shift" if shift["reliable"] else "without_shift"
    res["judged_variant"] = judged
    res["verdict"] = "PASS" if res["variants"][judged]["frame"]["pass"] else "FAIL"
    res["landsat_open_sea_km2_in_window"] = round(float(ls.sum()) * 0.0036, 1)
    json.dump(res, open(RESULT_JSON, "w"), indent=1)
    print(json.dumps(res, indent=1))
    f, cv, radar = fields[judged]
    valid = seen & cv
    el, er = edges(ls, valid), edges(radar, valid)
    g = (np.clip(np.where(cv, f, 0) / 0.9, 0, 1) * 255).astype("u1")
    rgb = np.stack([g, g, g])
    for m, col in ((ndimage.binary_dilation(el), (230, 40, 40)), (ndimage.binary_dilation(er), (40, 220, 230))):
        for k in range(3):
            rgb[k][m] = col[k]
    with rasterio.open(QUICKLOOK, "w", driver="PNG", width=rgb.shape[2], height=rgb.shape[1], count=3, dtype="uint8") as d:
        d.write(rgb)


if __name__ == "__main__":
    {"radar": stage_radar, "compare": stage_compare}[sys.argv[1]]()
