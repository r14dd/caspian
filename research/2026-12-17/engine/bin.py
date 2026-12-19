import json, collections, statistics as st
D = "out/research/engine"
def load(fn):
    seen, out = set(), []
    for l in open(f"{D}/{fn}"):
        d = json.loads(l)
        if d["id"] in seen: continue
        seen.add(d["id"]); out.append(d)
    return out
def sensor(d):
    p = d["platform"]; y = d["datetime"][:10]
    if p == "landsat-7": return "L7slc-off" if y >= "2003-05-31" else "L7"
    return {"landsat-4": "L4", "landsat-5": "L5", "landsat-8": "L8", "landsat-9": "L9"}.get(p, p)
res = {}
for reg in ("coast", "caspian"):
    it = load(f"items_{reg}_landsat-c2-l2.jsonl")
    cc = lambda d: d.get("eo:cloud_cover", 101)
    corr = collections.Counter(d.get("landsat:correction") for d in it)
    tab = collections.defaultdict(lambda: collections.Counter())
    pr = collections.defaultdict(collections.Counter)
    for d in it:
        y = int(d["datetime"][:4]); summer = d["datetime"][5:7] in ("06", "07", "08", "09")
        s = sensor(d)
        for lim in (40, 80):
            if cc(d) < lim:
                tab[y][f"all<{lim}"] += 1; tab[y][f"all<{lim}:{s}"] += 1
                if summer: tab[y][f"summer<{lim}"] += 1; tab[y][f"summer<{lim}:{s}"] += 1
        if cc(d) < 80: pr[(d["landsat:wrs_path"], d["landsat:wrs_row"])][y] += 1
    tot = collections.Counter()
    for y in tab: tot.update({k: v for k, v in tab[y].items() if ":" not in k})
    prs = sorted(pr)
    per_pr = [sum(pr[k].values()) for k in prs]
    res[reg] = {"items": len(it), "correction": dict(corr), "pathrows": len(prs),
                "totals": dict(tot), "per_pathrow_all<80_total_median": st.median(per_pr),
                "per_pathrow_all<80_per_year_median": st.median([pr[k][y] for k in prs for y in range(1984, 2027)]),
                "by_year": {y: dict(tab[y]) for y in sorted(tab)}}
    print(reg, len(it), dict(corr), "pathrows", len(prs), dict(tot))
    print(" median scenes per path/row (cc<80, 1984-2026):", st.median(per_pr), "per year:", res[reg]["per_pathrow_all<80_per_year_median"])
    print(" year  s<40  s<80  a<40  a<80   sensors(a<80)")
    for y in sorted(tab):
        t = tab[y]; sen = {k.split(":")[1]: v for k, v in t.items() if k.startswith("all<80:")}
        print(f" {y} {t['summer<40']:5} {t['summer<80']:5} {t['all<40']:5} {t['all<80']:5}  {sen}")
mss = load("items_coast_landsat-c2-l1.jsonl")
c = collections.Counter(); cat = collections.Counter(); plat = collections.Counter()
for d in mss:
    if "mss" not in [i.lower() for i in d.get("instruments", [])]: continue
    c[int(d["datetime"][:4])] += 1; cat[(d.get("landsat:correction"), d.get("landsat:collection_category"))] += 1; plat[d["platform"]] += 1
print("MSS", sum(c.values()), dict(sorted(c.items())), dict(cat), dict(plat))
print("MSS cc<40", sum(1 for d in mss if d.get("eo:cloud_cover", 101) < 40))
res["mss_coast"] = {"by_year": dict(c), "level": {str(k): v for k, v in cat.items()}, "platform": dict(plat)}
json.dump(res, open(f"{D}/counts.json", "w"), indent=1)
