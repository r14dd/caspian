"""Stills for the method beats of film v2 (C1 to C4 and D): pixel, score, vote, fill, net.
The graded photograph of the Kura window, 1995, stays underneath and fills the frame; the data layer is drawn
on it in the type colour. Every value comes from the Landsat scenes, the stored masks or the network weights.

  nice -n 19 out/film/.venv/bin/python film/look/method.py [pixel score vote fill net]

Needs first (see the two scripts): film/look/method_fetch.py (root environment, reads three scenes) and
film/look/method_net.py (ml environment, writes the network logits). Output: out/film/v2/<name>.png."""
import json
import os
import sys

import numpy as np
from PIL import Image
from scipy import ndimage

import common as c
import grade
import render as r

YEAR = 1995
KURA = dict(x0=752, y0=4180, w=878, h=940)
H_FRAME, W_FRAME = c.H_FRAME, c.W_FRAME
QA_BAD, QA_WATER = 0b11111, 128                      # series.py: fill, dilated cloud, cirrus, cloud, shadow; USGS water flag
# path/row 166033 is the one scene footprint that covers the whole Kura window; the three clearest summer scenes
SCENES = [("LT05_L2SP_166033_19950625_02_T1", "25 JUN"), ("LT05_L2SP_166033_19950727_02_T1", "27 JUL"),
          ("LT05_L2SP_166033_19950828_02_T1", "28 AUG")]
OUT = f"{c.OUT}/v2"
MINUS = "-"                                          # JetBrains Mono's minus (U+2212) is its hyphen glyph, same drawing
RING_PX = 2.0                                        # ring line width, output px


# ---------------------------------------------------------------- data
def unpack(a, h=H_FRAME, w=W_FRAME):
    return np.unpackbits(a)[: h * w].reshape(h, w).astype(bool)


def window(a):
    return a[..., KURA["y0"]:KURA["y0"] + KURA["h"], KURA["x0"]:KURA["x0"] + KURA["w"]]


def year_mask(year=YEAR):
    """The stored yearly water vote (out/masks) for the Kura window."""
    return window(unpack(np.load(f"{c.ROOT}/out/masks/{year}.npz")["water"]))


def scene(sid):
    """One Landsat scene on the 60 m Kura grid, with series.py's rule: clear = no fill/cloud/shadow and both bands
    present; water = clear and (score > 0 or the USGS water flag)."""
    z = np.load(f"{c.CACHE}/gs_{sid}.npz")
    qa, gd, sd = z["qa"], z["green"], z["swir"]
    clear = (qa != 0) & ((qa & QA_BAD) == 0) & (gd > 0) & (sd > 0)
    g, s = gd.astype("f4") * 2.75e-5 - 0.2, sd.astype("f4") * 2.75e-5 - 0.2
    score = (g - s) / np.maximum(g + s, 1e-6)
    return dict(g=g, s=s, score=score, clear=clear, water=clear & ((score > 0) | ((qa & QA_WATER) != 0)))


# ---------------------------------------------------------------- the graded photograph
def _flat(mask60, sigma=0.8, size=None):
    return mask60.astype("f4")


def plate30():
    """Graded 30 m photograph of the Kura window (the site photo), same grade as the approved look."""
    path = f"{c.CACHE}/method_plate30_kura_{YEAR}.png"
    if not os.path.exists(path):
        seas = c.sea_masks(KURA, "kura")
        refs = grade.Refs(c.sea_masks())
        g = grade.grade(c.photo("kura", YEAR), seas[YEAR], seas[c.BASELINE], refs, seabed=False)
        Image.fromarray(r.to8(g)).save(path)
    return np.asarray(Image.open(path))


def plate60():
    """The same grade run on the 60 m picture out/rgb itself, so one pixel stays one flat block."""
    path = f"{c.CACHE}/method_plate60_kura_{YEAR}.png"
    if not os.path.exists(path):
        seas = c.sea_masks(KURA, "kura")
        refs = grade.Refs(c.sea_masks())
        rgb = np.load(f"{c.ROOT}/out/rgb/{YEAR}.npy", mmap_mode="r")
        rgb = np.ascontiguousarray(window(rgb)).transpose(1, 2, 0)
        real_up, grade.up = grade.up, _flat
        try:
            g = grade.grade(rgb, seas[YEAR], seas[c.BASELINE], refs, seabed=False)
        finally:
            grade.up = real_up
        Image.fromarray(r.to8(g)).save(path)
    return np.asarray(Image.open(path))


# ---------------------------------------------------------------- drawing
def box_for(cx, cy, k):
    """Camera box on the 60 m grid for k output px per 60 m pixel, centred on (cx, cy)."""
    w, h = r.FW / k, r.FH / k
    return (cx - w / 2, cy - h / 2, cx + w / 2, cy + h / 2)


def crop60(a, box, resample=Image.NEAREST):
    """A 60 m grid array (h, w) or (h, w, 3) to a frame, box in 60 m px; nearest keeps the pixels flat."""
    if a.ndim == 3:
        return np.stack([crop60(a[..., i], box, resample) for i in range(a.shape[2])], -1)
    im = Image.fromarray(np.ascontiguousarray(a.astype("f4")), "F")
    return np.asarray(im.resize((r.FW, r.FH), resample, box=box), dtype="f4")


def photo30(box):
    return r.crop(plate30(), tuple(2 * v for v in box))


def photo60(box):
    return crop60(plate60().astype("f4") / 255, box)


def draw_ring(cx, cy, rad, width=RING_PX):
    """Antialiased ring alpha (frame size), centre and radius in output px."""
    ss = r.SS
    im = Image.new("L", (r.FW * ss, r.FH * ss), 0)
    from PIL import ImageDraw
    d = ImageDraw.Draw(im)
    d.ellipse([(cx - rad) * ss, (cy - rad) * ss, (cx + rad) * ss, (cy + rad) * ss], outline=255, width=int(width * ss))
    return np.asarray(im.resize((r.FW, r.FH), Image.BOX), dtype="f4") / 255


def square_ring(x0, y0, size, width=RING_PX):
    """Alpha of a square outline whose outer edge is (x0, y0, x0 + size, y0 + size)."""
    a = np.zeros((r.FH, r.FW), "f4")
    x0, y0, size, w = int(round(x0)), int(round(y0)), int(round(size)), int(round(width))
    a[y0:y0 + w, x0:x0 + size] = 1
    a[y0 + size - w:y0 + size, x0:x0 + size] = 1
    a[y0:y0 + size, x0:x0 + w] = 1
    a[y0:y0 + size, x0 + size - w:x0 + size] = 1
    return a


def lines60(mask60, box, width=1.5, min_perimeter=10.0):
    """Antialiased outline alpha of a 60 m mask in frame coordinates (edges between pixels, not smoothed)."""
    polys = []
    from skimage import measure
    f = np.pad(mask60.astype("f4"), 1)
    for p in measure.find_contours(f, 0.5):
        pts = np.stack([p[:, 1] - 1 + 0.5, p[:, 0] - 1 + 0.5], 1).astype("f4")      # pixel centres to edge coords
        if len(pts) < 4 or np.hypot(*np.diff(pts, axis=0).T).sum() < min_perimeter:
            continue
        polys.append(pts)
    k = r.FW / (box[2] - box[0])
    return r.line_alpha(polys, box, k, width)


def finish(img, items, seed, ko_width=None):
    img = img * (1 - r.scrim())
    img = r.over(img, r.text_layer(items), r.TEXT)
    img = img + r.grain(np.random.default_rng(seed))
    return Image.fromarray(r.to8(img))


def step_back():
    """Layers fade out over the bottom of the frame, with the scrim, so the type sits on the photograph."""
    return 1 - np.clip(r.scrim() * 1.8, 0, 0.9)[:, :, 0]


def type_items(title, mono):
    return [("title", r.MX, r.YEAR_BASE - 24 - 40, title), ("mono", r.MX, r.YEAR_BASE, mono)]


def save(im, name):
    os.makedirs(OUT, exist_ok=True)
    im.save(f"{OUT}/{name}.png")
    print("wrote", f"{OUT}/{name}.png")


# ---------------------------------------------------------------- C1: one pixel
PIXEL = dict(x=310, y=292, centre=(302.0, 297.0), k=24)   # 25 JUN scene; stored mask and score agree (water)


def pixel_values(sid, x, y):
    """Green and SWIR1 reflectance at one pixel, and the score from the unrounded values and from the shown ones."""
    s = scene(sid)
    g, sw = float(s["g"][y, x]), float(s["s"][y, x])
    assert s["clear"][y, x] and s["score"][y, x] > 0 and year_mask()[y, x] and s["water"][y, x]
    gr, sr = round(g, 3), round(sw, 3)
    score, shown = (g - sw) / (g + sw), (gr - sr) / (gr + sr)
    assert "%+.2f" % score == "%+.2f" % shown, (score, shown)
    return gr, sr, score


def pixel():
    sid, _ = SCENES[0]
    gr, sr, score = pixel_values(sid, PIXEL["x"], PIXEL["y"])
    k = PIXEL["k"]
    box = box_for(*PIXEL["centre"], k)
    img = photo60(box)
    # the pixel's block in the frame
    px, py = (PIXEL["x"] - box[0]) * k, (PIXEL["y"] - box[1]) * k
    mono = "G %.3f  S %.3f  (G %s S) / (G + S) = +%.2f > 0  WATER" % (gr, sr, MINUS, score)
    ring = draw_ring(px + k / 2, py + k / 2, 1.15 * k, 3)
    img = r.over(img, ring, r.TEXT, 0.95)
    save(finish(img, type_items("One pixel, 60 m wide", mono), 11), "pixel")
    print(mono)


# ---------------------------------------------------------------- C2: the score, mid-sweep
SCORE = dict(centre=(390.0, 500.0), k=5.0, edge=1180, soft=90, top=0.52, gamma=1.3)


def score_alpha(sc, clear):
    """Layer opacity from the score: 0 at and below zero, brightest at +1; no view (cloud) draws nothing."""
    return np.where(clear, np.clip(sc, 0, 1) ** SCORE["gamma"], 0).astype("f4")


def score():
    sid, _ = SCENES[0]
    s = scene(sid)
    box = box_for(*SCORE["centre"], SCORE["k"])
    img = photo30(box)
    a = crop60(score_alpha(s["score"], s["clear"]), box) * SCORE["top"]
    x = np.arange(r.FW, dtype="f4")[None, :]
    e, soft = SCORE["edge"], SCORE["soft"]
    front = 1 - np.clip((x - (e - soft)) / soft, 0, 1)                 # opacity fades out over `soft` px up to the edge
    front = front * front * (3 - 2 * front)
    mono = "(G %s S) / (G + S)" % MINUS
    k_ = step_back()
    img = r.over(img, a * front * k_, r.TEXT)
    edge = np.clip(1 - np.abs(x - e) / 1.5, 0, 1) * np.ones((r.FH, 1), "f4")
    img = r.over(img, edge * k_, r.TEXT, 0.4)
    save(finish(img, type_items("Every pixel, a score", mono), 12), "score")


# ---------------------------------------------------------------- C3: three scenes of one summer
VOTE = dict(centre=(365.0, 330.0), k=4.8, shift=(30, -21), alpha=0.14)


def vote():
    box = box_for(*VOTE["centre"], VOTE["k"])
    img = photo30(box)
    k = VOTE["k"]
    for i, (sid, _) in enumerate(SCENES):
        dx, dy = (i - 1) * VOTE["shift"][0], (i - 1) * VOTE["shift"][1]
        sc = scene(sid)
        b = (box[0] - dx / k, box[1] - dy / k, box[2] - dx / k, box[3] - dy / k)      # this layer, slid by (dx, dy)
        m = sc["water"]
        lab, n = ndimage.label(m)
        sea = lab == np.bincount(lab.ravel())[1:].argmax() + 1
        near = ndimage.binary_dilation(sea, iterations=20)
        edge = lines60(sea, b, 1.4, 70.0) + lines60(~sc["clear"] & near, b, 1.4, 14.0)
        fill = crop60(m.astype("f4"), b) * step_back()
        img = r.over(img, fill, r.TEXT, VOTE["alpha"])
        img = r.over(img, np.clip(edge, 0, 1) * step_back(), r.TEXT, 0.6)
    mono = "  \u00b7  ".join(d for _, d in SCENES) + " %d" % YEAR
    save(finish(img, type_items("The clearest scenes vote", mono), 13), "vote")


# ---------------------------------------------------------------- C4: flood fill from the open sea
FILL = dict(centre=(300.0, 505.0), k=4.0, seed=(270, 540), step=150)


def bfs_distance(mask, seed):
    """Steps from `seed` to every 4-connected pixel of `mask` (-1 where not reachable), one ring per step."""
    st = ndimage.generate_binary_structure(2, 1)
    dist = np.full(mask.shape, -1, np.int32)
    cur = np.zeros_like(mask)
    cur[seed[1], seed[0]] = True
    seen, d = cur.copy(), 0
    dist[cur] = 0
    while True:
        nxt = ndimage.binary_dilation(cur, st) & mask & ~seen
        if not nxt.any():
            return dist
        d += 1
        dist[nxt] = d
        seen |= nxt
        cur = nxt


def fill():
    ym = year_mask()
    assert ym[FILL["seed"][1], FILL["seed"][0]]
    dist = bfs_distance(ym, FILL["seed"])
    lab, _ = ndimage.label(ym)
    assert ((dist >= 0) == (lab == np.bincount(lab.ravel())[1:].argmax() + 1)).all()      # the fill is exactly the sea
    box = box_for(*FILL["centre"], FILL["k"])
    x0, y0, x1, y1 = (int(round(v)) for v in box)
    seen_here = dist[y0:y1, x0:x1]
    d = FILL["step"]
    reach = seen_here[seen_here >= 0]
    print("fill front at step %d (farthest water in view: step %d); %.0f%% of the connected water in view filled"
          % (d, reach.max(), 100 * (reach <= d).mean()))
    img = photo30(box)
    near = np.where(dist >= 0, d - dist, -1)                              # steps behind the front
    layer = np.where((dist >= 0) & (dist <= d), 0.20 + 0.55 * np.clip(1 - near / 16.0, 0, 1) ** 2, 0).astype("f4")
    sb = step_back()
    img = r.over(img, crop60(layer, box) * sb, r.TEXT)
    img = r.over(img, lines60(ym, box, 1.2, 12.0) * sb, r.TEXT, 0.22)     # every water body, filled or not
    img = r.over(img, lines60(ym & (dist < 0), box, 1.6, 45.0) * sb, r.TEXT, 0.6)   # water the fill can never reach
    sx, sy = (FILL["seed"][0] - box[0] + 0.5) * FILL["k"], (FILL["seed"][1] - box[1] + 0.5) * FILL["k"]
    img = r.over(img, draw_ring(sx, sy, 16, 3) * sb, r.TEXT, 0.9)
    mono = "FLOOD FILL FROM THE OPEN SEA  \u00b7  4-CONNECTED"
    save(finish(img, type_items("The sea is the largest patch", mono), 14), "fill")


# ---------------------------------------------------------------- D: the network's own map
NET = dict(centre=(330.0, 520.0), k=3.0)


def net():
    logits = np.load(f"{c.CACHE}/method_net_kura_{YEAR}.npy")
    wet = logits > 0
    seas = c.sea_masks(KURA, "kura")
    box = box_for(*NET["centre"], NET["k"])
    img = photo30(box)
    sb = step_back()
    img = r.over(img, crop60(wet.astype("f4"), box) * sb, r.TEXT, 0.26)
    img = r.over(img, lines60(wet, box, 1.2, 30.0) * sb, r.TEXT, 0.45)                  # where the network says water ends
    shore = r.line_alpha(r.contours(seas[YEAR]), tuple(2 * v for v in box), NET["k"] / 2, 2.4)
    img = r.over(img, shore * sb, r.YELLOW)                                             # the index method's 1995 shoreline
    m = json.load(open(f"{c.SITE}/model.json"))
    mono = "%s PARAMETERS  \u00b7  NETWORK %.2f  \u00b7  COLOUR RULE %.2f" % (
        format(m["parameters"], ","), m["network"]["water_iou"], m["baseline"]["water_iou"])
    save(finish(img, type_items("Its own water map", mono), 15), "net")
    print(mono)


def main(names):
    for n in names:
        globals()[n]()


if __name__ == "__main__":
    main(sys.argv[1:] or ["pixel"])
