# -*- coding: utf-8 -*-
# Read-only dump of what the experiments need: levels, walls (plan geometry, width, exterior side,
# base/top heights), roofs, roof types, wall types, doors/windows (host + location), rooms. Metres.
# OVERRIDE: {"out": path}
import json, math
try:
    DB
except NameError:
    from Autodesk.Revit import DB
S = {"out": r"C:\Users\jack0\Documents\Atlas\experiments\common\model.json"}
S.update(json.loads(OVERRIDE))
F = 0.3048
try:
    doc
except NameError:
    doc = __revit__.ActiveUIDocument.Document


def nm(e):
    try:
        return e.Name
    except Exception:
        p = e.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM)
        return p.AsString() if p else ""


def pt(p):
    return [round(p.X * F, 4), round(p.Y * F, 4), round(p.Z * F, 4)]


def curve_pts(c):
    if isinstance(c, DB.Line):
        return [pt(c.GetEndPoint(0)), pt(c.GetEndPoint(1))]
    return [pt(p) for p in c.Tessellate()]


def iid(e):
    return int(e.Id.Value) if hasattr(e.Id, "Value") else int(e.Id.IntegerValue)


out = {"title": doc.Title, "path": doc.PathName, "levels": [], "walls": [], "roofs": [], "roof_types": [],
       "wall_types": [], "openings": [], "rooms": []}
for l in sorted(DB.FilteredElementCollector(doc).OfClass(DB.Level).ToElements(), key=lambda l: l.Elevation):
    out["levels"].append({"id": iid(l), "name": l.Name, "elev": round(l.Elevation * F, 4)})
skipped_walls = []
for w in DB.FilteredElementCollector(doc).OfClass(DB.Wall).WhereElementIsNotElementType().ToElements():
    lc = w.Location
    if not isinstance(lc, DB.LocationCurve):
        continue
    bb = w.get_BoundingBox(None)
    wt = w.WallType
    try:
        o = w.Orientation
    except Exception:  # some in-place / stacked members have no faces to read the side from
        skipped_walls.append(iid(w))
        continue
    lvl = doc.GetElement(w.LevelId)
    core_off = 0.0
    try:  # exterior finish face -> exterior face of the core (stucco, insulation...): what drafters dimension to
        if wt.Kind == DB.WallKind.Basic:
            cs = wt.GetCompoundStructure()
            lays = list(cs.GetLayers())
            core_off = sum(l.Width for l in lays[:cs.GetFirstCoreLayerIndex()]) * F
    except Exception:
        core_off = 0.0
    out["walls"].append({
        # LocationCurve is the wall's geometric centre line whatever its Location Line setting (checked, experiment 02)
        "id": iid(w), "type": nm(wt), "kind": str(wt.Kind), "width": round(w.Width * F, 4),
        "curve": curve_pts(lc.Curve), "arc": not isinstance(lc.Curve, DB.Line),
        "ext": [round(o.X, 4), round(o.Y, 4)], "flipped": w.Flipped,
        "level": lvl.Name if lvl else None,
        "z0": round(bb.Min.Z * F, 4) if bb else None, "z1": round(bb.Max.Z * F, 4) if bb else None,
        "loc_line": w.get_Parameter(DB.BuiltInParameter.WALL_KEY_REF_PARAM).AsInteger(), "core_ext_off": round(core_off, 5),
        "struct": w.get_Parameter(DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT).AsInteger() if w.get_Parameter(DB.BuiltInParameter.WALL_STRUCTURAL_SIGNIFICANT) else 0,
        "design_option": (nm(w.DesignOption) if w.DesignOption else None),
    })
for r in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Roofs).WhereElementIsNotElementType().ToElements():
    bb = r.get_BoundingBox(None)
    out["roofs"].append({"id": iid(r), "class": r.GetType().Name, "type": nm(doc.GetElement(r.GetTypeId())),
                         "z0": round(bb.Min.Z * F, 3) if bb else None, "z1": round(bb.Max.Z * F, 3) if bb else None,
                         "design_option": (nm(r.DesignOption) if r.DesignOption else None)})
for t in DB.FilteredElementCollector(doc).OfClass(DB.RoofType).ToElements():
    out["roof_types"].append({"id": iid(t), "name": nm(t)})
for t in DB.FilteredElementCollector(doc).OfClass(DB.WallType).ToElements():
    out["wall_types"].append({"id": iid(t), "name": nm(t), "kind": str(t.Kind), "width": round(t.Width * F, 4) if t.Kind == DB.WallKind.Basic else None})
for cat, kind in ((DB.BuiltInCategory.OST_Doors, "door"), (DB.BuiltInCategory.OST_Windows, "window")):
    for fi in DB.FilteredElementCollector(doc).OfCategory(cat).WhereElementIsNotElementType().ToElements():
        lp = fi.Location
        if not isinstance(lp, DB.LocationPoint):
            continue
        sym = fi.Symbol
        wp = sym.get_Parameter(DB.BuiltInParameter.DOOR_WIDTH) or sym.get_Parameter(DB.BuiltInParameter.WINDOW_WIDTH) \
            or fi.get_Parameter(DB.BuiltInParameter.DOOR_WIDTH) or fi.get_Parameter(DB.BuiltInParameter.WINDOW_WIDTH)
        out["openings"].append({"id": iid(fi), "kind": kind, "type": nm(sym), "family": sym.FamilyName,
                                "host": iid(fi.Host) if fi.Host else None, "p": pt(lp.Point),
                                "width": round(wp.AsDouble() * F, 4) if wp else None})
for rm in DB.FilteredElementCollector(doc).OfCategory(DB.BuiltInCategory.OST_Rooms).WhereElementIsNotElementType().ToElements():
    if rm.Area <= 0:
        continue
    lp = rm.Location
    out["rooms"].append({"id": iid(rm), "name": rm.get_Parameter(DB.BuiltInParameter.ROOM_NAME).AsString(),
                         "number": rm.Number, "area": round(rm.Area * F * F, 3), "level": rm.Level.Name if rm.Level else None,
                         "p": pt(lp.Point) if lp else None})
out["skipped_walls"] = skipped_walls
import System  # .NET writer: IronPython's file/json pair chokes on non-ASCII names (Cafe with an accent)
System.IO.File.WriteAllText(S["out"], json.dumps(out, indent=1, ensure_ascii=False))  # ensure_ascii=True calls .decode on IronPython str
print(json.dumps({k: (len(v) if isinstance(v, list) else v) for k, v in out.items()}))
