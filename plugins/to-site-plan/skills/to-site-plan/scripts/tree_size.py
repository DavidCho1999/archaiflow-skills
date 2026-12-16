"""Give each context tree a height and a canopy radius (mm) for disc trees, JARVIS rule: no trunk or canopy within
3 m of any building (the model's own floors included). Edits model_ctx.json in place.
    python tree_size.py <model_ctx.json> <house.json>"""
import json, sys
from shapely.geometry import Polygon, Point
from shapely.strtree import STRtree
CTXP, HP = sys.argv[1], sys.argv[2]
c = json.load(open(CTXP, encoding="utf-8")); h = json.load(open(HP, encoding="utf-8"))
SIZE = {"Japanese Maple - 3.0 Meters": (3000, 1500), "Gray Birch - 3.1 Meters": (4500, 1800), "Honey Locust - 7.6 Meters": (7000, 3200),
        "Red Maple - 9 Meters": (9500, 4000), "Scarlet Oak - 12.5 Meters": (12500, 5000)}
polys = [Polygon(b["rings"][0]).buffer(0) for b in c["buildings"]] + [Polygon(r).buffer(0) for r in h["footprint_mm"]]
tree = STRtree(polys)
kept = 0
for t in c["trees"]:
    hh, rr = SIZE.get(t.get("type"), (7000, 3000))
    pt = Point(t["x"], t["y"])
    near = [polys[i] for i in tree.query(pt.buffer(rr + 3000))]
    d = min([p.distance(pt) for p in near] or [1e9])
    r = min(rr, d - 3000)
    if r < 1000:
        t["canopy"] = 0
        continue
    t["h"], t["canopy"] = hh, round(r)
    kept += 1
json.dump(c, open(CTXP, "w", encoding="utf-8"))
print("TREES|%d of %d kept (3 m from every building)" % (kept, len(c["trees"])))
