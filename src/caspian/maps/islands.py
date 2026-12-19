"""Find every island each year and follow it through time.

An island is a patch of land that is not joined to the mainland and touches
the open sea. Islands keep their ID from year to year when they overlap.
Output: site/islands.json with, per island, the year it first appeared, what
happened to it, and its outline box and area in each year.
"""

import json
import os

import numpy as np
from scipy import ndimage

from caspian.maps.series import H, MASKS, PX_KM2, W, YEARS, load, sea

MIN_PX = 6        # 2.2 hectares at 60 m
MIN_YEARS = 5     # shorter-lived patches are treated as noise
MIN_PEAK_KM2 = 0.25
EIGHT = np.ones((3, 3), bool)
NEW_AFTER, NEW_MAX_KM2 = 1995, 0.5


def main():
    years = [y for y in YEARS if os.path.exists(f"{MASKS}/{y}.npz")]
    prev_water, prev_ids, next_id = None, None, 1
    tracks = {}
    last_ids = last_water = None
    for y in years:
        water, seen, _ = load(y)
        if prev_water is not None:
            water = np.where(seen, water, prev_water)
        prev_water = water
        open_sea = sea(water)
        near_sea = ndimage.binary_dilation(open_sea, EIGHT)
        labels, n = ndimage.label(~water, EIGHT)
        sizes = np.bincount(labels.ravel())
        sizes[0] = 0
        mainland = sizes.argmax()
        touches = np.zeros(n + 1, bool)
        touches[np.unique(labels[near_sea])] = True
        ids = np.zeros((H, W), "i4")
        boxes = ndimage.find_objects(labels)
        claimed = {}
        for lab in np.argsort(-sizes):  # biggest first, so the big piece keeps the ID
            if sizes[lab] < MIN_PX:
                break
            if lab == mainland or not touches[lab]:
                continue
            sl = boxes[lab - 1]
            part = labels[sl] == lab
            tid = 0
            if prev_ids is not None:
                old = prev_ids[sl][part]
                old = old[old > 0]
                if old.size:
                    cand = np.bincount(old).argmax()
                    if cand not in claimed:
                        tid = int(cand)
            if tid == 0:
                tid, next_id = next_id, next_id + 1
                tracks[tid] = {"id": tid, "born": y, "years": {}}
            claimed[tid] = True
            ids[sl][part] = tid
            r, c = sl
            tracks[tid]["years"][y] = {"box": [c.start, r.start, c.stop, r.stop],
                                       "km2": round(float(sizes[lab]) * PX_KM2, 3)}
        # what happened to islands that vanished this year
        if prev_ids is not None:
            for tid in set(np.unique(prev_ids)) - {0} - set(claimed):
                x0, y0, x1, y1 = tracks[tid]["years"][prev_year]["box"]
                win = (slice(y0, y1), slice(x0, x1))
                was = np.zeros((H, W), bool)
                was[win] = prev_ids[win] == tid
                on_main = (labels[was] == mainland).mean()
                tracks[tid]["ended"] = y
                tracks[tid]["fate"] = "joined the mainland" if on_main > 0.5 else (
                    "went under water" if water[was].mean() > 0.5 else "merged with another island")
        prev_ids, prev_year = ids, y

    first = years[0]
    keep = [t for t in tracks.values() if len(t["years"]) >= MIN_YEARS]
    for t in keep:
        t["peak_km2"] = max(v["km2"] for v in t["years"].values())
    keep = [t for t in keep if t["peak_km2"] >= MIN_PEAK_KM2]
    for t in keep:
        t["existed_at_start"] = t["born"] == first
        # a real new island starts small; a big "newborn" is an old island or a
        # piece of mainland whose link to the shore went under or got relabelled
        t["new"] = t["born"] > NEW_AFTER and t["years"][t["born"]]["km2"] <= NEW_MAX_KM2
    # islands looked at one by one on 10 m imagery; only natural ones are shown as new
    if os.path.exists("site/islands_review.json"):
        review = json.load(open("site/islands_review.json"))["islands"]
        for t in keep:
            t["kind"] = review.get(str(t["id"]), {}).get("kind", "not reviewed")
            t["new"] = t["new"] and t["kind"] == "natural"
    keep.sort(key=lambda t: -t["peak_km2"])
    json.dump({"width": W, "height": H, "first_year": first, "islands": keep},
              open("site/islands.json", "w"))
    new = [t for t in keep if t["new"]]
    print(f"{len(tracks)} patches seen, {len(keep)} lasted {MIN_YEARS}+ years, {len(new)} born small after {NEW_AFTER}")
    alive = [t for t in new if years[-1] in t["years"]]
    print(f"new islands still there in {years[-1]}: {len(alive)}, total {sum(t['years'][years[-1]]['km2'] for t in alive):.1f} km2")
    fates = {}
    for t in new:
        fates[t.get("fate", "still an island")] = fates.get(t.get("fate", "still an island"), 0) + 1
    print("fates of new islands:", fates)
    print("biggest new islands:")
    for t in sorted(new, key=lambda t: -t["peak_km2"])[:10]:
        ys = sorted(t["years"])
        print(f"  #{t['id']} born {t['born']} last seen {ys[-1]} peak {t['peak_km2']} km2 {t.get('fate', 'still an island')} box {t['years'][ys[-1]]['box']}")


if __name__ == "__main__":
    main()
