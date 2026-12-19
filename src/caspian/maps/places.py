"""How far the water's edge has moved since 1995 at named seaside places.

Names come from OpenStreetMap (beaches, seaside towns and villages). For each
place near the 1995 open-sea edge, the distance from a short stretch of that
1995 shoreline to the open sea is measured in every later year. Writes
site/places.json and crops under out/places/ for checking by eye.
"""

import json
import os
import re
import subprocess
import sys
import time

import numpy as np
import rasterio
from rasterio.warp import transform
from scipy import ndimage
from scipy.spatial import cKDTree

from caspian.maps.frames import BASELINE
from caspian.maps.rings import fill_specks
from caspian.maps.series import CRS_UTM, H, MASKS, RES, TRANSFORM, W, YEARS, load, sea

OVERPASS = "https://overpass-api.de/api/interpreter"
CACHE = "data/osm_places.json"
QUERY = """[out:json][timeout:120];
(
  nwr["natural"="beach"]["name"](38.45,48.60,41.85,50.70);
  nwr["leisure"="beach_resort"]["name"](38.45,48.60,41.85,50.70);
  node["place"~"^(town|village|suburb)$"]["name"](38.45,48.60,41.85,50.70);
);
out center tags;
"""
SOURCE = "Place names © OpenStreetMap contributors (ODbL)"

NEAR_M = 1500          # a place counts when its point is this close to the 1995 sea edge
DUP_M = 2000           # places closer than this are one place
SAME_NAME_M = 5000     # the same name closer than this is one place
STRETCH = 5            # shoreline pixels the measurement is steadied over
MIN_M = 2 * RES        # under this, the change cannot be told apart from pixel noise
UNSTABLE_M = 300       # 2026 against 2024 and 2025
SUSPECT_YEARS = {2003, 2004, 2005, 2014}
LAT_MIN, LAT_MAX = 38.60, 41.65   # keep clear of the two ends of the study window
RANK = {"beach": 0, "town": 1, "suburb": 2, "village": 3}
KIND = {"beach": "beach", "town": "town", "suburb": "town", "village": "village"}
LATIN = re.compile(r"[A-Za-zƏəÖöÜüÇçŞşĞğİı]")
SKIP_WORDS = re.compile(
    r"\b(port|oil|neft|liman|terminal|military|hərbi|border|sərhəd|refinery|zavod|plant|"
    r"alat|sangachal|səngəçal|dubendi|dübəndi|club|resort|hotel|qres|gres)\b", re.I)
PUBLIC_BEACH = re.compile(r"\b(ictimai|pulsuz|public)\b")  # several other named beaches turned out to be venues or clubs, so all unlabelled ones are left out
KNOWN_PUBLIC = {"way/1073992840", "way/1089955001"}  # Xəzri, Sarıdaş: confirmed public, 2026-12-16
GENERIC = {"çimərlik", "çimərliyi", "beach", "plyaj", "çimərlik park", "sahil", "ictimai çimərlik", "ictimai çimətlik", "public beach"}

# names as people here say them, where the OpenStreetMap label differs
RENAMED = {"node/9991650888": "Türkan", "node/2995954911": "Nərimanabad"}

# Places removed after looking at the crops: (osm type/id) -> reason.
REMOVED = {
    "node/2940183830": "measured along a river channel",
    "node/2940184086": "measured along a river channel",
    "node/2940191372": "measured along a river channel",
    "node/2940184283": "measured along a river channel",
    "node/2940191385": "measured along a river channel",
    "node/2940188574": "measured along a river channel",
    "node/14477104572": "measured across a lagoon",
    "node/2995903981": "measured across a lagoon",
    "node/12629954269": "measured across a lagoon",
    "node/3142600857": "1995 edge sat on a thin water spur that was gone a year later",
    "node/3582597593": "shoreline built over with piers",
    "node/1880415465": "ragged shoreline of a small built-up peninsula",
    "node/13233251547": "shoreline cut by a causeway",
    "node/11173422900": "narrow island edge",
    "node/2947442052": "oil-field district",
    "way/1316123134": "private beach club",
    "way/1071719092": "private beach club",
    "way/1147399740": "private beach club",
    "way/271424744": "private beach club",
    "way/334305540": "private beach club",
    "way/1166221083": "private beach club",
}

NOTE = ("Retreat is the distance from the 1995 shoreline at the place to the open sea in 2026, "
        "measured on 60 m satellite pixels. A change under 120 m (two pixels) cannot be told "
        "apart from pixel noise, so it is reported as no measurable change.")
METHOD = ("For each place, the shortest distance to the open sea is measured every year from the "
          "nearest 1995 shoreline pixel (median over a 5-pixel stretch), rounded to 60 m.")


def fetch():
    if os.path.exists(CACHE):
        try:
            if "elements" in json.load(open(CACHE)):
                return json.load(open(CACHE))
        except ValueError:
            pass
    tmp = CACHE + ".part"
    os.makedirs("data", exist_ok=True)
    for wait in (0, 20, 40, 80):
        time.sleep(wait)
        r = subprocess.run(["curl", "-sS", "--max-time", "150", "-A", "coast-study/0.1",
                            "--data-urlencode", "data=" + QUERY, OVERPASS, "-o", tmp],
                           capture_output=True, text=True)
        try:
            if r.returncode == 0 and "elements" in json.load(open(tmp)):
                os.replace(tmp, CACHE)
                return json.load(open(CACHE))
        except ValueError:
            pass
        print(f"overpass not ready (curl {r.returncode}), retrying", flush=True)
    sys.exit("overpass unavailable, nothing cached")


def plain(n):
    return n.lower().replace("i\u0307", "i")


def parse(osm):
    """OSM elements -> candidate dicts. Returns (candidates, count of elements without a Latin label)."""
    out, nolabel = [], 0
    for e in osm["elements"]:
        tags = e.get("tags", {})
        c = e if "lat" in e else e.get("center")
        if not c or "name" not in tags:
            continue
        key = "beach" if tags.get("natural") == "beach" else tags.get("place")
        if key not in RANK:  # private beach resorts are left out
            continue
        # "Beach \\ locality" labels: the first part names the place
        first = lambda n: re.split(r"\s*[\\/]\s*", n)[0].strip() if n else n
        name_az = first(tags.get("name:az") or tags["name"])
        name_en = next((first(n) for n in (tags.get("name:en"), tags.get("name:az"), tags["name"])
                        if n and LATIN.search(n)), None)
        if (key == "beach" and f'{e["type"]}/{e["id"]}' not in KNOWN_PUBLIC
                and not PUBLIC_BEACH.search(plain(name_az + " " + (name_en or "")))):
            continue
        if plain(name_az) in GENERIC or (name_en and plain(name_en) in GENERIC):
            continue
        if name_en is None:
            nolabel += 1
            continue
        out.append({"id": f'{e["type"]}/{e["id"]}', "name_en": name_en, "name_az": name_az,
                    "key": key, "kind": KIND[key], "lat": c["lat"], "lon": c["lon"],
                    "en_from_name": "name:en" not in tags})
    return out, nolabel


def allowed(p):
    if any(SKIP_WORDS.search(n) for n in (p["name_en"], p["name_az"])):
        return False
    return LAT_MIN <= p["lat"] <= LAT_MAX


def to_grid(lons, lats):
    xs, ys = transform("EPSG:4326", CRS_UTM, lons, lats)
    cols, rows = ~TRANSFORM * (np.array(xs), np.array(ys))
    return np.floor(rows).astype(int), np.floor(cols).astype(int)


def dedupe(places):
    places = sorted(places, key=lambda p: (RANK[p["key"]], p["name_en"].lower() == p["name_az"].lower(),
                                           p["name_en"]))
    kept = []
    for p in places:
        near = [q for q in kept if np.hypot(p["px"] - q["px"], p["py"] - q["py"]) * RES < DUP_M or
                (q["name_en"].lower() == p["name_en"].lower() and
                 np.hypot(p["px"] - q["px"], p["py"] - q["py"]) * RES < SAME_NAME_M)]
        if not near:
            kept.append(p)
    return kept


def rnd(v):
    return int(round(v / RES) * RES)


def slug(s):
    s = s.lower().translate(str.maketrans("əöüçşğıİ", "eoucsgii"))
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-") or "place"


def crop(rgb, s95, s26, w26, p, retreat, path):
    r, c = p["ay"], p["ax"]
    half = int(min(400, max(100, (retreat or 0) / RES * 1.4 + 60)))
    r0, r1, c0, c1 = max(r - half, 0), min(r + half, H), max(c - half, 0), min(c + half, W)
    img = np.array(rgb[:, r0:r1, c0:c1]).copy()
    edge = lambda m: m & ~ndimage.binary_erosion(m, border_value=1)
    wet = w26[r0:r1, c0:c1] & ~s26[r0:r1, c0:c1]
    for m, col in ((wet, (0, 220, 255)), (edge(s26[r0:r1, c0:c1]), (255, 0, 0)),
                   (edge(s95[r0:r1, c0:c1]), (255, 225, 0))):
        for b in range(3):
            img[b][m] = col[b]
    k = max(1, 600 // img.shape[2])
    img = img.repeat(k, 1).repeat(k, 2)
    y, x = (r - r0) * k + k // 2, (c - c0) * k + k // 2
    for dy, dx in [(i, 0) for i in range(-9, 10)] + [(0, i) for i in range(-9, 10)]:
        if 0 <= y + dy < img.shape[1] and 0 <= x + dx < img.shape[2]:
            img[:, y + dy, x + dx] = (255, 255, 255) if abs(dy) + abs(dx) > 3 else (0, 0, 0)
    with rasterio.open(path, "w", driver="PNG", width=img.shape[2], height=img.shape[1],
                       count=3, dtype="uint8") as dst:
        dst.write(img)


def main():
    osm = fetch()
    cands, nolabel = parse(osm)
    found = len(cands) + nolabel
    n_parsed = len(cands)
    scope_out = [p for p in cands if not allowed(p)]
    cands = [p for p in cands if allowed(p)]
    n_scope = n_parsed - len(cands)
    rows, cols = to_grid([p["lon"] for p in cands], [p["lat"] for p in cands])
    for p, r, c in zip(cands, rows, cols):
        p["py"], p["px"] = int(r), int(c)
    cands = [p for p in cands if 0 <= p["py"] < H and 0 <= p["px"] < W]

    years = [y for y in YEARS if os.path.exists(f"{MASKS}/{y}.npz")]
    prev, series, places, s95, w26, s26 = None, {}, None, None, None, None
    n_near = n_dup = 0
    for y in years:
        w, seen, _ = load(y)
        if prev is not None:  # unseen pixels keep last year's value, as in rings.py
            w = np.where(seen, w, prev)
        prev = w
        if y < BASELINE:
            continue
        s = fill_specks(sea(w))
        if y == BASELINE:
            s95 = s
            shore = s & ~ndimage.binary_erosion(s, border_value=1)
            pts = np.argwhere(shore)
            tree = cKDTree(pts)
            d, i = tree.query([[p["py"], p["px"]] for p in cands])
            near = [(p, int(j)) for p, dd, j in zip(cands, d, i) if dd * RES <= NEAR_M]
            n_near = len(near)
            removed = [f'{p["name_en"]} ({REMOVED[p["id"]]})' for p, _ in near if p["id"] in REMOVED]
            near = [(p, j) for p, j in near if p["id"] not in REMOVED]  # before merging, so none shadows a neighbour
            for p, j in near:
                p["ay"], p["ax"] = int(pts[j][0]), int(pts[j][1])
            places = dedupe([p for p, _ in near])
            n_dup = len(near) - len(places)
            stretch = np.array([pts[tree.query(pts[tree.query([p["ay"], p["ax"]])[1]], k=STRETCH)[1]]
                                for p in places])   # (n, STRETCH, 2)
            for p in places:
                p["raw"] = {}
        dist = ndimage.distance_transform_edt(~s, sampling=RES)
        for k, p in enumerate(places):
            p["raw"][y] = float(np.median(dist[stretch[k][:, 0], stretch[k][:, 1]]))
        if y == years[-1]:
            s26, w26 = s, w
        del dist
        print(y, end=" ", flush=True)
    print()

    latest = years[-1]
    kept, unstable = [], []
    for p in places:
        ser = {str(y): (None if y in SUSPECT_YEARS else rnd(p["raw"][y])) for y in years if y >= BASELINE}
        v = ser[str(latest)]
        if any(abs(v - ser[str(y)]) > UNSTABLE_M for y in (latest - 1, latest - 2)):
            unstable.append(p["name_en"])
            continue
        ok = v >= MIN_M
        # water outside the open sea within 3 pixels of the anchor in the latest year
        near26 = (w26 & ~s26)[max(p["ay"] - 3, 0):p["ay"] + 4, max(p["ax"] - 3, 0):p["ax"] + 4]
        p["wet"] = bool(near26.any())
        new = RENAMED.get(p["id"])
        kept.append({"name_en": new or p["name_en"], "name_az": new or p["name_az"], "kind": p["kind"],
                     "lon": round(p["lon"], 5), "lat": round(p["lat"], 5), "x": p["ax"], "y": p["ay"],
                     "retreat_m": v if ok else None, "measurable": ok, "series": ser,
                     "_id": p["id"], "_v": v, "_wet": p["wet"], "_en": p["en_from_name"]})
    kept.sort(key=lambda p: (not p["measurable"], -(p["retreat_m"] or 0), p["name_en"]))

    os.makedirs("site", exist_ok=True)
    out = {"baseline_year": BASELINE, "latest_year": latest, "note": NOTE, "method": METHOD,
           "resolution_m": RES, "source": SOURCE,
           "places": [{k: v for k, v in p.items() if not k.startswith("_")} for p in kept]}
    json.dump(out, open("site/places.json", "w"), indent=1, ensure_ascii=False)

    rgb = np.load("out/rgb/2023.npy", mmap_mode="r")
    os.makedirs("out/places", exist_ok=True)
    for f in os.listdir("out/places"):
        if f.endswith(".png"):
            os.remove(f"out/places/{f}")
    pmap = {p["id"]: p for p in places}
    for n, p in enumerate(kept):
        q = pmap[p["_id"]]
        crop(rgb, s95, s26, w26, q, p["retreat_m"], f"out/places/{n:02d}_{slug(p['name_en'])}.png")

    print(f"{'#':>2} {'place':<26} {'kind':<7} {'lon':>8} {'lat':>8} {'2026':>14}  wet  id")
    for n, p in enumerate(kept):
        r = f"{p['retreat_m']} m" if p["measurable"] else "no measurable"
        print(f"{n:>2} {p['name_en'][:26]:<26} {p['kind']:<7} {p['lon']:>8} {p['lat']:>8} {r:>14}  "
              f"{'WET' if p['_wet'] else '   '}  {p['_id']}")
    print("outside scope:", sorted(f'{p["name_en"]} ({p["lat"]:.2f})' for p in scope_out))
    print(f"found {found} named; {n_scope} outside scope (names/ends); {nolabel} with no Latin label; "
          f"{n_near} within {NEAR_M} m of the 1995 edge; {n_dup} duplicates dropped; "
          f"{len(unstable)} unstable {unstable}; {len(removed)} removed by hand {removed}; kept {len(kept)}")


if __name__ == "__main__":
    main()
