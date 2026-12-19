"""How far apart did ERS-1 (15 May 1996) and ERS-2 (16 May) fly? From the orbit state vectors in the files.

Land keeps its radar signal over a day only if the part of the gap across the
line of sight (perpendicular baseline) is well under the ERS limit of about
1,100 m. Fixed before reading: usable under 400 m, good under 250 m.
"""
import re
import sys
from datetime import datetime

import numpy as np
import rasterio

T = lambda s: datetime.strptime(s.strip(), "%d-%b-%Y %H:%M:%S.%f")
R = {}
for k, p in (("ers1", "out/radar/ers1.E1"), ("ers2", "out/radar/ers2.E2")):
    with rasterio.open(p) as d:
        m = {**d.tags(), **{f"{n}:{a}": b for n in d.tag_namespaces() for a, b in d.tags(ns=n).items()}}
        print(k, d.driver, d.width, d.height, d.dtypes, "gcps", len(d.gcps[0]))
    R[k] = m
    if "-v" in sys.argv:
        for a, b in m.items():
            print("  ", a, "=", b[:90])


def orbit(m):
    k = "RECORDS:MAIN_PROCESSING_PARAMS_ADS_ORBIT_STATE_VECTORS.{}.{}_1"
    t, p, v = [], [], []
    for i in range(1, 6):
        d, s, u = (int(x) for x in m[k.format(i, "STATE_VECT_TIME")].split(","))
        t.append(s + u / 1e6)
        p.append([int(m[k.format(i, f"{a}_POS")]) / 100 for a in "XYZ"])
        v.append([int(m[k.format(i, f"{a}_VEL")]) / 1e5 for a in "XYZ"])
    return np.array(t), np.array(p), np.array(v)


def ecef(lon, lat, h=0.0):
    a, e2 = 6378137.0, 6.69437999014e-3
    lo, la = np.radians([lon, lat])
    n = a / np.sqrt(1 - e2 * np.sin(la) ** 2)
    return np.array([(n + h) * np.cos(la) * np.cos(lo), (n + h) * np.cos(la) * np.sin(lo),
                     (n * (1 - e2) + h) * np.sin(la)])


(t1, p1, v1), (t2, p2, v2) = orbit(R["ers1"]), orbit(R["ers2"])
fit = [np.polyfit(t2 - t2[2], p2[:, j], 4) for j in range(3)]
pos2 = lambda t: np.array([np.polyval(f, t - t2[2]) for f in fit])
with rasterio.open("out/radar/ers1.E1") as d:
    g = d.gcps[0]
    H = d.height
out = []
for i in range(5):
    p, v = p1[i], v1[i] / np.linalg.norm(v1[i])
    row = (t1[i] - t1[0]) / (t1[-1] - t1[0]) * (H - 1)
    q = min(g, key=lambda q: abs(q.row - row) / H + abs(q.col - 2495) / 4991)
    los = ecef(q.x, q.y) - p
    los -= (los @ v) * v
    los /= np.linalg.norm(los)
    ts = np.linspace(t2[0] - 1, t2[-1] + 1, 200001)
    q2 = np.array([np.polyval(f, ts - t2[2]) for f in fit]).T
    b = q2[np.argmin(abs((q2 - p) @ v))] - p
    par = b @ los
    out.append(np.linalg.norm(b - par * los - (b @ v) * v))
    print(f"line {row:6.0f}: gap {np.linalg.norm(b):6.1f} m, along the look {par:+6.1f} m, perpendicular {out[-1]:6.1f} m")
m = max(out)
print("perpendicular baseline up to", round(m), "m:", "good" if m < 250 else "usable" if m < 400 else "NOT usable")
