"""s2_method.mp4 and s3_network.mp4: the method stills (film/look/method.py) as moving shots.
One camera per segment, every data layer drawn through it from real arrays: the 25 Jun 1995 scene's score, the
three 166033 scenes, the stored 1995 mask, a breadth-first distance from one sea pixel, the network logits.

  nice -n 19 out/film/.venv/bin/python film/look/method_motion.py [--preview] [s2] [s3]

Needs the caches of method_fetch.py and method_net.py. Output: out/film/v2/seg/."""
import multiprocessing as mp
import os
import subprocess
import sys

import numpy as np
from PIL import Image
from scipy import ndimage
from skimage import measure

import common as c
import method as m
import render as r

FPS, WORKERS = 30, 2
IO, OUT_EASE = (0.65, 0, 0.35, 1), (0.16, 1, 0.3, 1)
SEG = f"{c.OUT}/v2/seg"
SEED = (270, 540)
D_END = 560                                    # the fill front leaves the view by here


def ease(u, p=IO):
    return r.ease(u, *p)


def seg(t, a, b):
    return min(max((t - a) / (b - a), 0.0), 1.0)


def sm(u):
    return u * u * (3 - 2 * u)


def fade(t, tin, tout=1e9, f=0.8, fo=0.6):
    return sm(seg(t, tin, tin + f)) * (1 - sm(seg(t, tout, tout + fo)))


def polys60(mask, min_perimeter):
    """Outline polylines of a 60 m mask in 60 m coordinates (pixel edges at integer + 0.5 centres)."""
    out = []
    for p in measure.find_contours(np.pad(mask.astype("f4"), 1), 0.5):
        pts = np.stack([p[:, 1] - 0.5, p[:, 0] - 0.5], 1).astype("f4")
        if len(pts) >= 4 and np.hypot(*np.diff(pts, axis=0).T).sum() >= min_perimeter:
            out.append(pts)
    return out


def ring_alpha(sx, sy, rad, width=3.0):
    a = np.zeros((r.FH, r.FW), "f4")
    x0, x1 = int(max(sx - rad - 6, 0)), int(min(sx + rad + 6, r.FW))
    y0, y1 = int(max(sy - rad - 6, 0)), int(min(sy + rad + 6, r.FH))
    if x1 <= x0 or y1 <= y0:
        return a
    yy, xx = np.mgrid[y0:y1, x0:x1]
    d = np.hypot(xx + 0.5 - sx, yy + 0.5 - sy)
    a[y0:y1, x0:x1] = np.clip(width / 2 + 0.5 - np.abs(d - rad), 0, 1)
    return a


class Ctx:
    def __init__(self):
        self.p30 = m.plate30()
        self.p60 = m.plate60().astype("f4") / 255
        self.sb = m.step_back()
        sc = m.scene(m.SCENES[0][0])
        self.score_a = m.score_alpha(sc["score"], sc["clear"])
        self.scn = [m.scene(s) for s, _ in m.SCENES]
        self.vote_w = sum(s["water"].astype(int) for s in self.scn) * 2 > sum(s["clear"].astype(int) for s in self.scn)
        self.vote_polys = []
        for s in self.scn:
            lab, _ = ndimage.label(s["water"])
            sea = lab == np.bincount(lab.ravel())[1:].argmax() + 1
            near = ndimage.binary_dilation(sea, iterations=20)
            self.vote_polys.append(polys60(sea, 70.0) + polys60(~s["clear"] & near, 14.0))
        lab, _ = ndimage.label(self.vote_w)
        self.voted_poly = polys60(lab == np.bincount(lab.ravel())[1:].argmax() + 1, 70.0)
        self.ym = m.year_mask()
        self.dist = np.load(f"{c.CACHE}/method_dist.npy")
        self.all_poly = polys60(self.ym, 12.0)
        self.non_poly = polys60(self.ym & (self.dist < 0), 45.0)
        self.wet = np.load(f"{c.CACHE}/method_net_kura_{m.YEAR}.npy") > 0
        self.net_poly = polys60(self.wet, 30.0)
        self.shore = r.contours(c.sea_masks(m.KURA, "kura")[m.YEAR])
        self.txt = {}
        x, y = PIX["x"], PIX["y"]
        wl = sum(int(sc["water"][y, x]) for sc in self.scn)
        cl = sum(int(sc["clear"][y, x]) for sc in self.scn)
        assert wl * 2 > cl
        self.voteline = "WATER LOOKS %d  \u00b7  CLEAR LOOKS %d  \u00b7  2 x %d > %d  \u00b7  WATER" % (wl, cl, wl, cl)
        s0 = sc0 = m.scene(m.SCENES[0][0])
        self.scoreline = "(G - S) / (G + S)  \u00b7  %.0f%% OF PIXELS > 0" % (100 * ((s0["score"] > 0) & s0["clear"]).sum() / s0["clear"].sum())
        lab, n = ndimage.label(self.ym)
        big = np.bincount(lab.ravel())[1:].max()
        self.fillline = "LARGEST OF %s WATER PATCHES  \u00b7  %s PIXELS  \u00b7  4-CONNECTED" % (format(n, ","), format(int(big), ","))
        gr, sr, score = m.pixel_values(m.SCENES[0][0], PIX["x"], PIX["y"])
        self.formula = "G %.3f  S %.3f  (G - S) / (G + S) = +%.2f > 0  WATER" % (gr, sr, score)
        mj = m.json.load(open(f"{c.SITE}/model.json"))
        self.netline = "%s PARAMETERS  \u00b7  NETWORK %.2f  \u00b7  COLOUR RULE %.2f  \u00b7  %d" % (
            format(mj["parameters"], ","), mj["network"]["water_iou"], mj["baseline"]["water_iou"], m.YEAR)

    def text(self, kind, x, y, s):
        key = (kind, s)
        if key not in self.txt:
            self.txt[key] = r.text_layer([(kind, x, y, s)])
        return self.txt[key]

    def title(self, s):
        return self.text("title", r.MX, r.YEAR_BASE - 64, s)

    def mono(self, s):
        return self.text("mono", r.MX, r.YEAR_BASE, s)

    def base(self, box, k):
        img = r.crop(self.p30, tuple(2 * v for v in box))
        w = sm(seg(np.log(k), np.log(5.0), np.log(8.0)))          # smooth photograph until pixels are large, then flat blocks
        if w > 0:
            img = img * (1 - w) + m.crop60(self.p60, box) * w
        return img

    def lines(self, polys, box, k, width):
        return r.line_alpha(polys, box, k, width)


def sweep_front(e, soft):
    x = np.arange(r.FW, dtype="f4")[None, :]
    f = 1 - np.clip((x - (e - soft)) / soft, 0, 1)
    return f * f * (3 - 2 * f), x


# ---------------------------------------------------------------- s2
PIX = m.PIXEL
KEYS = [(0.0, (440.0, 340.0, 2.4)), (6.5, (302.0, 297.0, 24.0)), (12.5, (302.0, 297.0, 24.0)),
        (14.5, (350.0, 380.0, 5.0)), (16.8, (365.0, 330.0, 4.8)), (19.0, (365.0, 330.0, 4.8)),
        (20.2, (300.0, 505.0, 4.0))]


def cam(t):
    for (t0, a), (t1, b) in zip(KEYS, KEYS[1:]):
        if t <= t1:
            u = ease(seg(t, t0, t1))
            return a[0] + (b[0] - a[0]) * u, a[1] + (b[1] - a[1]) * u, float(np.exp(np.log(a[2]) + (np.log(b[2]) - np.log(a[2])) * u))
    return KEYS[-1][1]


def s2_frame(ctx, i, hold_t=23.0):
    t = min(i / FPS, hold_t)
    cx, cy, k = cam(t)
    box = m.box_for(cx, cy, k)
    img = ctx.base(box, k)
    sb = ctx.sb
    items = []

    # C1: ring, values
    ra = fade(t, 6.6, 12.4, 1.0)
    if ra > 0:
        sx, sy = (PIX["x"] + 0.5 - box[0]) * k, (PIX["y"] + 0.5 - box[1]) * k
        img = r.over(img, ring_alpha(sx, sy, 1.15 * k, 3.0), r.TEXT, 0.95 * ra)
    items += [(ctx.title("One pixel, 60 m wide"), fade(t, 6.9, 12.4)), (ctx.mono(ctx.formula), fade(t, 10.0, 12.4))]

    # C2: the score sweep
    env = 1 - sm(seg(t, 15.9, 16.8))
    if t >= 12.5 and env > 0:
        soft = 90
        e = (r.FW + soft) * ease(seg(t, 12.5, 15.0))
        front, x = sweep_front(e, soft)
        a = m.crop60(ctx.score_a, box) * m.SCORE["top"] * front * env * sb
        img = r.over(img, a, r.TEXT)
        edge = np.clip(1 - np.abs(x - e) / 1.5, 0, 1) * np.ones((r.FH, 1), "f4") * (e < r.FW)
        img = r.over(img, edge * sb, r.TEXT, 0.4 * env)
    items += [(ctx.title("Every pixel, a score"), fade(t, 13.0, 16.0)), (ctx.mono(ctx.scoreline), fade(t, 13.4, 16.0))]

    # C3: three scenes stack, then the voted mask
    o = 1 - sm(seg(t, 18.4, 19.0))
    for j, (T, scn) in enumerate(zip((17.3, 17.65, 18.0), ctx.scn)):
        v = sm(seg(t, T, T + 0.35)) * o
        if v <= 0:
            continue
        dx, dy = (j - 1) * m.VOTE["shift"][0], (j - 1) * m.VOTE["shift"][1]
        b = (box[0] - dx / k, box[1] - dy / k, box[2] - dx / k, box[3] - dy / k)
        img = r.over(img, m.crop60(scn["water"].astype("f4"), b) * sb, r.TEXT, m.VOTE["alpha"] * v)
        img = r.over(img, np.clip(ctx.lines(ctx.vote_polys[j], b, k, 1.4), 0, 1) * sb, r.TEXT, 0.6 * v)
    vv = sm(seg(t, 18.2, 18.9)) * (1 - sm(seg(t, 19.2, 19.9)))
    if vv > 0:
        img = r.over(img, m.crop60(ctx.vote_w.astype("f4"), box) * sb, r.TEXT, 0.34 * vv)
        img = r.over(img, ctx.lines(ctx.voted_poly, box, k, 1.6) * sb, r.TEXT, 0.7 * vv)
    dates = "  \u00b7  ".join(d for _, d in m.SCENES) + " %d" % m.YEAR
    items += [(ctx.title("The clearest scenes vote"), fade(t, 16.9, 19.1)), (ctx.mono(dates), fade(t, 17.2, 18.3, 0.4, 0.4)),
              (ctx.mono(ctx.voteline), fade(t, 18.7, 19.5, 0.4, 0.4))]

    # C4: flood fill from the sea pixel
    if t >= 19.4:
        d = D_END * ease(seg(t, 19.4, 22.0), OUT_EASE)
        dist = ctx.dist
        near = np.where(dist >= 0, d - dist, -1)
        layer = np.where((dist >= 0) & (dist <= d), 0.20 + 0.55 * np.clip(1 - near / 16.0, 0, 1) ** 2, 0).astype("f4")
        fe = sm(seg(t, 19.4, 20.0))
        img = r.over(img, m.crop60(layer, box) * sb, r.TEXT, fe)
        oe = sm(seg(t, 20.0, 21.0))
        img = r.over(img, ctx.lines(ctx.all_poly, box, k, 1.2) * sb, r.TEXT, 0.22 * oe)
        img = r.over(img, ctx.lines(ctx.non_poly, box, k, 1.6) * sb, r.TEXT, 0.6 * oe)
        sx, sy = (SEED[0] + 0.5 - box[0]) * k, (SEED[1] + 0.5 - box[1]) * k
        img = r.over(img, ring_alpha(sx, sy, 16, 3.0) * sb, r.TEXT, 0.9 * fe)
    items += [(ctx.title("The sea is the largest patch"), fade(t, 19.6)),
              (ctx.mono(ctx.fillline), fade(t, 20.0))]
    return finish(img, items, i)


def finish(img, items, i):
    img = img * (1 - r.scrim())
    for lay, a in items:
        if a > 0:
            img = r.over(img, lay, r.TEXT, a)
    return img + r.grain(np.random.default_rng(900001 + i))


# ---------------------------------------------------------------- s3
NETC = (330.0, 520.0)


ACTS = None
STAGES = [("input", "INPUT", 3), ("d1", "ENCODER 1 (D1)", 16), ("d2", "ENCODER 2 (D2)", 32), ("d3", "BOTTLENECK (D3)", 64),
          ("u2", "DECODER 1 (U2)", 32), ("u1", "DECODER 2 (U1)", 16)]


def acts():
    global ACTS
    if ACTS is None:
        z = np.load(f"{c.CACHE}/method_acts.npz")
        meta = m.json.load(open(f"{c.CACHE}/method_acts.json"))
        ACTS = ({k: z[k] for k in z.files}, meta)
    return ACTS


def up_to_window(a, rows=940, cols=878):
    """Stage grid to the 60 m window by repeating each cell (nearest), then crop the two padding columns."""
    f = rows // a.shape[0]
    return np.kron(a, np.ones((f, f), a.dtype))[:rows, :cols]


def stage_line(name, meta, key):
    mm = meta[key]
    return "%s  \u00b7  %d CHANNELS  \u00b7  %d x %d" % (name, mm["channels"], mm["rows"], mm["cols"])


def s3_frame(ctx, i, hold_t=13.5):
    t = min(i / FPS, hold_t)
    z, meta = acts()
    k = m.NET["k"] * 1.04 ** ease(seg(t, 0, 13.5))
    box = m.box_for(*NETC, k)
    img = ctx.base(box, k)
    sb = ctx.sb
    dim = 1 - 0.6 * sm(seg(t, 0, 0.6)) * (1 - sm(seg(t, 10.0, 10.6)))      # the photograph steps back to 40% during the walk
    img = img * dim
    items = []
    names = {"input": "Input", "d1": "Encoder 1", "d2": "Encoder 2", "d3": "Bottleneck", "u2": "Decoder 1", "u1": "Decoder 2"}
    for j, (key, _, _) in enumerate(STAGES):
        t0 = 1.2 * j
        v = sm(seg(t, t0, t0 + 0.3)) * (1 - sm(seg(t, t0 + 0.9, t0 + 1.2)))
        if j == len(STAGES) - 1:
            v = sm(seg(t, t0, t0 + 0.3)) * (1 - sm(seg(t, 7.2, 7.5)))
        if v > 0:
            if key != "input":
                lay = m.crop60(up_to_window(z[key]).astype("f4") / 255, box)
                img = r.over(img, lay * sb, r.TEXT, 0.9 * v)
            mm_ = meta[key]
            items += [(ctx.title(names[key]), v),
                      (ctx.mono("%d CHANNELS  \u00b7  %d x %d" % (mm_["channels"], mm_["rows"], mm_["cols"])), v)]
    prob = z["prob"][:940, :878]
    pv = sm(seg(t, 7.2, 7.5)) * (1 - sm(seg(t, 10.0, 10.4)))
    if pv > 0:
        img = r.over(img, m.crop60(prob, box) * sb, r.TEXT, 0.9 * pv)
    pt = sm(seg(t, 7.2, 7.5)) * (1 - sm(seg(t, 9.7, 10.0)))
    items += [(ctx.title("Probability of water"), pt), (ctx.mono("P = SIGMOID(OUTPUT)"), pt)]
    th = sm(seg(t, 10.0, 10.4))
    if th > 0:
        img = r.over(img, m.crop60(ctx.wet.astype("f4"), box) * sb, r.TEXT, 0.26 * th)
        img = r.over(img, ctx.lines(ctx.net_poly, box, k, 1.2) * sb, r.TEXT, 0.45 * th)
    tt = sm(seg(t, 10.0, 10.3)) * (1 - sm(seg(t, 10.7, 11.0)))
    items += [(ctx.title("Above one half: water"), tt), (ctx.mono("P > 0.5"), tt)]
    ye = sm(seg(t, 10.6, 11.4))
    if ye > 0:
        shore = r.line_alpha(ctx.shore, tuple(2 * v for v in box), k / 2, 2.4)
        img = r.over(img, shore * sb, r.YELLOW, ye)
    fin = sm(seg(t, 11.0, 11.3))
    items += [(ctx.title("Its own water map"), fin), (ctx.mono(ctx.netline), fin)]
    return finish(img, items, 50000 + i)


# ---------------------------------------------------------------- run
CTX = None


def _init():
    global CTX
    CTX = _CTX


def _work(a):
    fn, i = a
    return i, r.to8(fn(CTX, i)).tobytes()


def encode(name, fn, n):
    os.makedirs(SEG, exist_ok=True)
    out = f"{SEG}/{name}_new.mp4"
    cmd = ["/usr/local/bin/ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{r.FW}x{r.FH}",
           "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv", "-c:v", "libx264", "-preset", "medium",
           "-crf", "19", "-maxrate", "20M", "-bufsize", "40M", "-pix_fmt", "yuv420p", "-threads", "2", "-colorspace", "bt709",
           "-color_primaries", "bt709", "-color_trc", "bt709", "-an", "-movflags", "+faststart", out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with mp.get_context("fork").Pool(WORKERS, initializer=_init) as pool:
        for i, b in pool.imap(_work, [(fn, i) for i in range(n)], chunksize=2):
            p.stdin.write(b)
            if i % 60 == 0:
                print(name, i, "/", n, flush=True)
    p.stdin.close()
    p.wait()


def ensure_dist():
    path = f"{c.CACHE}/method_dist.npy"
    if not os.path.exists(path):
        ym = m.year_mask()
        assert ym[SEED[1], SEED[0]]
        np.save(path, ndimage_bfs(ym, SEED))


def ndimage_bfs(mask, seed):
    from method import bfs_distance
    return bfs_distance(mask, seed)


if __name__ == "__main__":
    ensure_dist()
    _CTX = Ctx()
    want = [a for a in sys.argv[1:] if not a.startswith("--")] or ["s2", "s3"]
    if "--preview" in sys.argv:
        os.makedirs(f"{c.CACHE}/mprev", exist_ok=True)
        for tt in (4.0, 6.4, 8.5, 11.0, 13.5, 14.2, 17.0, 17.9, 18.6, 21.0):
            Image.fromarray(r.to8(s2_frame(_CTX, int(tt * FPS)))).resize((960, 540)).save(f"{c.CACHE}/mprev/s2_{tt}.png")
        for tt in (0.9, 3.0, 8.0):
            Image.fromarray(r.to8(s3_frame(_CTX, int(tt * FPS)))).resize((960, 540)).save(f"{c.CACHE}/mprev/s3_{tt}.png")
    else:
        if "s2" in want:
            encode("s2_method", s2_frame, 24 * FPS)
        if "s3" in want:
            encode("s3_network", s3_frame, int(14.5 * FPS))
