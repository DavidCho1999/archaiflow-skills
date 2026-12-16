# -*- coding: utf-8 -*-
# Read-only (IronPython, Revit): where the open model sits in the world, for context_to_house.py.
# Writes lat/lon (project location), the internal X/Y axes seen in east/north (true north from the project position),
# the building's footprint as the top-face outlines of its floors, and their centre, in internal mm.
# OVERRIDE: {"out": path}
import json, math
import System
try:
    DB
except NameError:
    from Autodesk.Revit import DB
S = {"out": ""}
S.update(json.loads(OVERRIDE))
MM = 304.8
sl = doc.SiteLocation
T = doc.ActiveProjectLocation.GetTotalTransform()
opt = DB.Options(); opt.DetailLevel = DB.ViewDetailLevel.Coarse
rings = []
for fl in DB.FilteredElementCollector(doc).OfClass(DB.Floor).WhereElementIsNotElementType():
    c = fl.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    if c and (c.AsString() or "").startswith("context"):
        continue
    ge = fl.get_Geometry(opt)
    for g in ge:
        if not isinstance(g, DB.Solid) or g.Volume <= 0:
            continue
        for f in g.Faces:
            if isinstance(f, DB.PlanarFace) and f.FaceNormal.Z > 0.99:
                for lp in f.EdgeLoops:
                    pts = []
                    for e in lp:
                        p = e.AsCurve().GetEndPoint(0)
                        pts.append([round(p.X * MM, 1), round(p.Y * MM, 1)])
                    if len(pts) >= 3:
                        rings.append(pts)
                break
xs = [p[0] for r in rings for p in r]; ys = [p[1] for r in rings for p in r]
out = {"lat": math.degrees(sl.Latitude), "lon": math.degrees(sl.Longitude),
       "bx": [T.BasisX.X, T.BasisX.Y], "by": [T.BasisY.X, T.BasisY.Y],
       "centre_mm": [round((min(xs) + max(xs)) / 2.0, 1), round((min(ys) + max(ys)) / 2.0, 1)],
       "footprint_mm": rings, "title": doc.Title}
System.IO.File.WriteAllText(S["out"], json.dumps(out))
print("HOUSE|%d floor outlines, centre %s mm, bbox %.1f x %.1f m" % (len(rings), out["centre_mm"], (max(xs) - min(xs)) / 1000.0, (max(ys) - min(ys)) / 1000.0))
