# context_fetch.py: a context model's data for any place, from public sources (plain CPython: requests, shapely, PIL).
#   python context_fetch.py <lat> <lon> <radius_m> <out_dir> [toronto_open_dir]
# With a folder of City of Toronto open data (toronto_open.py reads it), the official layers replace OSM where they
# exist: 3D massing (every building, heights from LiDAR / developer models / site plans), edge of roadway (curb to
# curb), sidewalks (surveyed), street trees (species + trunk diameter). OSM stays for what the city files don't have
# (water, parks, rail, plaza paths, park trees) and anywhere outside Toronto.
# Writes <out_dir>/context.json for context_build.py (Rhino) and prints `CONTEXT|{summary}`.
#
# Sources (both open, both need attribution on anything published):
#   OpenStreetMap via the Overpass API: buildings and building:parts (3D parts), roads and paths, rail and tram,
#     water, green, parking, trees.            "(c) OpenStreetMap contributors", ODbL.
#   Terrain: Mapzen/Tilezen terrain tiles (Terrarium PNG, AWS open data), zoom 15. Sources per their docs (SRTM, CDEM
#     in Canada, NED in the US...): metres of accuracy, fine for a context model, not for grading.
# What is measured and what is assumed is kept apart, item by item:
#   building height: `height` tag (measured, as mapped) > `building:levels` x 3 m (levels) > nothing (assumed 6 m).
#   road width: `width` tag > `lanes` x 3.3 m (+ parking/cycle lanes not counted) > a default per road class (assumed).
#   tree size: `height` / `diameter_crown` tags > assumed 8 m tall, 6 m crown.
# Projection: local tangent plane at the centre (WGS84 radii); over a 1 km site the distortion is far below a cm.
import json, math, os, sys, time, io
import requests
from shapely.geometry import Polygon, LineString, Point, MultiPolygon
from shapely.ops import unary_union
from PIL import Image

lat0, lon0, R = float(sys.argv[1]), float(sys.argv[2]), float(sys.argv[3])
OUT = sys.argv[4]; os.makedirs(OUT, exist_ok=True)
TOR = sys.argv[5] if len(sys.argv) > 5 else None
t0 = time.time()
# ---------- projection
A, E2 = 6378137.0, 0.00669437999014
p0 = math.radians(lat0)
MR = A * (1 - E2) / (1 - E2 * math.sin(p0) ** 2) ** 1.5            # meridian radius
NR = A / math.sqrt(1 - E2 * math.sin(p0) ** 2)                      # prime vertical radius
def xy(lat, lon): return (math.radians(lon - lon0) * NR * math.cos(p0), math.radians(lat - lat0) * MR)
# ---------- OpenStreetMap
cache = os.path.join(OUT, "osm_%.5f_%.5f_%d.json" % (lat0, lon0, R))
if os.path.exists(cache):
    osm = json.load(open(cache, encoding="utf-8"))
else:
    r = int(R * 1.15)
    q = """[out:json][timeout:90];
(
  way["building"](around:{r},{la},{lo}); relation["building"](around:{r},{la},{lo});
  way["building:part"](around:{r},{la},{lo}); relation["building:part"](around:{r},{la},{lo});
  way["highway"](around:{r},{la},{lo}); way["area:highway"](around:{r},{la},{lo});
  way["railway"](around:{r},{la},{lo});
  way["natural"="water"](around:{r},{la},{lo}); relation["natural"="water"](around:{r},{la},{lo}); way["waterway"](around:{r},{la},{lo});
  way["leisure"~"park|garden|pitch|playground"](around:{r},{la},{lo}); way["landuse"~"grass|forest|meadow|village_green|recreation_ground"](around:{r},{la},{lo});
  way["natural"~"wood|scrub|grassland"](around:{r},{la},{lo});
  way["amenity"="parking"](around:{r},{la},{lo});
  way["landuse"="railway"](around:{r},{la},{lo}); relation["landuse"="railway"](around:{r},{la},{lo});
  node["natural"="tree"](around:{r},{la},{lo});
);
out body; >; out skel qt;""".format(r=r, la=lat0, lo=lon0)
    # the main Overpass server times out under load: try the public mirrors in turn
    osm, errs = None, []
    for url in ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter",
                "https://maps.mail.ru/osm/tools/overpass/api/interpreter"):
        try:
            res = requests.post(url, data={"data": q}, headers={"User-Agent": "atlas-context/0.1"}, timeout=120)
            res.raise_for_status(); osm = res.json(); break
        except Exception as ex:
            errs.append("%s: %s" % (url.split("/")[2], str(ex)[:80]))
    if osm is None: raise RuntimeError("no Overpass server answered: " + "; ".join(errs))
    json.dump(osm, open(cache, "w", encoding="utf-8"))
nodes = {e["id"]: (e["lat"], e["lon"]) for e in osm["elements"] if e["type"] == "node"}
ways = {e["id"]: e for e in osm["elements"] if e["type"] == "way"}
def wpts(w): return [xy(*nodes[n]) for n in w.get("nodes", []) if n in nodes]
clip = Point(0, 0).buffer(R, 64)
def clipped_lines(p):
    """a polyline cut to the site circle (lines past the edge are drawn to the edge only)"""
    g = LineString(p).intersection(clip)
    gs = [g] if isinstance(g, LineString) else [x for x in getattr(g, "geoms", []) if isinstance(x, LineString)]
    return [[[round(c, 2) for c in q] for q in x.coords] for x in gs if not x.is_empty and len(x.coords) >= 2]
def num(v):
    if v is None: return None
    s = str(v).strip().lower().replace(",", ".")
    try:
        if "'" in s or "ft" in s:                                   # feet (and inches)
            s2 = s.replace("ft", "'").replace('"', "")
            ft, _, inch = s2.partition("'")
            return float(ft or 0) * 0.3048 + (float(inch) * 0.0254 if inch.strip() else 0)
        return float(s.replace("m", "").split(";")[0].strip())
    except Exception:
        return None
# ---------- buildings: parts first (Simple 3D Buildings: an outline covered by parts is not drawn)
def rings_of(el):
    """outer and inner rings (local metres) of a way or a multipolygon relation"""
    if el["type"] == "way":
        p = wpts(el)
        return ([p], []) if len(p) >= 4 else ([], [])
    outs, ins = [], []
    # join member ways into rings
    for role in ("outer", "inner"):
        segs = [wpts(ways[m["ref"]]) for m in el.get("members", []) if m["type"] == "way" and m.get("role", "outer") == role and m["ref"] in ways]
        segs = [s for s in segs if len(s) >= 2]
        while segs:
            ring = segs.pop(0)
            changed = True
            while ring[0] != ring[-1] and changed:
                changed = False
                for i, s in enumerate(segs):
                    if s[0] == ring[-1]: ring += s[1:]
                    elif s[-1] == ring[-1]: ring += s[::-1][1:]
                    elif s[-1] == ring[0]: ring = s + ring[1:]
                    elif s[0] == ring[0]: ring = s[::-1] + ring[1:]
                    else: continue
                    segs.pop(i); changed = True; break
            if len(ring) >= 4 and ring[0] == ring[-1]: (outs if role == "outer" else ins).append(ring)
    return outs, ins
items = [e for e in osm["elements"] if e["type"] in ("way", "relation") and ("building" in e.get("tags", {}) or "building:part" in e.get("tags", {}))]
parts, outlines = [], []
for e in items:
    tg = e["tags"]
    outs, ins = rings_of(e)
    for o in outs:
        try:
            pg = Polygon(o, [i for i in ins if Polygon(o).contains(Polygon(i))]).buffer(0)
        except Exception:
            continue
        if pg.is_empty or not pg.intersects(clip): continue
        (parts if "building:part" in tg and tg.get("building:part") not in ("no",) else outlines).append((e, pg))
buildings, n_hidden_outlines = [], 0
part_union = unary_union([pg for _, pg in parts]) if parts else None
def height_of(tg):
    h, mh = num(tg.get("height")), num(tg.get("min_height"))
    lv, mlv = num(tg.get("building:levels")), num(tg.get("building:min_level"))
    rl = num(tg.get("roof:levels")) or 0
    if h is not None: src = "height"
    elif lv is not None: h, src = (lv + rl) * 3.0, "levels"
    else: h, src = 6.0, "assumed"
    if mh is None and mlv is not None: mh = mlv * 3.0
    return h, (mh or 0.0), src
for e, pg in outlines:
    # an outline mostly covered by its parts is the 2D outline of a 3D building: draw the parts instead
    if part_union is not None and pg.intersection(part_union).area > 0.5 * pg.area:
        n_hidden_outlines += 1; continue
    h, mh, src = height_of(e["tags"]); buildings.append((e, pg, h, mh, src, "building"))
for e, pg in parts:
    h, mh, src = height_of(e["tags"]); buildings.append((e, pg, h, mh, src, "part"))
def poly_json(pg):
    # intersections can return collections with stray lines and points: keep the polygons only
    pgs = [pg] if isinstance(pg, Polygon) else [g for g in getattr(pg, "geoms", []) if isinstance(g, Polygon)]
    return [{"outer": [list(map(lambda c: round(c, 3), p)) for p in g.exterior.coords],
             "inner": [[list(map(lambda c: round(c, 3), p)) for p in r.coords] for r in g.interiors]} for g in pgs if not g.is_empty]
# ---------- roads and paths
ROAD = {"motorway": 14, "trunk": 12, "primary": 12, "secondary": 10, "tertiary": 9, "unclassified": 7, "residential": 7,
        "living_street": 6, "service": 4.5, "motorway_link": 6, "trunk_link": 6, "primary_link": 6, "secondary_link": 6,
        "tertiary_link": 6, "busway": 7, "road": 7}
PATH = {"footway": 2.0, "pedestrian": 4.0, "cycleway": 2.0, "path": 2.0, "steps": 2.0, "track": 3.0, "bridleway": 2.0}
carriage, paths, centre, skipped = [], [], [], {"tunnel": 0, "construction": 0, "underground_layer": 0}
width_src = {"width": 0, "lanes": 0, "assumed": 0}
for w in ways.values():
    tg = w.get("tags", {}); hw = tg.get("highway")
    if not hw: continue
    if tg.get("tunnel") in ("yes", "building_passage") or tg.get("covered") == "yes":
        skipped["tunnel"] += 1; continue
    if num(tg.get("layer")) is not None and num(tg.get("layer")) < 0: skipped["underground_layer"] += 1; continue
    if hw in ("construction", "proposed"): skipped["construction"] += 1; continue
    p = wpts(w)
    if len(p) < 2: continue
    is_area = tg.get("area") == "yes" and p[0] == p[-1] and len(p) >= 4
    if hw in ROAD:
        wd = num(tg.get("width"))
        if wd: width_src["width"] += 1
        elif num(tg.get("lanes")): wd = num(tg.get("lanes")) * 3.3; width_src["lanes"] += 1
        else: wd = ROAD[hw]; width_src["assumed"] += 1
        geom = Polygon(p) if is_area else LineString(p).buffer(wd / 2, cap_style=2, join_style=2)
        carriage.append(geom)
        for seg in clipped_lines(p):
            centre.append({"class": hw, "pts": seg, "width": round(wd, 2), "bridge": tg.get("bridge") == "yes", "name": tg.get("name", "")})
    elif hw in PATH:
        wd = num(tg.get("width")) or PATH[hw]
        geom = Polygon(p).buffer(0) if is_area else LineString(p).buffer(wd / 2, cap_style=1)
        paths.append((hw, geom))
# pedestrian / road areas drawn as areas (area:highway)
for w in ways.values():
    tg = w.get("tags", {})
    if "area:highway" in tg:
        p = wpts(w)
        if len(p) >= 4 and p[0] == p[-1]:
            (carriage if tg["area:highway"] in ROAD else []).append(Polygon(p).buffer(0))
road_surf = unary_union(carriage).intersection(clip) if carriage else Polygon()
path_surf = unary_union([g for _, g in paths]).difference(road_surf).intersection(clip) if paths else Polygon()
# ---------- rail, water, green, parking, trees
rail = []
for w in ways.values():
    tg = w.get("tags", {}); rw = tg.get("railway")
    if not rw or rw in ("platform", "construction", "proposed", "abandoned", "disused", "razed"): continue
    if tg.get("tunnel") == "yes" or (num(tg.get("layer")) or 0) < 0 or rw == "subway":
        skipped["tunnel"] += 1; continue
    p = wpts(w)
    if len(p) >= 2:
        for seg in clipped_lines(p): rail.append({"class": rw, "pts": seg})
def areas(pred):
    out = []
    for e in osm["elements"]:
        if e["type"] not in ("way", "relation") or not pred(e.get("tags", {})): continue
        outs, ins = rings_of(e)
        for o in outs:
            try: pg = Polygon(o, [i for i in ins if Polygon(o).contains(Polygon(i))]).buffer(0)
            except Exception: continue
            if not pg.is_empty: out.append(pg)
    return unary_union(out).intersection(clip) if out else Polygon()
water = areas(lambda t: t.get("natural") == "water")
green = areas(lambda t: t.get("leisure") in ("garden", "pitch", "playground") or t.get("landuse") in ("grass", "forest", "meadow", "village_green", "recreation_ground") or t.get("natural") in ("wood", "scrub", "grassland"))
parks = areas(lambda t: t.get("leisure") == "park")                  # outline only: a park polygon covers its plazas too
parking = areas(lambda t: t.get("amenity") == "parking")
railyard = areas(lambda t: t.get("landuse") == "railway")
trees, tree_src = [], {"tagged": 0, "assumed": 0}
for e in osm["elements"]:
    if e["type"] == "node" and e.get("tags", {}).get("natural") == "tree":
        x, y = xy(e["lat"], e["lon"])
        if x * x + y * y > R * R: continue
        h, cd = num(e["tags"].get("height")), num(e["tags"].get("diameter_crown"))
        tree_src["tagged" if h or cd else "assumed"] += 1
        trees.append({"x": round(x, 2), "y": round(y, 2), "h": h or 8.0, "crown": cd or 6.0, "measured": bool(h or cd)})
# ---------- terrain (Terrarium tiles, zoom 15) on a 10 m grid
Z = 15
def tile_of(lat, lon):
    n = 2 ** Z; xt = (lon + 180) / 360 * n; yt = (1 - math.asinh(math.tan(math.radians(lat))) / math.pi) / 2 * n
    return xt, yt
tiles = {}
def elev(lat, lon):
    xt, yt = tile_of(lat, lon); tx, ty = int(xt), int(yt)
    if (tx, ty) not in tiles:
        url = "https://s3.amazonaws.com/elevation-tiles-prod/terrarium/%d/%d/%d.png" % (Z, tx, ty)
        tiles[(tx, ty)] = Image.open(io.BytesIO(requests.get(url, timeout=30).content)).convert("RGB")
    im = tiles[(tx, ty)]; px, py = min(255, int((xt - tx) * 256)), min(255, int((yt - ty) * 256))
    r, g, b = im.getpixel((px, py)); return r * 256 + g + b / 256.0 - 32768
STEP = 10.0
n = int(math.ceil((R + 20) / STEP))
grid = []
for j in range(-n, n + 1):
    row = []
    for i in range(-n, n + 1):
        x, y = i * STEP, j * STEP
        la = lat0 + math.degrees(y / MR); lo = lon0 + math.degrees(x / (NR * math.cos(p0)))
        row.append(round(elev(la, lo), 2))
    grid.append(row)
z0 = grid[n][n]                                                     # heights relative to the centre's ground
grid = [[round(v - z0, 2) for v in row] for row in grid]
# ---------- City of Toronto open data, when given: replaces OSM buildings, roads, sidewalks and street trees
sources = {"buildings": "OpenStreetMap", "roads": "OpenStreetMap (widths from tags or class defaults)", "sidewalks": "OpenStreetMap paths", "trees": "OpenStreetMap"}
tor_stats = None
if TOR:
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from toronto_open import shp_query, gpkg_query
    dlat = (R * 1.2) / MR * 180 / math.pi; dlon = (R * 1.2) / (NR * math.cos(p0)) * 180 / math.pi
    box = (lon0 - dlon, lat0 - dlat, lon0 + dlon, lat0 + dlat)
    def local(g):
        from shapely.ops import transform
        return transform(lambda lo, la, z=None: xy(la, lo), g)
    mz = [f for f in os.listdir(TOR) if f.lower().startswith("massing") and f.lower().endswith(".zip")]
    tor_stats = {"massing_file": mz[0] if mz else None}
    if mz:
        M = shp_query(os.path.join(TOR, sorted(mz)[-1]), *box)
        # the file has exact duplicate records (same footprint, same height): keep one
        _seen, _dup = set(), 0
        def _new(g, a):
            global _dup
            k = (round(g.centroid.x, 7), round(g.centroid.y, 7), a.get("AVG_HEIGHT"), a.get("MAX_HEIGHT"))
            if k in _seen: _dup += 1; return False
            _seen.add(k); return True
        M = [(g, a) for g, a in M if _new(g, a)]
        # SURF_ELEV is not a base to stand parts on: 55 parts here carry a constant 130.1 m (38 m above the 92 m
        # ground) while their AVG_HEIGHT already matches the full tower height in OSM (205 vs 207 m, 183-186 vs 196 m).
        # Every part goes up from the ground; repeated SURF_ELEV values are dropped from the terrain check.
        from collections import Counter as _Cn
        _rep = {v for v, c in _Cn(a.get("SURF_ELEV") for _, a in M).items() if v and c >= 5}
        nb = []
        for g, a in M:
            h = a.get("AVG_HEIGHT") or a.get("MAX_HEIGHT") or 0      # some records carry the height in AVG only
            if h <= 0: continue
            lg = local(g).buffer(0)
            if lg.is_empty or not lg.intersects(clip): continue
            nb.append((lg, h, a.get("HEIGHT_SRC") or "unknown", a.get("SURF_ELEV") if a.get("SURF_ELEV") not in _rep else None))
        if nb:
            buildings = [({"type": "massing", "id": i, "tags": {"name": ""}}, g, h, 0.0, "city: " + src, "massing") for i, (g, h, src, _) in enumerate(nb)]
            sources["buildings"] = "City of Toronto 3D Massing (%s)" % sorted(mz)[-1]
            tor_stats["buildings"] = len(nb); tor_stats["duplicates_dropped"] = _dup; tor_stats["surf_elev_values_left_out_of_terrain_check"] = len(_rep)
            # terrain check: the massing carries the LiDAR ground elevation (SURF_ELEV, m above sea level) per building
            tor_stats["ground_check"] = [(round(g.centroid.x, 1), round(g.centroid.y, 1), se) for g, h, src, se in nb if se]
    er = os.path.join(TOR, "edge_of_roadway_4326.gpkg")
    if os.path.exists(er):
        E = gpkg_query(er, *box, cols=("SUBTYPE_DESC",))
        if E:
            road_surf = unary_union([local(g).buffer(0) for g, a in E]).intersection(clip)
            sources["roads"] = "City of Toronto topographic mapping: edge of roadway (curb to curb, from aerial photography)"
            tor_stats["road_polygons"] = len(E)
    sw = os.path.join(TOR, "sidewalks_4326.gpkg")
    if os.path.exists(sw):
        Sd = gpkg_query(sw, *box, cols=("SUBTYPE_DESC",))
        if Sd:
            side = unary_union([local(g).buffer(0) for g, a in Sd]).difference(road_surf).intersection(clip)
            path_surf = unary_union([path_surf, side]).difference(road_surf)
            sources["sidewalks"] = "City of Toronto topographic mapping: physical area of sidewalks, plus OSM paths elsewhere"
            tor_stats["sidewalk_polygons"] = len(Sd)
    st = os.path.join(TOR, "street_trees_4326.gpkg")
    if os.path.exists(st):
        Tr = gpkg_query(st, *box, cols=("COMMON_NAME", "DBH_TRUNK"))
        city = []
        for g, a in Tr:
            pts = [g] if g.geom_type == "Point" else list(g.geoms)
            for q in pts:
                x, y = xy(q.y, q.x)
                if x * x + y * y > R * R: continue
                d = a.get("DBH_TRUNK") or 0
                # crown and height from trunk diameter: a rough generic ratio, not species-specific (flagged as estimated)
                city.append({"x": round(x, 2), "y": round(y, 2), "h": round(min(25.0, max(4.0, 4 + 0.25 * d)), 1) if d else 8.0,
                             "crown": round(min(14.0, max(2.0, 1.5 + 0.12 * d)), 1) if d else 6.0, "measured": False,
                             "estimated": bool(d), "species": a.get("COMMON_NAME") or "", "dbh_cm": d})
        # OSM trees not standing on a city street tree (parks, plazas) stay, with their assumed size
        keep = [t for t in trees if all((t["x"] - c["x"]) ** 2 + (t["y"] - c["y"]) ** 2 > 9 for c in city)]
        trees = city + keep
        tree_src = {"city street trees (size estimated from trunk diameter)": sum(1 for c in city if c["estimated"]),
                    "city street trees (no diameter, size assumed)": sum(1 for c in city if not c["estimated"]),
                    "OSM (parks, plazas; size assumed)": len(keep)}
        sources["trees"] = "City of Toronto street tree data (road allowance) + OSM elsewhere"
# ---------- out
bjson = []
for e, pg, h, mh, src, kind in buildings:
    if h <= mh: continue
    tg = e["tags"]
    bjson.append({"id": "%s/%d" % (e["type"], e["id"]), "kind": kind, "h": round(h, 2), "min": round(mh, 2), "src": src,
                  "name": tg.get("name", ""), "polys": poly_json(pg)})        # whole: a building cut at the circle reads as a curved tower
from collections import Counter as _C
src_count = dict(_C(b["src"] for b in bjson))
info = {"ok": True, "centre": [lat0, lon0], "radius": R, "z0_m": round(z0, 2), "terrain": {"step": STEP, "n": n, "grid": grid},
        "buildings": bjson, "roads": poly_json(road_surf), "road_centres": centre, "paths": poly_json(path_surf),
        "rail": rail, "water": poly_json(water), "green": poly_json(green), "parks": poly_json(parks), "parking": poly_json(parking), "railyard": poly_json(railyard),
        "trees": trees,
        "stats": {"buildings": len(bjson), "outlines_hidden_by_parts": n_hidden_outlines, "height_source": src_count,
                  "road_width_source": width_src, "skipped": skipped, "trees": tree_src, "road_area_m2": round(road_surf.area),
                  "path_area_m2": round(path_surf.area), "terrain_relief_m": round(max(max(r) for r in grid) - min(min(r) for r in grid), 1),
                  "tiles": len(tiles), "s": round(time.time() - t0, 1)},
        "sources": sources, "toronto": {k: v for k, v in (tor_stats or {}).items() if k != "ground_check"},
        "attribution": "Map data (c) OpenStreetMap contributors (ODbL). Terrain: Mapzen/Tilezen terrain tiles (AWS open data)."
                       + (" Contains information licensed under the Open Government Licence - Toronto." if tor_stats else "")}
# terrain check against the city's LiDAR ground under each building (relative to the centre, as the grid is)
if tor_stats and tor_stats.get("ground_check"):
    gc = tor_stats["ground_check"]
    def gz(x, y):
        fi, fj = x / STEP + n, y / STEP + n
        i, j = max(0, min(2 * n - 1, int(fi))), max(0, min(2 * n - 1, int(fj)))
        u, v = min(1, max(0, fi - i)), min(1, max(0, fj - j))
        a, b, c, d = grid[j][i], grid[j][i + 1], grid[j + 1][i], grid[j + 1][i + 1]
        return (a * (1 - u) + b * u) * (1 - v) + (c * (1 - u) + d * u) * v
    inside = [(x, y, se) for x, y, se in gc if x * x + y * y < R * R]
    # the LiDAR values are above sea level; compare shapes (subtract each set's own mean)
    import statistics
    lid = [se for _, _, se in inside]; ter = [gz(x, y) for x, y, _ in inside]
    if len(lid) > 5:
        ml, mt = statistics.mean(lid), statistics.mean(ter)
        diffs = sorted(abs((t - mt) - (l - ml)) for l, t in zip(lid, ter))
        info["stats"]["terrain_vs_city_lidar"] = {"buildings": len(diffs), "median_abs_m": round(diffs[len(diffs) // 2], 2),
                                                 "p90_abs_m": round(diffs[int(len(diffs) * 0.9)], 2), "lidar_relief_m": round(max(lid) - min(lid), 1)}
json.dump(info, open(os.path.join(OUT, "context.json"), "w", encoding="utf-8"))
print("CONTEXT|" + json.dumps(info["stats"]))
