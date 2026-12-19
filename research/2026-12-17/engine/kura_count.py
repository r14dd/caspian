import collections, json
from pystac_client import Client
cat = Client.open("https://planetarycomputer.microsoft.com/api/stac/v1")
c = collections.Counter(); pr = collections.Counter()
for y in range(1993, 2027):
    for it in cat.search(collections=["landsat-c2-l2"], bbox=(49.10, 39.10, 49.70, 39.60), datetime=f"{y}-01-01/{y}-12-31",
                         fields={"include": ["id", "properties.eo:cloud_cover", "properties.datetime"], "exclude": ["assets", "links", "geometry", "bbox"]},
                         limit=1000).items_as_dicts():
        cc = it["properties"].get("eo:cloud_cover", 101); s = it["properties"]["datetime"][5:7] in ("06", "07", "08", "09")
        for lim in (40, 80):
            if cc < lim: c[f"all<{lim}"] += 1; c[f"summer<{lim}"] += s
        pr[it["id"].split("_")[2]] += 1
print(dict(c), dict(pr))
json.dump({"counts": dict(c), "pathrows": dict(pr)}, open("out/research/engine/kura_count.json", "w"))
