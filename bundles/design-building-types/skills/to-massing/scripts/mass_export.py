# -*- coding: utf-8 -*-
# Read-only: the building's outside as triangles (walls, curtain panels and mullions, roofs, floors), plus levels and
# per-element kind and height band, for the massing steps drawn outside Revit. Main model and primary design options only.
# OVERRIDE: {"out": path, "tri": 0.6 (triangulation detail 0..1)}
import json, math
try:
    DB
except NameError:
    from Autodesk.Revit import DB
import System
S = {"out": "", "tri": 0.5}
S.update(json.loads(OVERRIDE))
F = 0.3048
try:
    doc
except NameError:
    doc = __revit__.ActiveUIDocument.Document
opt = DB.Options()
opt.DetailLevel = DB.ViewDetailLevel.Coarse
opt.ComputeReferences = False
opt.IncludeNonVisibleObjects = False


def primary(e):
    d = e.DesignOption
    return d is None or d.IsPrimary


def tris_of(e):
    out = []
    try:
        ge = e.get_Geometry(opt)
    except Exception:
        return out
    if ge is None:
        return out
    stack = list(ge)
    while stack:
        g = stack.pop()
        if isinstance(g, DB.GeometryInstance):
            stack.extend(list(g.GetInstanceGeometry()))
        elif isinstance(g, DB.Solid) and g.Volume > 1e-6:
            for f in g.Faces:
                try:
                    m = f.Triangulate(float(S["tri"]))
                except Exception:
                    continue
                if m is None:            # some faces give no mesh (tiny or degenerate): skip them
                    continue
                for i in range(m.NumTriangles):
                    t = m.get_Triangle(i)
                    out.append([[round(t.get_Vertex(k).X * F, 3), round(t.get_Vertex(k).Y * F, 3), round(t.get_Vertex(k).Z * F, 3)] for k in range(3)])
    return out


CATS = [(DB.BuiltInCategory.OST_Walls, "wall"), (DB.BuiltInCategory.OST_CurtainWallPanels, "panel"),
        (DB.BuiltInCategory.OST_CurtainWallMullions, "mullion"), (DB.BuiltInCategory.OST_Roofs, "roof"),
        (DB.BuiltInCategory.OST_Floors, "floor"), (DB.BuiltInCategory.OST_Doors, "door"), (DB.BuiltInCategory.OST_Windows, "window"),
        (DB.BuiltInCategory.OST_Columns, "column"), (DB.BuiltInCategory.OST_StructuralColumns, "column")]
res = {"title": doc.Title, "levels": [], "elements": []}
for l in sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level).ToElements(), key=lambda l: l.Elevation):
    res["levels"].append({"name": DB.Element.Name.__get__(l), "elev": round(l.Elevation * F, 3)})
n_tri = 0
for cat, kind in CATS:
    for e in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType():
        if not primary(e):
            continue
        if kind == "wall" and isinstance(e, DB.Wall) and e.WallType.Kind == DB.WallKind.Curtain:
            continue        # its panels and mullions carry the geometry
        extra = {}
        if kind == "wall":
            if isinstance(e, DB.Wall):
                fn = e.WallType.get_Parameter(DB.BuiltInParameter.FUNCTION_PARAM)
                extra["ext"] = bool(fn is not None and fn.AsInteger() == 1)
            else:                # an in-place wall family: kept for the final view only
                extra["ext"] = False
        tr = tris_of(e)
        if not tr:
            continue
        n_tri += len(tr)
        res["elements"].append(dict({"id": int(e.Id.Value), "kind": kind, "tris": tr}, **extra))
res["triangles"] = n_tri
System.IO.File.WriteAllText(S["out"], json.dumps(res))
print(json.dumps({"elements": len(res["elements"]), "triangles": n_tri, "levels": len(res["levels"])}))
