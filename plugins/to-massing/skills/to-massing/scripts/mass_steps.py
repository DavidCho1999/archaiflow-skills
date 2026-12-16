"""How the building got its shape, in six panels, from the Revit model (plain CPython: shapely, numpy).
    python mass_steps.py <mesh.json> <model.json> <out_dir> [--style white|colour|line] [--az 225] [--el 30] [--name ...]

A reading of the final form, not the design history:
  1 Block     the bounding box of every floor's outline, to the highest wall top
  2 Carve     the outline in plan: what the block loses (courtyards, notches) is shown taken out
  3 Step      floor by floor: each level band keeps only the outline its walls enclose at that height
  4 Roof      the model's own roofs on the stepped mass
  5 Openings  the model's walls with their openings, windows, doors, curtain panels
  6 Final     the whole model above grade
Panels 1 to 4 are drawn from the walls' plan outlines (dump_model.py); 5 and 6 from the model's triangles (mass_export.py).
Check: panel 4's silhouette against panel 6's (same camera), as intersection over union.
Writes: one SVG per panel (A3 page coordinates, for Illustrator's section_sheet.jsx), section.json (the layer list),
a contact sheet PNG and steps.json.
"""
import argparse, json, math, os, sys
import numpy as np
from shapely.geometry import Polygon, LineString, MultiPolygon, box, Point
from shapely.ops import unary_union

ap = argparse.ArgumentParser()
ap.add_argument("mesh"); ap.add_argument("model"); ap.add_argument("out")
ap.add_argument("--style", default="white", choices=["white", "colour", "line"])
ap.add_argument("--az", type=float, default=225.0)        # camera direction you look FROM, degrees clockwise from north
ap.add_argument("--el", type=float, default=30.0)
ap.add_argument("--name", default="")
A = ap.parse_args()
os.makedirs(A.out, exist_ok=True)
MESH = json.load(open(A.mesh, encoding="utf-8"))
MODEL = json.load(open(A.model, encoding="utf-8"))
NAME = A.name or MESH.get("title", "Model")

# ---------------------------------------------------------------- ground, levels, outlines per band
levels = sorted(MODEL["levels"], key=lambda l: l["elev"])
walls = [w for w in MODEL["walls"] if w.get("z0") is not None and (not w.get("design_option") or "<primary>" in w["design_option"])
         and w["kind"] in ("Basic", "Curtain", "Stacked") and w["z1"] - w["z0"] > 1.2]
ground = min(w["z0"] for w in walls if w["z1"] - w["z0"] > 2.0)
ground = max([l["elev"] for l in levels if l["elev"] <= ground + 0.3] or [ground])
top_wall = max(w["z1"] for w in walls)


def polys_of(g):
    return [g] if g.geom_type == "Polygon" else [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon"]


def outline_at(z):
    """the plan outline enclosed by the walls standing at height z (their plan bodies unioned, holes filled)"""
    bodies = []
    for w in walls:
        if not (w["z0"] - 0.01 <= z <= w["z1"] + 0.01):
            continue
        pts = [(p[0], p[1]) for p in w["curve"]]
        if len(pts) < 2 or LineString(pts).length < 0.05:
            continue
        bodies.append(LineString(pts).buffer(max(w["width"], 0.05) / 2, cap_style="square", join_style="mitre"))
    if not bodies:
        return Polygon()
    u = unary_union(bodies).buffer(0.05).buffer(-0.05)
    shells = [Polygon(g.exterior) for g in (u.geoms if u.geom_type == "MultiPolygon" else [u])]
    # a lone wall running up past the others (a gable end, a parapet) is a strip, not a volume: keep shapes at least 1 m thick
    opened = []
    for sh in shells:                    # opening by 0.5 m: strips go, rooms and turrets stay (corners kept square)
        o = sh.buffer(-0.5, join_style="mitre").buffer(0.5, join_style="mitre").intersection(sh)
        opened += [q for q in (o.geoms if o.geom_type in ("MultiPolygon", "GeometryCollection") else [o]) if q.geom_type == "Polygon"]
    shells = [s.simplify(0.05) for s in opened if s.area > 4.0]
    return unary_union(shells) if shells else Polygon()


edges = sorted(set([round(l["elev"], 3) for l in levels if ground - 0.01 <= l["elev"] < top_wall - 0.3] + [round(ground, 3)]))
edges.append(round(top_wall, 3))
bands = []
for a, b in zip(edges[:-1], edges[1:]):
    if b - a < 0.4:
        continue
    fp = outline_at((a + b) / 2)
    if fp.is_empty:
        continue
    # a band's walls may stop below its top (a lower wing): its own top is the most common wall top inside
    tops = [w["z1"] for w in walls if w["z0"] <= (a + b) / 2 <= w["z1"]]
    if bands and bands[-1]["fp"].symmetric_difference(fp).area < 0.03 * fp.area:
        bands[-1]["z1"] = b
        continue
    bands.append({"z0": a, "z1": b, "fp": fp})
def sym(a, b):
    return a.symmetric_difference(b).area / max(a.area, b.area, 1e-6)


changed = True
while changed and len(bands) > 1:
    changed = False
    for i, b in enumerate(bands):
        if b["z1"] - b["z0"] < 2.4:
            j = i - 1 if i > 0 else i + 1
            o = bands[j]
            keep = b["fp"] if (b["z1"] - b["z0"]) > (o["z1"] - o["z0"]) else o["fp"]
            bands[min(i, j)] = {"z0": min(b["z0"], o["z0"]), "z1": max(b["z1"], o["z1"]), "fp": keep}
            del bands[max(i, j)]
            changed = True
            break
    if not changed:
        for i in range(len(bands) - 1):
            if sym(bands[i]["fp"], bands[i + 1]["fp"]) < 0.08:
                bands[i] = {"z0": bands[i]["z0"], "z1": bands[i + 1]["z1"], "fp": bands[i]["fp"]}
                del bands[i + 1]
                changed = True
                break
while len(bands) > 5:      # the two most alike neighbours become one
    i = min(range(len(bands) - 1), key=lambda k: sym(bands[k]["fp"], bands[k + 1]["fp"]))
    bands[i] = {"z0": bands[i]["z0"], "z1": bands[i + 1]["z1"], "fp": bands[i]["fp"]}
    del bands[i + 1]
# reel copy 12-16: a top band smaller than 8 % of the biggest one is a gable end or chimney, not a floor; the roof panel shows it
while len(bands) > 1 and bands[-1]["fp"].area < 0.08 * max(b["fp"].area for b in bands):
    del bands[-1]


def chunky(g, r=1.0, min_area=15.0):
    """the parts of a shape at least 2r wide and min_area big (slivers between walls are not a carve)"""
    o = g.buffer(-r, join_style="mitre").buffer(r, join_style="mitre").intersection(g)
    return [q for q in polys_of(o) if q.area >= min_area]


all_fp = unary_union([b["fp"] for b in bands])
block = box(*all_fp.bounds)
H_BLOCK = max(b["z1"] for b in bands)

# ---------------------------------------------------------------- camera
az, el = math.radians(A.az), math.radians(A.el)
view = np.array([math.sin(az) * math.cos(el), math.cos(az) * math.cos(el), math.sin(el)])   # from target toward the eye
right = np.cross(np.array([0.0, 0.0, 1.0]), view)
right /= np.linalg.norm(right)
up = np.cross(view, right)
up /= np.linalg.norm(up)


def P(p):
    v = np.array(p, dtype=float)
    return (float(v @ right), float(v @ up))


def depth(p):
    return float(np.array(p, dtype=float) @ view)          # bigger = nearer the eye


def prism_faces(poly, z0, z1):
    """(points3d, normal) for the walls and top of a vertical prism over a polygon (with holes)"""
    faces = []
    rings = [poly.exterior] + list(poly.interiors)
    for k, ring in enumerate(rings):
        c = list(ring.coords)
        for (x0, y0), (x1, y1) in zip(c[:-1], c[1:]):
            n = np.array([y1 - y0, -(x1 - x0), 0.0])
            L = np.linalg.norm(n)
            if L < 1e-6:
                continue
            n /= L
            if (k == 0) != (Polygon(ring).exterior.is_ccw):       # outward normal: flip for cw outer / ccw holes
                n = -n
            faces.append(([(x0, y0, z0), (x1, y1, z0), (x1, y1, z1), (x0, y0, z1)], n))
    faces.append(([(x, y, z1) for x, y in poly.exterior.coords[:-1]], np.array([0, 0, 1.0]), [[(x, y, z1) for x, y in r.coords[:-1]] for r in poly.interiors]))
    return faces


def polys_of(g):
    return [g] if g.geom_type == "Polygon" else [q for q in getattr(g, "geoms", []) if q.geom_type == "Polygon"]


SUN = np.array([-0.45, 0.35, 0.82]); SUN /= np.linalg.norm(SUN)
STYLE = A.style
BAND_COL = ["#e9c46a", "#8ab17d", "#2a9d8f", "#e76f51", "#9c89b8", "#f4a261"]


def shade(n, base=(1.0, 1.0, 1.0)):
    k = 0.62 + 0.38 * max(0.0, float(np.dot(n, SUN)))
    return "#%02x%02x%02x" % tuple(int(255 * min(1, c * k)) for c in base)


def hex2rgb(h):
    h = h.lstrip("#"); return tuple(int(h[i:i + 2], 16) / 255 for i in (0, 2, 4))


def solid_items(prisms, tint=None, tops=True):
    """drawable faces (2d polygon, depth, fill, stroke) for prisms [(poly, z0, z1, colour)], back faces dropped"""
    items = []
    for poly, z0, z1, col in prisms:
        for pp in polys_of(poly):
            for f in prism_faces(pp, z0, z1):
                pts3, n = f[0], f[1]
                if not tops and n[2] > 0.5:
                    continue
                if float(np.dot(n, view)) <= 1e-6:
                    continue
                base = (1, 1, 1) if STYLE != "colour" else hex2rgb(col or "#dddddd")
                if STYLE == "line":
                    fill = "#ffffff" if not tint else tint
                else:
                    fill = shade(n, base)
                holes = [[P(q) for q in h] for h in (f[2] if len(f) > 2 else [])]
                items.append({"pts": [P(q) for q in pts3], "holes": holes, "d": sum(depth(q) for q in pts3) / len(pts3), "fill": fill, "stroke": "#1d2127", "w": 0.6})
    return items


NEAR = None
KEPT = {}


def mesh_items(kinds, colours):
    global NEAR
    if NEAR is None:
        NEAR = all_fp.buffer(1.5)
    items = []
    for e in MESH["elements"]:
        if e["kind"] not in kinds:
            continue
        if e["kind"] == "wall" and not e.get("ext", True):
            continue
        if e["kind"] in ("door", "window"):
            c = Point(sum(p[0] for t in e["tris"] for p in t) / (3 * len(e["tris"])), sum(p[1] for t in e["tris"] for p in t) / (3 * len(e["tris"])))
            if all_fp.exterior.distance(c) > 0.6 if all_fp.geom_type == "Polygon" else min(g.exterior.distance(c) for g in all_fp.geoms) > 0.6:
                continue
        if e["kind"] in ("floor", "column"):
            cs = [Point(sum(p[0] for p in t) / 3, sum(p[1] for p in t) / 3) for t in e["tris"][:40]]
            if not cs or sum(NEAR.contains(c) for c in cs) < 0.8 * len(cs):
                continue
        col = colours.get(e["kind"], "#ffffff")
        KEPT.setdefault(e["kind"], set()).add(e["id"])
        for t in e["tris"]:
            if max(p[2] for p in t) < ground - 0.05:
                continue
            a, b, c = (np.array(p) for p in t)
            n = np.cross(b - a, c - a)
            L = np.linalg.norm(n)
            if L < 1e-9:
                continue
            n /= L
            if float(np.dot(n, view)) <= 0:
                continue
            base = hex2rgb(col)
            items.append({"pts": [P(p) for p in t], "holes": [], "d": sum(depth(p) for p in t) / 3, "fill": shade(n, base) if STYLE != "line" else col, "stroke": None, "w": 0})
    return items


def silhouette(items):
    return unary_union([Polygon(i["pts"]).buffer(0) for i in items if len(i["pts"]) >= 3])


# ---------------------------------------------------------------- the six steps
steps = []
removed = block.difference(all_fp)
steps.append({"key": "block", "title": "Block", "text": "The box around every floor, %.1f m tall" % (H_BLOCK - ground),
              "items": solid_items([(block, ground, H_BLOCK, BAND_COL[0])]), "ghost": [], "arrows": []})
carve_items = solid_items([(all_fp, ground, H_BLOCK, BAND_COL[0])])
ghost = []
for q in chunky(removed):
    for f in prism_faces(q, ground, H_BLOCK):
        ghost.append([P(p) for p in f[0]])
arrows = []
for q in sorted(chunky(removed), key=lambda g: -g.area)[:4]:
    c = q.representative_point()
    arrows.append((P((c.x, c.y, H_BLOCK + 0.2)), P((c.x, c.y, H_BLOCK + 3.0))))
steps.append({"key": "carve", "title": "Carve", "text": ("Take out what is not floor: %.0f m² of the box" % sum(q.area for q in chunky(removed))) if chunky(removed) else "Nothing to carve: the floors fill their box",
              "items": carve_items, "ghost": ghost, "arrows": arrows})
band_prisms = [(b["fp"], b["z0"], b["z1"], BAND_COL[k % len(BAND_COL)]) for k, b in enumerate(bands)]
gone = []
arrows = []
for k, b in enumerate(bands):
    lost = all_fp.difference(b["fp"])
    if lost.area > 1 and b["z0"] > ground + 0.01:
        for q in chunky(lost, 1.0, 20.0):
            for f in prism_faces(q, b["z0"], b["z1"]):
                gone.append([P(p) for p in f[0]])
            c = q.representative_point()
            if q.area > 6:
                arrows.append((P((c.x, c.y, b["z1"] + 1.6)), P((c.x, c.y, b["z0"] + 0.15))))
step_text = ("%d height bands from the levels: " % len(bands)) + ", ".join("%.1f m" % (b["z1"] - ground) for b in bands)
steps.append({"key": "step", "title": "Step", "text": step_text if len(bands) > 1 else "One floor: the walls stop at %.1f m" % (bands[0]["z1"] - ground),
              "items": solid_items(band_prisms), "ghost": gone, "arrows": arrows[:5]})
roof_items = mesh_items({"roof"}, {"roof": "#c8664a" if STYLE != "line" else "#f2c9b8"})
steps.append({"key": "roof", "title": "Roof", "text": "The model's %d roofs on top, up to %.1f m" % (len([e for e in MESH["elements"] if e["kind"] == "roof"]), max(p[2] for e in MESH["elements"] if e["kind"] == "roof" for t in e["tris"] for p in t) - ground) if roof_items else "Flat: no pitched roofs in the model",
              "items": solid_items(band_prisms, tops=not roof_items) + roof_items, "ghost": [], "arrows": []})
WALLC = {"wall": "#f3efe6", "panel": "#9cc3dd", "mullion": "#4b5563", "window": "#5b7fa6", "door": "#8a5a3c", "roof": "#c8664a", "floor": "#d8d4cc", "column": "#d8d4cc"}
open_items = mesh_items({"wall", "panel", "mullion", "window", "door", "column"}, WALLC)
steps.append({"key": "openings", "title": "Openings", "text": "The outside walls as modelled: %d windows, %d doors%s" % (
    len(KEPT.get("window", ())), len(KEPT.get("door", ())), (", %d glass panels" % len(KEPT.get("panel", ()))) if KEPT.get("panel") else ""),
              "items": open_items, "ghost": [], "arrows": []})
final_items = mesh_items({"wall", "panel", "mullion", "window", "door", "column", "roof", "floor"}, WALLC)
steps.append({"key": "final", "title": "Final", "text": "%s as modelled" % NAME, "items": final_items, "ghost": [], "arrows": []})

# check: the stepped mass with roofs against the model, as seen
s4 = silhouette(steps[3]["items"]); s6 = silhouette(final_items)
iou = s4.intersection(s6).area / s4.union(s6).area if not s6.is_empty else 0
s3 = silhouette(steps[2]["items"]); s5 = silhouette(open_items)
iou35 = s3.intersection(s5).area / s3.union(s5).area if not s5.is_empty else 0

# ---------------------------------------------------------------- page layout: A3 landscape, 3 x 2 panels
W, H = 1190.55, 841.89
M_L, M_T, GAPX, GAPY = 46, 92, 22, 44
PW = (W - 2 * M_L - 2 * GAPX) / 3
PH = (H - M_T - 70 - GAPY) / 2
allpts = [p for s in steps for it in s["items"] for p in it["pts"]] + [p for s in steps for g in s["ghost"] for p in g] + [p for s in steps for a in s["arrows"] for p in a]
xs = [p[0] for p in allpts]; ys = [p[1] for p in allpts]
ext_x, ext_y = max(xs) - min(xs), max(ys) - min(ys)
scale = min((PW - 30) / ext_x, (PH - 70) / ext_y)
cx0, cy0 = (max(xs) + min(xs)) / 2, (max(ys) + min(ys)) / 2


def place(k, p):
    col, row = k % 3, k // 3
    ox = M_L + col * (PW + GAPX) + PW / 2
    oy = M_T + row * (PH + GAPY) + PH / 2 + 12
    return (ox + (p[0] - cx0) * scale, oy - (p[1] - cy0) * scale)


def fmt(v):
    return ("%.2f" % v).rstrip("0").rstrip(".")


def d_of(pts):
    return "M" + " L".join("%s,%s" % (fmt(x), fmt(y)) for x, y in pts) + " Z"


ACCENT = "#d0342c" if STYLE != "line" else "#e07a1f"
layers = []


def svg_file(name, body):
    path = os.path.join(A.out, name)
    with open(path, "w", encoding="utf-8") as f:
        f.write('<svg xmlns="http://www.w3.org/2000/svg" width="%s" height="%s" viewBox="0 0 %s %s">\n' % (fmt(W), fmt(H), fmt(W), fmt(H)))
        f.write('<rect id="frame" x="0" y="0" width="%s" height="%s" fill="none" stroke="none"/>\n' % (fmt(W), fmt(H)))
        f.write(body)
        f.write("</svg>\n")
    return name


def text(x, y, s, size=9, bold=False, color="#15181c", anchor="start"):
    s = s.replace("&", "&amp;").replace("<", "&lt;")
    return '<text x="%s" y="%s" font-family="Arial" font-size="%s"%s fill="%s" text-anchor="%s">%s</text>\n' % (
        fmt(x), fmt(y), fmt(size), ' font-weight="bold"' if bold else "", color, anchor, s)


for k, st in enumerate(steps):
    body = []
    for it in sorted(st["items"], key=lambda i: i["d"]):
        pts = [place(k, p) for p in it["pts"]]
        d = d_of(pts) + "".join(" " + d_of([place(k, p) for p in h]) for h in it.get("holes", []))
        stroke = ' stroke="%s" stroke-width="%s" stroke-linejoin="round"' % (it["stroke"], it["w"]) if it["stroke"] else ' stroke="%s" stroke-width="0.25"' % it["fill"]
        body.append('<path d="%s" fill="%s" fill-rule="evenodd"%s/>\n' % (d, it["fill"], stroke))
    for g in st["ghost"]:
        body.append('<path d="%s" fill="none" stroke="%s" stroke-width="0.7" stroke-dasharray="3,2"/>\n' % (d_of([place(k, p) for p in g]), ACCENT))
    for a0, a1 in st["arrows"]:
        (x0, y0), (x1, y1) = place(k, a0), place(k, a1)
        L = math.hypot(x1 - x0, y1 - y0) or 1
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        hx, hy = x1 - ux * 9, y1 - uy * 9
        body.append('<path d="M%s,%s L%s,%s" stroke="%s" stroke-width="2.2" fill="none"/>\n' % (fmt(x0), fmt(y0), fmt(hx), fmt(hy), ACCENT))
        body.append('<path d="M%s,%s L%s,%s L%s,%s Z" fill="%s"/>\n' % (fmt(x1), fmt(y1), fmt(hx - uy * 5), fmt(hy + ux * 5), fmt(hx + uy * 5), fmt(hy - ux * 5), ACCENT))
    col, row = k % 3, k // 3
    tx, ty = M_L + col * (PW + GAPX), M_T + row * (PH + GAPY)
    body.append(text(tx, ty + 4, "%d  %s" % (k + 1, st["title"].upper()), 12, True))
    body.append(text(tx, ty + PH - 2, st["text"], 8.5, False, "#5b6370"))
    layers.append({"file": svg_file("mass_%d_%s.svg" % (k + 1, st["key"]), "".join(body)), "layer": "%d %s" % (k + 1, st["title"])})
title = []
title.append(text(M_L, 46, "%s: how it got its shape" % NAME, 22, True))
title.append(text(M_L, 66, "A reading of the final form from the Revit model, not the design history. Same camera and scale in every panel.", 10, False, "#5b6370"))
title.append(text(M_L, H - 22, "Panels 1 to 4 from the walls' plan outlines and levels; 5 and 6 from the model's own geometry. Stepped mass with roofs vs the model, as seen: %.0f %% overlap." % (iou * 100), 8, False, "#5b6370"))
layers.append({"file": svg_file("mass_0_titles.svg", "".join(title)), "layer": "Titles"})
json.dump({"layers": layers, "title": NAME}, open(os.path.join(A.out, "section.json"), "w"), indent=1)

# one flat preview of the whole sheet (for the log and for checking without Illustrator)
try:
    import cairosvg  # noqa
    HAVE_CAIRO = True
except Exception:
    HAVE_CAIRO = False
from PIL import Image, ImageDraw, ImageFont
S2 = 2.2
img = Image.new("RGB", (int(W * S2), int(H * S2)), "white")
dr = ImageDraw.Draw(img, "RGBA")
try:
    fb = ImageFont.truetype("arialbd.ttf", int(12 * S2)); fr = ImageFont.truetype("arial.ttf", int(8.5 * S2)); ft = ImageFont.truetype("arialbd.ttf", int(22 * S2)); fs = ImageFont.truetype("arial.ttf", int(10 * S2))
except OSError:
    fb = fr = ft = fs = ImageFont.load_default()
for k, st in enumerate(steps):
    for it in sorted(st["items"], key=lambda i: i["d"]):
        pts = [(x * S2, y * S2) for x, y in (place(k, p) for p in it["pts"])]
        dr.polygon(pts, fill=it["fill"], outline=it["stroke"] or it["fill"])
        for h in it.get("holes", []):
            dr.polygon([(x * S2, y * S2) for x, y in (place(k, p) for p in h)], fill="white")
        if it["stroke"]:
            dr.line(pts + [pts[0]], fill=it["stroke"], width=max(1, int(it["w"] * S2)))
    for g in st["ghost"]:
        pts = [(x * S2, y * S2) for x, y in (place(k, p) for p in g)]
        for (x0, y0), (x1, y1) in zip(pts, pts[1:] + pts[:1]):
            L = math.hypot(x1 - x0, y1 - y0); n = int(L / 8)
            for i in range(0, n, 2):
                dr.line([(x0 + (x1 - x0) * i / max(n, 1), y0 + (y1 - y0) * i / max(n, 1)), (x0 + (x1 - x0) * (i + 1) / max(n, 1), y0 + (y1 - y0) * (i + 1) / max(n, 1))], fill=ACCENT, width=2)
    for a0, a1 in st["arrows"]:
        (x0, y0), (x1, y1) = place(k, a0), place(k, a1)
        L = math.hypot(x1 - x0, y1 - y0) or 1
        ux, uy = (x1 - x0) / L, (y1 - y0) / L
        hx, hy = x1 - ux * 9, y1 - uy * 9
        dr.line([(x0 * S2, y0 * S2), (hx * S2, hy * S2)], fill=ACCENT, width=int(2.2 * S2))
        dr.polygon([(x1 * S2, y1 * S2), ((hx - uy * 5) * S2, (hy + ux * 5) * S2), ((hx + uy * 5) * S2, (hy - ux * 5) * S2)], fill=ACCENT)
    col, row = k % 3, k // 3
    tx, ty = M_L + col * (PW + GAPX), M_T + row * (PH + GAPY)
    dr.text((tx * S2, (ty - 8) * S2), "%d  %s" % (k + 1, st["title"].upper()), fill="#15181c", font=fb)
    dr.text((tx * S2, (ty + PH - 11) * S2), st["text"], fill="#5b6370", font=fr)
dr.text((M_L * S2, 26 * S2), "%s: how it got its shape" % NAME, fill="#15181c", font=ft)
dr.text((M_L * S2, 56 * S2), "A reading of the final form from the Revit model, not the design history. Same camera and scale in every panel.", fill="#5b6370", font=fs)
dr.text((M_L * S2, (H - 30) * S2), "Panels 1 to 4 from the walls' plan outlines and levels; 5 and 6 from the model's own geometry. Stepped mass with roofs vs the model, as seen: %.0f %% overlap." % (iou * 100), fill="#5b6370", font=fr)
png = os.path.join(A.out, "mass_steps_%s.png" % STYLE)
img.save(png)
res = {"name": NAME, "style": STYLE, "bands": [{"z0": round(b["z0"] - ground, 2), "z1": round(b["z1"] - ground, 2), "area": round(b["fp"].area, 1)} for b in bands],
       "block_m": [round(block.bounds[2] - block.bounds[0], 2), round(block.bounds[3] - block.bounds[1], 2), round(H_BLOCK - ground, 2)],
       "removed_m2": round(removed.area, 1), "footprint_m2": round(all_fp.area, 1), "iou_mass_vs_model": round(iou, 3), "iou_step_vs_walls": round(iou35, 3),
       "triangles": MESH.get("triangles"), "png": png, "layers": len(layers)}
json.dump(res, open(os.path.join(A.out, "steps_%s.json" % STYLE), "w"), indent=1)
print("STEPS|" + json.dumps(res))
