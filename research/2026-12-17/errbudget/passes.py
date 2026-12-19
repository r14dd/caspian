import numpy as np, collections
from pathlib import Path
by = collections.defaultdict(list)
for line in open(Path(__file__).resolve().parents[3] / "data" / "level_raw.txt"):
    p = line.split()
    if len(p) < 16 or not p[2].isdigit(): continue
    v = float(p[14]); d = p[2]
    if v > 9000: continue
    y, m = int(d[:4]), int(d[4:6])
    if 6 <= m <= 9: by[y].append((d, v))
sds = {}
for y in sorted(by):
    v = np.array([x[1] for x in by[y]]); sds[y] = v.std(ddof=1)
    if y in (1995, 2025, 2026) or y % 5 == 0:
        print(y, len(v), "mean %.2f sd %.3f range %.2f" % (v.mean(), v.std(ddof=1), v.max() - v.min()), [x for x in by[y]] if y in (1995, 2026) else "")
s = np.array([sds[y] for y in sds if 1993 <= y <= 2026])
print("median SD %.3f, mean SD %.3f, max %.3f" % (np.median(s), s.mean(), s.max()))
print("net of 0.042 formal: %.3f" % np.sqrt(max(np.median(s)**2 - 0.042**2, 0)))
