"""Yearly summer (Jun-Sep) Caspian level from NASA Global Water Monitor altimetry.

Source: https://earth.gsfc.nasa.gov/gwm/timeseries/lake000270.10d.2.txt
Height is metres above the EGM2008 geoid along one satellite track (last column
but one); rows with the default 9999.99 are dropped.
"""
import csv
from collections import defaultdict

by_year = defaultdict(list)
for line in open("data/level_raw.txt"):
    p = line.split()
    if len(p) != 16 or not p[2].isdigit():
        continue
    h = float(p[14])
    if h > 9000 or not 6 <= int(p[2][4:6]) <= 9:
        continue
    by_year[int(p[2][:4])].append(h)

with open("data/level.csv", "w", newline="") as f:
    w = csv.writer(f)
    w.writerow(["year", "level_m_egm2008", "passes"])
    for y in sorted(by_year):
        v = by_year[y]
        w.writerow([y, round(sum(v) / len(v), 2), len(v)])
        print(y, round(sum(v) / len(v), 2), len(v))
