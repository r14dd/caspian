"""frame_a.png, frame_b.png, frame_c.png."""
import sys

import numpy as np
from PIL import Image

import common as c
import grade
import hero
import render as r

PAIR = (2006, 2007)           # neighbouring clean years in the middle of the series


def ko_for(width):
    return r.knockout(r.MX - 40, r.LABEL_BASE - 40, r.MX + width + 60, r.YEAR_BASE + 30)


def finish(img, text_items, seed):
    img = img * (1 - r.scrim())
    img = r.over(img, r.text_layer(text_items), r.TEXT)
    img = img + r.grain(np.random.default_rng(seed))
    return Image.fromarray(r.to8(img))


def frame_a():
    P = grade.plates([2026])[2026]
    seas = c.sea_masks()
    box, s = r.camera(1.0)
    img = r.crop(P, box)
    label, span = "GIZIL-AGHAJ BAY", "1995 TO 2026"
    width = r.mono_width(label) + 64 + r.mono_width(span)
    img = r.over(img, r.line_alpha(r.contours(seas[1995]), box, s, 2.0) * ko_for(width), r.YELLOW)
    finish(img, [("mono", r.MX, r.YEAR_BASE, label),
                 ("mono", r.MX + r.mono_width(label) + 64, r.YEAR_BASE, span)], 1).save(f"{c.OUT}/frame_a.png")


def frame_b():
    a, b = PAIR
    P = grade.plates([a, b])
    seas = c.sea_masks()
    box, s = r.camera(1.02)
    img = 0.5 * r.crop(P[a], box) + 0.5 * r.crop(P[b], box)
    ko = ko_for(4 * r.SLOT)
    img = r.over(img, r.line_alpha(r.contours(seas[1995]), box, s, 2.0) * ko, r.YELLOW)
    for y in (a, b):
        img = r.over(img, r.line_alpha(r.contours(seas[y]), box, s, 1.25) * ko, r.ramp(y), 0.55 * 0.5)
    finish(img, [("mono", r.MX, r.LABEL_BASE, "GIZIL-AGHAJ BAY"), ("year", r.MX, r.YEAR_BASE, str(b))],
           2).save(f"{c.OUT}/frame_b.png")


def frame_c():
    """Closing card: the hero's last frame (same plate, same drift position) without lines or year."""
    P = grade.plates([2026])[2026]
    box, s = r.camera(hero.ZOOM_END)
    img = r.crop(P, box)
    finish(img, [("title", r.MX, r.YEAR_BASE - 24 - 40, "How far the Caspian has pulled back"),
                 ("mono", r.MX, r.YEAR_BASE, "RIAD MUKHTAROV \u00b7 RIAD.CC/CASPIAN")],
           3).save(f"{c.OUT}/frame_c.png")


if __name__ == "__main__":
    for w in sys.argv[1:] or ["a", "b", "c"]:
        {"a": frame_a, "b": frame_b, "c": frame_c}[w]()
