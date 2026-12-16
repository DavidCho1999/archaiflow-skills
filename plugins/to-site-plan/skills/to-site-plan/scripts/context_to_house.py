# -*- coding: utf-8 -*-
"""City context (context_fetch.py output) -> an EXISTING Revit model's own coordinates (CPython). Reel copy of
JARVIS backend/shapes/context_to_model.py (12-16): placement comes from the model's project location and true north
(Revit's GetTotalTransform), not from the Shelf lot line. Everything else (roofs from MAX_HEIGHT, roads, paths, parks,
rail, trees, road paint, labels) is the JARVIS code unchanged.

    python context_to_house.py <context_dir> <house.json> <out.json>
house.json (from house_info.py in Revit): lat, lon, bx [x, y], by [x, y] (internal axes in shared/ENU), centre_mm [x, y],
footprint_mm (rings of the building outline, internal mm).
"""
import json, math, sys, os
from shapely.geometry import Polygon, MultiPolygon, LineString, Point, box
from shapely.ops import unary_union
from shapely import affinity
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import toronto_open as T

CTX, HOUSE, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
HS = json.load(open(HOUSE, encoding="utf-8"))
lat0, lon0 = HS["lat"], HS["lon"]
# City of Toronto open data (optional): property lines and LiDAR roof heights. Without it, no parcel (the model's
# own outline is the lot) and every building gets the flat or parapet roof its OpenStreetMap height allows.
TOR = os.environ.get("TORONTO_OPEN") or os.path.join(os.path.expanduser("~"), "Documents", "Atlas", "context", "toronto_open")
HAS_TOR = os.path.exists(os.path.join(TOR, "property_bnds_wgs84.zip"))
c = json.load(open(os.path.join(CTX, "context.json"), encoding="utf-8"))
A, E2 = 6378137.0, 0.00669437999014
p0 = math.radians(lat0)
MR = A * (1 - E2) / (1 - E2 * math.sin(p0) ** 2) ** 1.5
NR = A / math.sqrt(1 - E2 * math.sin(p0) ** 2)
xy = lambda lon, lat: (math.radians(lon - lon0) * NR * math.cos(p0), math.radians(lat - lat0) * MR)
BX, BY = HS["bx"], HS["by"]          # internal X and Y axes, seen in east/north


def M(x, y):
    """local metres east/north of the project location -> the model's internal mm"""
    return [round((x * BX[0] + y * BX[1]) * 1000, 1), round((x * BY[0] + y * BY[1]) * 1000, 1)]


def ENU(xm, ym):
    """internal mm -> local metres east/north"""
    return ((xm * BX[0] + ym * BY[0]) / 1000.0, (xm * BX[1] + ym * BY[1]) / 1000.0)


CX0, CY0 = HS["centre_mm"]
hc = Point(*ENU(CX0, CY0))
house_fp = unary_union([Polygon([ENU(*q) for q in r]) for r in HS["footprint_mm"]]).buffer(0)
# ---- the parcel under the house (City of Toronto property boundaries)
d = 0.0008
parcel = None
for g, f in (T.shp_query(TOR + "/property_bnds_wgs84.zip", lon0 - d, lat0 - d, lon0 + d, lat0 + d) if HAS_TOR else []):
    gg = max(g.geoms, key=lambda a: a.area) if isinstance(g, MultiPolygon) else g
    pg = Polygon([xy(*p) for p in gg.exterior.coords])
    if pg.contains(hc) and (parcel is None or pg.area < parcel.area):
        parcel = pg
if parcel is None:
    parcel = house_fp.envelope.buffer(3)
parcel = unary_union([parcel, house_fp.buffer(1.0)])     # the house always counts as on the lot
if isinstance(parcel, MultiPolygon):
    parcel = max(parcel.geoms, key=lambda a: a.area)
mrr = parcel.minimum_rotated_rectangle
pts = list(mrr.exterior.coords)[:4]
named_c = [r for r in c["road_centres"] if r.get("name")]
near = min(named_c, key=lambda r: LineString(r["pts"]).distance(hc)) if named_c else None
STREET = near["name"] if near else ""
sline = unary_union([LineString(r["pts"]) for r in c["road_centres"] if r.get("name") == STREET]) if STREET else hc.buffer(1)
edges = [(pts[i], pts[(i + 1) % 4]) for i in range(4)]
front = min(edges, key=lambda e: Point((e[0][0] + e[1][0]) / 2.0, (e[0][1] + e[1][1]) / 2.0).distance(sline))
(ax, ay), (bx, by) = front
mx, my = (ax + bx) / 2.0, (ay + by) / 2.0
w = math.dist(front[0], front[1])
depth = math.dist(*edges[(edges.index(front) + 1) % 4])
theta = math.atan2(BX[1], BX[0])


def _ring(coords):
    pts = []
    for q in list(coords)[:-1]:
        if not pts or math.dist(pts[-1], q) > 0.05:
            pts.append(q)
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) <= 0.05:
        pts.pop()
    return [M(*q) for q in pts]


def rings(p):
    out = [_ring(p.exterior.coords)]
    for h in p.interiors:
        r = _ring(h.coords)
        if len(r) >= 3:
            out.append(r)
    return out


def clean(geoms, simp=0.25, min_area=4.0):
    res = []
    for g in geoms:
        g = g.buffer(0).simplify(simp, preserve_topology=True)
        for p in (g.geoms if hasattr(g, "geoms") else [g]):
            if isinstance(p, Polygon) and p.area >= min_area and p.is_valid:
                res.append(rings(p))
    return res


def polys(lst):
    out = []
    for it in lst:
        try:
            g = Polygon(it["outer"], it.get("inner", []))
            if not g.is_valid:
                g = g.buffer(0)
            if not g.is_empty:
                out.append(g)
        except Exception:
            pass
    return out


keep = parcel.buffer(1.0)
# the city massing also has MAX_HEIGHT (lidar): a house whose top is well above its average has a pitched roof
from shapely.strtree import STRtree
_R = c["radius"] + 60
_dl = _R / MR * 180 / math.pi; _dn = _R / (NR * math.cos(p0)) * 180 / math.pi
MS = []
for g, f in (T.shp_query(TOR + "/massing_2025.zip", lon0 - _dn, lat0 - _dl, lon0 + _dn, lat0 + _dl) if HAS_TOR else []):
    for gg in (g.geoms if isinstance(g, MultiPolygon) else [g]):
        try:
            q = Polygon([xy(*cc) for cc in gg.exterior.coords]).buffer(0)
        except Exception:
            continue
        if not q.is_empty:
            MS.append((q, float(f.get("AVG_HEIGHT") or 0), float(f.get("MAX_HEIGHT") or 0)))
_tree = STRtree([m[0] for m in MS]) if MS else None


def hmax_of(pg, avg):
    pt = pg.representative_point()
    best = None
    for i in (_tree.query(pt) if _tree is not None else []):
        q, a, mx = MS[i]
        if q.contains(pt) and abs(a - avg) < 0.06:
            return mx
        if q.contains(pt):
            best = mx
    return best


def roof_of(pg, avg, mx):
    """pitched roof for houses with a lidar ridge, parapet for flat roofs (all in local metres)"""
    mrr = pg.minimum_rotated_rectangle; cc = list(mrr.exterior.coords)[:4]
    e1 = math.dist(cc[0], cc[1]); e2 = math.dist(cc[1], cc[2]); short = min(e1, e2)
    fill = pg.area / mrr.area if mrr.area else 0
    if mx and pg.area < 420 and 0.8 < mx - avg < 8 and avg < 13 and fill > 0.6 and short > 3.5:
        eave = min(avg, max(2.8, 2 * avg - mx))
        ridge = min(mx, eave + short / 2 * math.tan(math.radians(40)))
        if ridge - eave >= 1.0:
            if e1 < e2:
                cc = cc[1:] + cc[:1]            # first edge = long edge = ridge direction
            return {"kind": "gable", "eave": round(eave * 1000), "ridge": round(ridge * 1000), "rect": [M(*q) for q in cc]}
    if pg.area > 40 and avg > 4.5:
        ins = pg.buffer(-0.35, join_style=2)
        if isinstance(ins, Polygon) and not ins.is_empty and ins.area > 20:
            return {"kind": "flat", "parapet": 700, "inset": rings(ins.simplify(0.2, preserve_topology=True))}
    return {"kind": "flat"}


blds = []
nroof = {"gable": 0, "parapet": 0, "plain": 0}
for b in c["buildings"]:
    for pp in b["polys"]:
        try:
            pg = Polygon(pp["outer"], pp.get("inner", [])).buffer(0)
        except Exception:
            continue
        if pg.intersection(keep).area > 5:
            continue
        for pc in (pg.geoms if hasattr(pg, "geoms") else [pg]):
            q = pc.buffer(0).simplify(0.2, preserve_topology=True)
            if not isinstance(q, Polygon) or q.area < 6.0 or not q.is_valid:
                continue
            avg = max(3.0, b["h"] - (b.get("min") or 0))
            rf = roof_of(q, avg, hmax_of(pc, b["h"])) if not b.get("min") else {"kind": "flat"}
            nroof["gable" if rf["kind"] == "gable" else ("parapet" if rf.get("parapet") else "plain")] += 1
            blds.append({"rings": rings(q), "h": round(avg * 1000), "base": round((b.get("min") or 0) * 1000), "roof": rf})
roads = unary_union(polys(c["roads"])).difference(parcel)
paths = unary_union(polys(c["paths"])).difference(parcel).difference(roads)
green = unary_union(polys(c.get("green", [])) + polys(c.get("parks", []))).difference(parcel).difference(roads).difference(paths)
rail = unary_union([LineString(r["pts"]).buffer(1.8) for r in c.get("rail", [])]).difference(parcel)   # one track ~3.6 m of ballast
yard = unary_union(polys(c.get("railyard", []))).difference(parcel).difference(roads).difference(paths).difference(rail)
parking = unary_union(polys(c.get("parking", []))).difference(parcel).difference(roads).difference(paths).difference(rail).difference(green)
TREE_R = float(os.environ.get("TREE_R", "300"))     # city street trees only this close: thousands of RPC trees make Revit slow
types = [("Japanese Maple - 3.0 Meters", 3.0), ("Gray Birch - 3.1 Meters", 4.5),
         ("Honey Locust - 7.6 Meters", 7.0),
         ("Red Maple - 9 Meters", 9.5), ("Scarlet Oak - 12.5 Meters", 12.5)]
trees = []
for t in c["trees"]:
    if parcel.buffer(2).contains(Point(t["x"], t["y"])) or math.hypot(t["x"], t["y"]) > TREE_R:
        continue
    ty = min(types, key=lambda k: abs(k[1] - t["h"]))[0]
    trees.append({"x": M(t["x"], t["y"])[0], "y": M(t["x"], t["y"])[1], "type": ty})
R = c["radius"]
disc = Point(0, 0).buffer(R, 64)
roads = roads.intersection(disc); paths = paths.intersection(disc); green = green.intersection(disc); rail = rail.intersection(disc)
yard = yard.intersection(disc); parking = parking.intersection(disc).difference(yard)
ground_g = disc.difference(unary_union([parcel, roads, paths, green, rail, yard, parking]))
CROP = tuple(float(v) * 1000 for v in os.environ["CROP_M"].split(",")) if os.environ.get("CROP_M") else (0.75 * R * 1000, 0.6 * R * 1000)            # half width / height of the context plan, mm


def tiles(g, size=120.0):
    """cut a big area into grid tiles so each becomes a modest floor"""
    out = []
    n = int(math.ceil(R / size))
    for i in range(-n, n):
        for j in range(-n, n):
            t = g.intersection(box(i * size, j * size, (i + 1) * size, (j + 1) * size))
            if not t.is_empty:
                out.append(t)
    return out


def items(g, simp=0.25, min_area=4.0):
    """whole polygons (one floor each, no seams); tiles kept as the fallback if Revit refuses a big one"""
    out = []
    for p in (g.geoms if hasattr(g, "geoms") else [g]):
        q = p.buffer(0).simplify(simp, preserve_topology=True)
        for r in (q.geoms if hasattr(q, "geoms") else [q]):
            if isinstance(r, Polygon) and r.area >= min_area and r.is_valid:
                out.append({"rings": rings(r), "tiles": clean(tiles(r), simp, min_area)})
    return out


ground = items(ground_g, 0.4, 6)
labels = []
for name in sorted(set(r.get("name") for r in c["road_centres"] if r.get("name"))):
    from shapely.ops import linemerge
    lines = linemerge([LineString(r["pts"]) for r in c["road_centres"] if r.get("name") == name])
    lines = list(lines.geoms) if hasattr(lines, "geoms") else [lines]
    ln = max(lines, key=lambda l: l.length).intersection(disc.buffer(-40))
    if ln.is_empty or ln.length < 60:
        continue
    if ln.geom_type != "LineString":
        ln = max(ln.geoms, key=lambda l: l.length)
    f = None
    for clear in (45, 28):
        for f_ in (0.5, 0.4, 0.6, 0.3, 0.7, 0.2, 0.8, 0.12, 0.88):
            m = ln.interpolate(f_, normalized=True)
            mm_ = M(m.x, m.y)
            if parcel.distance(m) > clear and abs(mm_[0] - CX0) < CROP[0] - 30000 and abs(mm_[1] - CY0) < CROP[1] - 30000:
                f = f_
                break
        if f is not None:
            break
    if f is None:
        continue
    a = ln.interpolate(max(0, f - 0.04), normalized=True); b = ln.interpolate(min(1, f + 0.04), normalized=True)
    pa, pb = M(a.x, a.y), M(b.x, b.y)
    ang = math.degrees(math.atan2(pb[1] - pa[1], pb[0] - pa[0]))
    if ang > 90: ang -= 180
    if ang < -90: ang += 180
    labels.append({"name": name.upper(), "at": M(m.x, m.y), "deg": round(ang, 1)})
# ---- road markings, kept sparse: centre lines and crosswalks on the arterials only, stop lines elsewhere
ART = ("primary", "secondary")
MARK_R = 260.0
named = [r for r in c["road_centres"] if r.get("name") and r["class"] not in ("service", "footway", "path")]
node = {}
for r_ in named:
    for q in r_["pts"]:
        node.setdefault((round(q[0], 1), round(q[1], 1)), []).append(r_)
white, yellow = [], []
for (nx_, ny_), rs_ in node.items():
    names = set(r_["name"] for r_ in rs_)
    if len(names) < 2 or math.hypot(nx_, ny_) > MARK_R:
        continue
    art_here = any(r_["class"] in ART for r_ in rs_)
    for r_ in rs_:
        pts_ = r_["pts"]
        k = min(range(len(pts_)), key=lambda i: math.hypot(pts_[i][0] - nx_, pts_[i][1] - ny_))
        for j in (k - 1, k + 1):
            if not (0 <= j < len(pts_)):
                continue
            vx, vy = pts_[j][0] - nx_, pts_[j][1] - ny_
            L_ = math.hypot(vx, vy)
            if L_ < 6:
                continue
            vx, vy = vx / L_, vy / L_; ux, uy = -vy, vx
            w_leg = r_.get("width") or 6.6
            w_x = max((o.get("width") or 6.6) for o in rs_ if o["name"] != r_["name"])
            if art_here:            # zebra crosswalk across this leg
                d0 = w_x / 2 + 2.0
                t = -w_leg / 2 + 0.4
                while t <= w_leg / 2 - 0.4:
                    cx_, cy_ = nx_ + vx * (d0 + 1.5) + ux * t, ny_ + vy * (d0 + 1.5) + uy * t
                    white.append(Polygon([(cx_ - vx * 1.5 - ux * 0.22, cy_ - vy * 1.5 - uy * 0.22), (cx_ + vx * 1.5 - ux * 0.22, cy_ + vy * 1.5 - uy * 0.22),
                                          (cx_ + vx * 1.5 + ux * 0.22, cy_ + vy * 1.5 + uy * 0.22), (cx_ - vx * 1.5 + ux * 0.22, cy_ - vy * 1.5 + uy * 0.22)]))
                    t += 0.9
            elif r_["class"] not in ART:   # stop line on the incoming half of a local street
                d0 = w_x / 2 + 1.0
                a0 = (nx_ + vx * d0, ny_ + vy * d0)
                white.append(Polygon([(a0[0], a0[1]), (a0[0] + ux * w_leg / 2, a0[1] + uy * w_leg / 2),
                                      (a0[0] + ux * w_leg / 2 + vx * 0.4, a0[1] + uy * w_leg / 2 + vy * 0.4), (a0[0] + vx * 0.4, a0[1] + vy * 0.4)]))
for r_ in named:
    if r_["class"] in ART:
        ln = LineString(r_["pts"])
        for off in (0.12, -0.12):
            try:
                yellow.append(ln.parallel_offset(off, "left").buffer(0.05, cap_style=2))
            except Exception:
                pass
art_nodes = unary_union([Point(xy_).buffer(9.0) for xy_, rs_ in node.items() if len(set(r_["name"] for r_ in rs_)) >= 2])
road_surface = unary_union(polys(c["roads"]))
white_g = unary_union(white).intersection(road_surface).intersection(disc) if white else None
yellow_g = unary_union(yellow).difference(art_nodes).intersection(road_surface).intersection(disc) if yellow else None
markings = []
for kind, g in (("white", white_g), ("yellow", yellow_g)):
    if g is None:
        continue
    for q in (g.geoms if hasattr(g, "geoms") else [g]):
        if isinstance(q, Polygon) and q.area > 0.05:
            markings.append({"kind": kind, "rings": rings(q.simplify(0.02))})
print("MARKINGS|white %d yellow %d" % (sum(1 for m_ in markings if m_["kind"] == "white"), sum(1 for m_ in markings if m_["kind"] == "yellow")))
north = math.degrees(theta)
out = {"site": {"lat": lat0, "lon": lon0, "street": STREET, "frontage_m": round(w, 2), "depth_m": round(depth, 2),
                "parcel_area_m2": round(parcel.area), "rotation_deg": round(north, 2)},
       "lot": [M(*q) for q in pts], "parcel": rings(parcel)[0],
       "buildings": blds, "roads": items(roads), "paths": items(paths, 0.25, 2.0), "green": items(green),
       "rail": items(rail), "railyard": items(yard, 0.3, 6.0), "parking": items(parking, 0.25, 6.0),
       "ground": ground, "trees": trees, "labels": labels, "radius": R, "crop": CROP, "markings": markings,
       "attribution": c.get("attribution"),
       "front": {"name": STREET.upper()}, "centre_mm": [CX0, CY0],
       "max_h": max(b["h"] + b["base"] for b in blds) if blds else 0}
json.dump(out, open(OUT, "w", encoding="utf-8"))
print("CTX|frontage %.1f m, depth %.1f m, parcel %d m2, rotate %.1f deg | buildings %d roads %d paths %d green %d rail %d trees %d"
      % (w, depth, parcel.area, north, len(blds), len(out["roads"]), len(out["paths"]), len(out["green"]), len(out["rail"]), len(trees)))
print("LOT|" + json.dumps(out["lot"]))
print("ROOFS|%s" % nroof)
