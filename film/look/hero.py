"""hero.mp4: Gizil-Aghaj, 1995 to 2026, one slow constant-speed drift, cross-dissolves only, seabed tint
growing, the 1995 line on every frame. Frames are rendered by 4 worker processes.
Usage: hero.py [--preview]   (preview writes every 10th frame to out/film/look_cache/preview.png)"""
import multiprocessing as mp
import subprocess
import sys

import numpy as np
from PIL import Image

import common as c
import grade
import render as r

# years left out: diagonal sensor stripes, mosaic seams or no-data specks in the photograph
DROPPED = {1998: "diagonal block stripes at the right edge", 1999: "black no-data specks", 2000: "faint patterned patch", 2002: "stripes", 2003: "stripes",
           2004: "stripes", 2005: "stripes", 2008: "mosaic seam and stripes", 2009: "stripes", 2010: "stripes",
           2012: "stripes", 2013: "patchy mosaic", 2014: "stripes and mosaic seam"}
FPS = 30
OPEN, DISS, HOLD, END = 60, 10, 15, 60        # 2 s open, 10-frame dissolves, 0.5 s holds, 2 s last hold
WORKERS = 4
ZOOM_END = 1.04


def build_timeline(years):
    """List of (yearA, yearB, mix) per frame; mix follows cubic-bezier(0.4, 0, 0.2, 1)."""
    tl = [(years[0], years[0], 0.0)] * OPEN
    for k, y in enumerate(years[1:], 1):
        p = years[k - 1]
        tl += [(p, y, r.ease((i + 1) / (DISS + 1))) for i in range(DISS)]
        tl += [(y, y, 0.0)] * (END if y == years[-1] else HOLD)
    return tl


class Film:
    def __init__(self, years):
        self.years = years
        self.P = grade.plates(years)
        seas = c.sea_masks()
        self.l95 = r.contours(seas[c.BASELINE])
        self.later = {y: r.contours(seas[y]) for y in years[1:]}
        self.lab = r.text_layer([("mono", r.MX, r.LABEL_BASE, "GIZIL-AGHAJ BAY")])
        self.txt = {}
        self.ko = r.knockout(r.MX - 40, r.LABEL_BASE - 40, r.MX + 4 * r.SLOT + 60, r.YEAR_BASE + 30)

    def year_txt(self, y):
        if y not in self.txt:
            self.txt[y] = np.maximum(r.text_layer([("year", r.MX, r.YEAR_BASE, str(y))]), self.lab)
        return self.txt[y]

    def frame(self, i, n, ya, yb, mix, seed=7):
        box, s = r.camera(1.0 + (ZOOM_END - 1.0) * i / (n - 1))      # constant-speed drift
        img = r.crop(self.P[ya], box)
        if mix > 0:
            img = img * (1 - mix) + r.crop(self.P[yb], box) * mix
        img = r.over(img, r.line_alpha(self.l95, box, s, 2.0) * self.ko, r.YELLOW)
        for y, w in ((ya, 1 - mix), (yb, mix)):
            if w > 0 and y in self.later:
                img = r.over(img, r.line_alpha(self.later[y], box, s, 1.25) * self.ko, r.ramp(y), 0.55 * w)
        img = img * (1 - r.scrim())
        img = r.over(img, self.year_txt(yb if mix >= 0.5 else ya), r.TEXT)
        return img + r.grain(np.random.default_rng(seed * 100003 + i))


_film = None
_tl = None


def _init(years):
    global _film, _tl
    _film, _tl = Film(years), build_timeline(years)


def _work(i):
    return i, r.to8(_film.frame(i, len(_tl), *_tl[i])).tobytes()


def main():
    years = [y for y in range(1995, 2027) if y not in DROPPED]
    tl = build_timeline(years)
    n = len(tl)
    print(f"{n} frames, {n / FPS:.1f} s, years kept: {years}", flush=True)
    grade.plates(years)                      # fill the cache once, before the workers read it
    if "--preview" in sys.argv:
        film = Film(years)
        idx = list(range(0, n, 10)) + [n - 1]
        tiles = [Image.fromarray(r.to8(film.frame(i, n, *tl[i]))).resize((480, 270), Image.LANCZOS) for i in idx]
        cols = 6
        sheet = Image.new("RGB", (cols * 480, ((len(tiles) + cols - 1) // cols) * 270))
        for k, t in enumerate(tiles):
            sheet.paste(t, ((k % cols) * 480, (k // cols) * 270))
        sheet.save(f"{c.CACHE}/preview.png")
        return
    crf = sys.argv[sys.argv.index("--crf") + 1] if "--crf" in sys.argv else "19"
    cmd = ["/usr/local/bin/ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{r.FW}x{r.FH}", "-r", str(FPS), "-i", "-", "-vf", "scale=out_color_matrix=bt709:out_range=tv",
           "-c:v", "libx264", "-preset", "slow", "-crf", crf, "-maxrate", "20M", "-bufsize", "40M", "-pix_fmt", "yuv420p", "-threads", "4",
           "-colorspace", "bt709", "-color_primaries", "bt709", "-color_trc", "bt709", "-an",
           "-movflags", "+faststart", f"{c.OUT}/hero.mp4"]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    with mp.get_context("fork").Pool(WORKERS, initializer=_init, initargs=(years,)) as pool:
        for i, b in pool.imap(_work, range(n), chunksize=2):
            p.stdin.write(b)
            if i % 100 == 0:
                print(i, flush=True)
    p.stdin.close()
    p.wait()


if __name__ == "__main__":
    main()
