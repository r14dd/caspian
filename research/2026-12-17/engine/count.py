"""Metadata-only STAC pull: Landsat C2 L2 (1984-2026) and L1 MSS (1972-1989), per year."""
import json, sys, time
from pystac_client import Client
OUT = "out/research/engine"
BOX = {"coast": (48.60, 38.45, 50.70, 41.85), "caspian": (46.5, 36.5, 55.0, 47.2)}
cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
FIELDS = {"include": ["id", "properties.datetime", "properties.platform", "properties.eo:cloud_cover",
                      "properties.landsat:wrs_path", "properties.landsat:wrs_row",
                      "properties.landsat:correction", "properties.landsat:collection_category",
                      "properties.instruments"], "exclude": ["assets", "links", "geometry", "bbox"]}
jobs = [(r, "landsat-c2-l2", range(1984, 2027)) for r in BOX] + [("coast", "landsat-c2-l1", range(1972, 1990))]
if len(sys.argv) > 1:
    jobs = [j for j in jobs if f"{j[0]}:{j[1]}" in sys.argv[1:]]
for region, coll, years in jobs:
    fn = f"{OUT}/items_{region}_{coll}.jsonl"
    with open(fn, "w") as f:
        for y in years:
            for k in range(3):
                try:
                    s = cat.search(collections=[coll], bbox=BOX[region], datetime=f"{y}-01-01/{y}-12-31",
                                   fields=FIELDS, limit=1000)
                    n = 0
                    for it in s.items_as_dicts():
                        f.write(json.dumps({"id": it["id"], **it.get("properties", {})}) + "\n"); n += 1
                    print(region, coll, y, n, flush=True); break
                except Exception as e:
                    print("retry", y, e, flush=True); time.sleep(5)
