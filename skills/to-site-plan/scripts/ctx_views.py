# -*- coding: utf-8 -*-
# Views for the built context (IronPython, Revit). Reel copy of JARVIS make_set.context_views (12-16):
# "Context Aerial" (whole neighbourhood, section box around the model) and "Context Close-up" (the street around the
# model), white study-model buildings, grey roads, green parks and see-through canopy trees, the user's own model in
# orange so it reads at once. The context is hidden in every other view with one "Context" filter.
# OVERRIDE: {"ctx": model_ctx.json, "house": house.json, "png_dir": folder for the two PNG exports}
import json, io, math, os
from System.Collections.Generic import List
try:
    DB
except NameError:
    from Autodesk.Revit import DB
S = {"ctx": "", "house": "", "png_dir": ""}
S.update(json.loads(OVERRIDE))
CX = json.loads(io.open(S["ctx"], encoding="utf-8").read()); HS = json.loads(io.open(S["house"], encoding="utf-8").read())
B = DB.BuiltInCategory
MM = 304.8
ft = lambda v: float(v) / MM
P = lambda x, y, z=0.0: DB.XYZ(ft(x), ft(y), ft(z))
C = lambda: DB.FilteredElementCollector(doc)
nm = lambda e: DB.Element.Name.__get__(e)
LOG = []
cx, cy = HS["centre_mm"]
top = max(b["h"] + b.get("base", 0) for b in CX["buildings"]) + 10000
vft3 = [v for v in C().OfClass(DB.ViewFamilyType) if v.ViewFamily == DB.ViewFamily.ThreeDimensional][0]


def rule(kind, text):
    pid = DB.ElementId(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS)
    f = getattr(DB.ParameterFilterRuleFactory, kind)
    try:
        return DB.ElementParameterFilter(f(pid, text))
    except Exception:
        return DB.ElementParameterFilter(f(pid, text, False))


have = dict((nm(f), f) for f in C().OfClass(DB.ParameterFilterElement))


def pfe(name, cats, flt):
    if name in have:
        return have[name]
    ids = List[DB.ElementId]()
    for c_ in cats:
        ids.Add(DB.ElementId(c_))
    f = DB.ParameterFilterElement.Create(doc, name, ids, flt); have[name] = f
    return f


sol = DB.FillPatternElement.GetFillPatternElementByName(doc, DB.FillPatternTarget.Drafting, "<Solid fill>")


def solid(rgb, line=None):
    o = DB.OverrideGraphicSettings(); o.SetSurfaceForegroundPatternId(sol.Id); o.SetSurfaceForegroundPatternColor(DB.Color(*rgb))
    o.SetCutForegroundPatternId(sol.Id); o.SetCutForegroundPatternColor(DB.Color(196, 194, 190))
    if line:
        o.SetProjectionLineColor(DB.Color(*line))
    return o


def view3d(name, fw, half, scale):
    for v in list(C().OfClass(DB.View3D).ToElements()):
        if not v.IsTemplate and v.Name == name:
            doc.Delete(v.Id)
    v = DB.View3D.CreateIsometric(doc, vft3.Id)
    v.Name = name
    fw = fw.Normalize(); up = (DB.XYZ.BasisZ - fw * fw.DotProduct(DB.XYZ.BasisZ)).Normalize()
    v.SetOrientation(DB.ViewOrientation3D(P(cx, cy, 0) - fw * 1500, up, fw))
    v.DisplayStyle = DB.DisplayStyle.ShadingWithEdges
    v.DetailLevel = DB.ViewDetailLevel.Coarse
    for c in (B.OST_Grids, B.OST_Levels, B.OST_Cameras, B.OST_Elev, B.OST_Sections, B.OST_Topography, B.OST_Toposolid,
              B.OST_SitePropertyLineSegment, B.OST_SiteProperty):
        try:
            v.SetCategoryHidden(DB.ElementId(c), True)
        except Exception:
            pass
    v.SetSectionBox(DB.BoundingBoxXYZ(Min=P(cx - half, cy - half, -3000), Max=P(cx + half, cy + half, top)))
    v.Scale = scale
    return v


t = DB.Transaction(doc, "Reel: context views"); t.Start()
aer = view3d("Context Aerial", DB.XYZ(1, 0.45, -0.95), 150000, 1600)
clo = view3d("Context Close-up", DB.XYZ(1, 0.62, -0.85), 55000, 500)
try:
    aer.CropBoxVisible = False; clo.CropBoxVisible = False
except Exception:
    pass
hid = pfe("Context", [B.OST_Floors, B.OST_GenericModel, B.OST_Planting], rule("CreateBeginsWithRule", "context"))
fl = dict((k, pfe("Context " + k.title(), [B.OST_Floors if k not in ("building", "marking") else B.OST_GenericModel], rule("CreateEqualsRule", "context " + k)))
          for k in ("building", "marking", "green", "parking", "ground", "roads", "paths"))
shade = {"building": (206, 204, 200), "green": (168, 196, 140), "parking": (150, 150, 152), "ground": (232, 230, 222),
         "roads": (96, 96, 98), "paths": (206, 204, 198)}
n = 0
for v in C().OfClass(DB.View):
    if v.IsTemplate or isinstance(v, (DB.ViewSchedule, DB.ViewSheet)) or v.ViewType in (DB.ViewType.DraftingView, DB.ViewType.Legend):
        continue
    if v.Id in (aer.Id, clo.Id):
        continue
    try:
        if not v.IsFilterApplied(hid.Id):
            v.AddFilter(hid.Id)
        v.SetFilterVisibility(hid.Id, False); n += 1
    except Exception:
        pass
for v in (aer, clo):
    for k, rgb in shade.items():
        v.AddFilter(fl[k].Id); v.SetFilterOverrides(fl[k].Id, solid(rgb))
    v.AddFilter(fl["marking"].Id)
    if v is aer:
        v.SetFilterVisibility(fl["marking"].Id, False)
    else:
        op = DB.OverrideGraphicSettings(); op.SetProjectionLineColor(DB.Color(236, 236, 232)); v.SetFilterOverrides(fl["marking"].Id, op)
    tr = DB.OverrideGraphicSettings(); tr.SetSurfaceForegroundPatternId(sol.Id); tr.SetSurfaceForegroundPatternColor(DB.Color(118, 168, 104))
    tr.SetSurfaceTransparency(35); tr.SetProjectionLineColor(DB.Color(88, 128, 78))
    v.SetCategoryOverrides(DB.ElementId(B.OST_Planting), tr)
    for cat in (B.OST_Floors, B.OST_Walls, B.OST_CurtainWallPanels, B.OST_CurtainWallMullions, B.OST_Roofs, B.OST_Windows, B.OST_Doors,
                B.OST_StructuralColumns, B.OST_StairsRailing, B.OST_Stairs, B.OST_Columns, B.OST_Fascia, B.OST_Gutter, B.OST_RoofSoffit):
        try:
            v.SetCategoryOverrides(DB.ElementId(cat), solid((214, 92, 60)))
        except Exception:
            pass
t.Commit()
LOG.append("VIEWS|Context Aerial, Context Close-up; context hidden in %d other views" % n)
if S["png_dir"]:
    for v in (aer, clo):
        o = DB.ImageExportOptions()
        o.ExportRange = DB.ExportRange.SetOfViews
        ids = List[DB.ElementId](); ids.Add(v.Id); o.SetViewsAndSheets(ids)
        o.FilePath = os.path.join(S["png_dir"], v.Name.replace(" ", "_"))
        o.HLRandWFViewsFileType = DB.ImageFileType.PNG; o.ShadowViewsFileType = DB.ImageFileType.PNG
        o.ImageResolution = DB.ImageResolution.DPI_300; o.ZoomType = DB.ZoomFitType.FitToPage; o.PixelSize = 3000
        doc.ExportImage(o)
    LOG.append("PNG|%s" % S["png_dir"])
print("\n".join(LOG))
