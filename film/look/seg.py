"""Film v2 segments from the whole-coast plates: s1_flight95, s5_neriman, s6_flight26 (see film/shots.json).
Usage: seg.py s1|s5|s6 [--preview]   (preview writes four frames to out/film/v2/seg/preview_<id>_<k>.png)
Flights: the graded 60 m plate (the 1995 fill is baked into the 2026 plate; the 1995 line is drawn per frame),
cropped with a sub-pixel box at scale 1.0 (1 source px = 1 output px), scrim, type and fresh grain per frame."""
import json
import multiprocessing as mp
import os
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw

import common as c
import coast
import grade
import render as r
import stills

FPS = 30
SEG = f"{c.OUT}/v2/seg"
WORKERS = 2
START = (960.0, 5290.0)               # Gizil-Aghaj framing (x clamped to the plate edge), then flown north
END = coast.NORTH
TRAVEL = (3.0, 17.0)                  # s1: file seconds of the flight; s6 is shifted by -2.5 + 0.5 below
FADE_IN = 2.0


def bez(u, a=0.65, b=0.0, c_=0.35, d=1.0):
    return r.ease(u, a, b, c_, d)


def out_ease(u):
    return r.ease(u, 0.16, 1.0, 0.3, 1.0)


def sub_crop(pl, box):
    """Float 0..1 frame from a plate with a fractional box (bicubic, sub-pixel exact)."""
    x0, y0, x1, y1 = box
    X0, Y0, X1, Y1 = int(np.floor(x0)) - 2, int(np.floor(y0)) - 2, int(np.ceil(x1)) + 2, int(np.ceil(y1)) + 2
    X0, Y0, X1, Y1 = max(X0, 0), max(Y0, 0), min(X1, coast.W), min(Y1, coast.H)
    sub = np.ascontiguousarray(pl[Y0:Y1, X0:X1])
    b = (x0 - X0, y0 - Y0, x1 - X0, y1 - Y0)
    return np.asarray(Image.fromarray(sub).resize((r.FW, r.FH), Image.BICUBIC, box=b), dtype="f4") / 255


class Flight:
    SHIFT = 58                                   # year and label sit one mono line higher: the sea level line goes under the year

    def __init__(self, year, t_start, t_fade_in, label, number_at=None, dur=14.0, level="", level_at=0.0, formula=False):
        self.year, self.t0, self.dur = year, t_start, dur
        self.fade_in = t_fade_in
        self.number_at = number_at
        self.level_at, self.formula = level_at, formula
        self.pl = coast.plate(2026, fill=coast.published_fill(), tag="_pub") if year == 2026 else coast.plate(1995)
        self.line = coast.lines(1995) if year == 2026 else None
        w = r.mono_width(label) + 64 + 4 * r.SLOT
        sh = self.SHIFT
        self.ko_a = r.knockout(r.MX - 40, r.LABEL_BASE - sh - 40, r.MX + w + 60, r.YEAR_BASE + 30)
        self.txt_a = r.text_layer([("mono", r.MX, r.LABEL_BASE - sh, label), ("year", r.MX, r.YEAR_BASE - sh, str(year))])
        self.txt_l = r.text_layer([("mono", r.MX, r.YEAR_BASE, level)])
        if number_at is not None:
            lab = "SEABED UNCOVERED SINCE 1995  \u00b7  GIVE OR TAKE 150"
            f = r.ImageFont.truetype(coast.fonts.path("Manrope-600-prop"), r.BIG_PX)
            big_y = r.YEAR_BASE - 40 - 24 - 48
            self.txt_b = r.text_layer([("big", r.MX, big_y, "640 km\u00b2"), ("mono", r.MX, r.YEAR_BASE - 40, lab)])
            self.txt_f = r.text_layer([("monol", r.MX, r.YEAR_BASE, "178,888 PIXELS  \u00d7  0.0036 KM\u00b2  =  644")])
            wid = max(f.getlength("640 km\u00b2"), r.mono_width(lab), r.mono_width("178,888 PIXELS  x  0.0036 KM2  =  644"))
            self.ko_b = r.knockout(r.MX - 40, big_y - r.BIG_PX, r.MX + wid + 60, r.YEAR_BASE + 30)
            yy, xx = np.mgrid[0:r.FH, 0:r.FW].astype("f4")
            self.shade = (0.42 * np.exp(-(((xx - 330) / 520) ** 2 + ((yy - 860) / 190) ** 2)))[..., None]
        self.scrim = r.scrim()

    def box(self, t):
        u = min(max((t - self.t0) / self.dur, 0.0), 1.0)
        e = bez(u)
        cx = START[0] + (END[0] - START[0]) * e
        cy = START[1] + (END[1] - START[1]) * e
        return coast.box_at(cx, cy, 1.0)

    def compose(self, t):
        box = self.box(t)
        img = sub_crop(self.pl, box)
        f = 0.0 if self.number_at is None else out_ease(min(max(t - self.number_at, 0.0), 1.0))
        ko = self.ko_a if f == 0 else self.ko_a * (1 - f) + self.ko_b * f
        if self.line is not None:
            img = r.over(img, r.line_alpha(self.line, box, 1.0, 2.0) * ko, r.YELLOW)
        if f > 0:
            img = img * (1 - self.shade * f)
        img = img * (1 - self.scrim)
        txt = self.txt_a if f == 0 else self.txt_a * (1 - f) + self.txt_b * f
        lv = out_ease(min(max(t - self.level_at, 0.0), 1.0)) * (1 - f)
        txt = np.maximum(txt * 1.0, self.txt_l * lv) if lv > 0 else txt
        if self.formula and self.number_at is not None:
            ff = out_ease(min(max(t - self.number_at - 1.5, 0.0), 1.0))
            if ff > 0:
                txt = np.maximum(txt, self.txt_f * ff)
        img = r.over(img, txt, r.TEXT)
        if self.fade_in:
            img = img * out_ease(min(t / self.fade_in, 1.0))
        return img

    def frame(self, i):
        return self.compose(i / FPS) + r.grain(np.random.default_rng(7 * 100003 + i))


class Cold:
    """Cold open: Gizil-Aghaj through the kept years, the waterline sliding between yearly masks (signed distance blend)."""
    def __init__(self):
        from scipy import ndimage
        import hero
        self.years = [y for y in range(1995, 2027) if y not in hero.DROPPED]
        seas = c.sea_masks()
        self.seas = seas
        refs = grade.Refs(seas)
        self.P = {y: np.asarray(Image.fromarray((grade.grade(c.photo("gizil", y), seas[y], seas[1995], refs, seabed=False) * 255 + 0.5).astype("u1")))
                  for y in self.years}
        self.sd = {y: (ndimage.distance_transform_edt(seas[y]) - ndimage.distance_transform_edt(~seas[y])).astype("f4") for y in self.years}
        self.l95 = r.contours(seas[1995])
        self.box, self.s = r.camera(1.0)
        self.lab = r.text_layer([("mono", r.MX, r.LABEL_BASE, "GIZIL-AGHAJ BAY")])
        self.txt = {}
        self.ko = r.knockout(r.MX - 40, r.LABEL_BASE - 40, r.MX + 4 * r.SLOT + 60, r.YEAR_BASE + 30)
        self.scrim = r.scrim()

    def year_txt(self, y):
        if y not in self.txt:
            self.txt[y] = np.maximum(r.text_layer([("year", r.MX, r.YEAR_BASE, str(y))]), self.lab)
        return self.txt[y]

    def pos(self, t):
        u = 0.0 if t <= 1.0 else bez(min((t - 1.0) / 3.0, 1.0))
        return u * (len(self.years) - 1)

    def compose(self, t):
        p = self.pos(t)
        k = min(int(np.floor(p)), len(self.years) - 2)
        fr = p - k
        ya, yb = self.years[k], self.years[k + 1]
        sea = (self.sd[ya] * (1 - fr) + self.sd[yb] * fr) > 0
        img = r.crop(self.P[ya], self.box)
        if fr > 0:
            img = img * (1 - fr) + r.crop(self.P[yb], self.box) * fr
        m = grade.seabed_alpha(sea, self.seas[1995])
        m = np.asarray(Image.fromarray(m).resize((1, 1))) if False else m
        mf = r.crop(np.repeat((m * 255 + 0.5).astype("u1")[..., None], 3, 2), self.box)[..., 0:1]
        img = img * (1 - 0.4 * mf) + img * grade.SEABED * 0.4 * mf
        img = r.over(img, r.line_alpha(self.l95, self.box, self.s, 2.0) * self.ko, r.YELLOW)
        yr = self.years[int(round(p))]
        if p > 0.02:
            img = r.over(img, r.line_alpha(r.contours(sea), self.box, self.s, 1.25) * self.ko, r.ramp(yr), 0.55)
        img = img * (1 - self.scrim)
        img = r.over(img, self.year_txt(yr), r.TEXT)
        if t < 1.0:
            img = img * out_ease(t / 1.0)
        return img


class Opening:
    """s1: cold open (0 to 4 s), dissolve (4 to 5.5 s), then the 1995 flight (5.5 to 17 s), hold."""
    def __init__(self):
        self.cold = Cold()
        self.fl = Flight(1995, 5.5, 0.0, "AZERBAIJAN COAST", dur=11.5, level="SEA LEVEL  -25.89 M", level_at=5.5)

    def frame(self, i):
        t = i / FPS
        if t < 4.0:
            img = self.cold.compose(t)
        elif t < 5.5:
            e = bez((t - 4.0) / 1.5, 0.4, 0, 0.2, 1)
            img = self.cold.compose(4.0) * (1 - e) + self.fl.compose(t) * e
        else:
            img = self.fl.compose(t)
        return img + r.grain(np.random.default_rng(7 * 100003 + i))


class Neriman:
    def __init__(self):
        P = [p for p in json.load(open(f"{c.SITE}/places.json"))["places"] if p["name_en"] == "N\u0259rimanabad"][0]
        S = coast.seas()
        G = c.GIZIL
        ax, ay = P["x"], P["y"]
        d, t95, _, _ = coast.transect(ax, ay, S[2026], S[1995])
        t26 = t95 + P["retreat_m"] / 60
        lx, ly = ax - G["x0"], ay - G["y0"]
        self.p0 = np.array([2 * lx + 1 + 2 * d[0] * t95, 2 * ly + 1 + 2 * d[1] * t95])
        self.p1 = np.array([2 * lx + 1 + 2 * d[0] * t26, 2 * ly + 1 + 2 * d[1] * t26])
        self.n = np.array([-d[1], d[0]])
        self.pl = grade.plates([2026])[2026]
        self.l95 = r.contours(c.sea_masks()[1995])
        mid = (self.p0 + self.p1) / 2
        self.centre = (mid[0] - 120 + 0.0, mid[1] + 90)
        self.label = "N\u018fRIMANABAD"
        self.ko = r.knockout(r.MX - 40, r.LABEL_BASE - 40, r.MX + r.mono_width(self.label) + 60, r.YEAR_BASE + 30)
        self.place = r.text_layer([("mono", r.MX, r.YEAR_BASE, self.label)])
        # the bar's label sits beside the bar's middle at the final framing; layout is fixed after the push
        self.scrim = r.scrim()
        self.final_s = 1.3

    def cam(self, t):
        u = min(max(t / 6.5, 0.0), 1.0)
        s = self.final_s / 1.06 * (1 + 0.06 * bez(u, 0.4, 0, 0.2, 1))     # 1.00 to 1.06, ends on the 1.3 enlargement cap
        w, h = r.FW / s, r.FH / s
        cx, cy = self.centre
        x0 = min(max(cx - w / 2, 0), grade.W2 - w)
        y0 = min(max(cy - h / 2, 0), grade.H2 - h)
        return (x0, y0, x0 + w, y0 + h), s

    def frame(self, i):
        t = i / FPS
        box, s = self.cam(t)
        img = r.crop(self.pl, box)
        img = r.over(img, r.line_alpha(self.l95, box, s, 2.0) * self.ko, r.YELLOW)
        u = out_ease(min(max((t - 2.0) / 1.5, 0.0), 1.0))
        q0 = (self.p0 - [box[0], box[1]]) * s
        q1 = (self.p1 - [box[0], box[1]]) * s
        if u > 0:
            qe = q0 + (q1 - q0) * u
            im = Image.new("L", (r.FW * r.SS, r.FH * r.SS), 0)
            dr = ImageDraw.Draw(im)
            a, b = q0 * r.SS, qe * r.SS
            dr.line([tuple(a), tuple(b)], fill=255, width=2 * r.SS)
            for e in (a, b):
                dr.line([tuple(e - self.n * 9 * r.SS), tuple(e + self.n * 9 * r.SS)], fill=255, width=2 * r.SS)
            img = r.over(img, np.asarray(im.resize((r.FW, r.FH), Image.BOX), dtype="f4") / 255, r.TEXT)
        img = img * (1 - self.scrim)
        f = out_ease(min(max((t - 3.5) / 1.0, 0.0), 1.0))
        if f > 0:
            mid_o = (q0 + q1) / 2
            lab_xy = mid_o + self.n * 26 * np.sign(self.n[0] if abs(self.n[0]) > 0.2 else 1)
            lt = r.text_layer([("monol", float(lab_xy[0]), float(lab_xy[1]) + 8, "1.4 km")])
            img = r.over(img, np.maximum(lt, self.place), r.TEXT, f)
        return img + r.grain(np.random.default_rng(5 * 100003 + i))


SEGMENTS = {
    "s1": ("s1_flight95_new", 18.5, lambda: Opening()),
    "s5": ("s5_neriman", 7.5, lambda: Neriman()),
    "s6": ("s6_flight26_new", 19.0, lambda: Flight(2026, 0.5, 0.0, "AZERBAIJAN COAST", number_at=9.5, level="SEA LEVEL  -28.48 M",
                                                  level_at=0.5, formula=True)),
}
_obj = None


def _init(key):
    global _obj
    _obj = SEGMENTS[key][2]()


def _work(i):
    return i, r.to8(_obj.frame(i)).tobytes()


def main():
    key = sys.argv[1]
    name, secs, mk = SEGMENTS[key]
    n = int(round(secs * FPS))
    os.makedirs(SEG, exist_ok=True)
    if "--preview" in sys.argv:
        o = mk()
        idx = [int(x * FPS) for x in (0.5, 1.5, 2.5, 3.5, 4.8)] if key == "s1" else [0, int(n * 0.3), int(n * 0.6), n - 1]
        if key == "s6":
            idx = [int(x * FPS) for x in (5.0, 10.0, 12.5, 18.0)]
        for k, i in enumerate(idx):
            Image.fromarray(r.to8(o.frame(i))).save(f"{SEG}/preview_{name}_{k}.png")
        return
    cmd = ["/usr/local/bin/ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{r.FW}x{r.FH}", "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
           "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-maxrate", "20M", "-bufsize", "40M", "-pix_fmt", "yuv420p",
           "-threads", "2", "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an",
           "-movflags", "+faststart", f"{SEG}/{name}.mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with mp.get_context("fork").Pool(WORKERS, initializer=_init, initargs=(key,)) as pool:
        for i, b in pool.imap(_work, range(n), chunksize=2):
            p.stdin.write(b)
            if i % 100 == 0:
                print(name, i, "/", n, flush=True)
    p.stdin.close()
    p.wait()


if __name__ == "__main__":
    main()
