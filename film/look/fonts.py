"""Turn the site's variable woff2 fonts into static TTFs Pillow can load (Manrope 500/600 with
tabular figures, JetBrains Mono 400). Output goes to out/film/fonts."""
import os

from fontTools.ttLib import TTFont
from fontTools.varLib import instancer

from common import OUT, SITE

FONTS = f"{OUT}/fonts"


def build():
    os.makedirs(FONTS, exist_ok=True)
    jobs = [("Manrope-latin", "Manrope-500", 500, True), ("Manrope-latin", "Manrope-600", 600, True),
            ("Manrope-latin", "Manrope-600-prop", 600, False),     # proportional digits for the one big number
            ("JetBrainsMono-latin", "JetBrainsMono-400", 400, False),
            ("JetBrainsMono-latin-ext", "JetBrainsMono-400-ext", 400, False)]
    for src, name, wght, tnum in jobs:
        dst = f"{FONTS}/{name}.ttf"
        if os.path.exists(dst):
            continue
        f = TTFont(f"{SITE}/fonts/{src}.woff2")
        f = instancer.instantiateVariableFont(f, {"wght": wght})
        if tnum:  # point the digits at their tabular forms
            sub = {}
            for fr in f["GSUB"].table.FeatureList.FeatureRecord:
                if fr.FeatureTag == "tnum":
                    for li in fr.Feature.LookupListIndex:
                        for st in f["GSUB"].table.LookupList.Lookup[li].SubTable:
                            st = getattr(st, "ExtSubTable", st)
                            sub.update(getattr(st, "mapping", {}))
            for cp, g in list(f.getBestCmap().items()):
                if 0x30 <= cp <= 0x39 and g in sub:
                    for t in f["cmap"].tables:
                        if cp in t.cmap:
                            t.cmap[cp] = sub[g]
        f.flavor = None
        f.save(dst)


def path(name):
    build()
    return f"{FONTS}/{name}.ttf"


if __name__ == "__main__":
    build()
    print(os.listdir(FONTS))
