"""before_after.png: three Gizil-Aghaj years, raw photograph left, graded plate right."""
from PIL import Image, ImageDraw, ImageFont

import common as c
import fonts
import grade

YEARS = [1995, 2011, 2026]


def main():
    P = grade.plates(YEARS)
    tw, th = 878, 573
    sheet = Image.new("RGB", (2 * tw + 6, 3 * th + 12), (12, 12, 12))
    f = ImageFont.truetype(fonts.path("JetBrainsMono-400"), 14)
    for i, y in enumerate(YEARS):
        for j, im in enumerate((Image.fromarray(c.photo("gizil", y)), Image.fromarray(P[y]))):
            im = im.resize((tw, th), Image.LANCZOS)
            d = ImageDraw.Draw(im)
            d.text((14, 12), f"{y} {'RAW' if j == 0 else 'GRADED'}", font=f, fill=(244, 241, 234))
            sheet.paste(im, (j * (tw + 6), i * (th + 6)))
    sheet.save(f"{c.OUT}/before_after.png")


if __name__ == "__main__":
    main()
