# -*- coding: utf-8 -*-
# "Site Plan (Context)": a plan of the built context around the open model (IronPython, Revit). Reel copy of the JARVIS
# make_set.context_views plan (12-16): buildings grey with dark edges, parks green, sidewalks light, roads grey, trees as
# see-through discs, the user's model in orange, street names along the streets, a true-north arrow.
# OVERRIDE: {"ctx": model_ctx_plan.json (labels for this crop), "house": house.json, "scale": 1000, "png": path or ""}
import json, io, math, os
from System.Collections.Generic import List
try:
    DB
except NameError:
    from Autodesk.Revit import DB
S = {"ctx": "", "house": "", "scale": 1000, "png": ""}
S.update(json.loads(OVERRIDE))
CX = json.loads(io.open(S["ctx"], encoding="utf-8").read()); HS = json.loads(io.open(S["house"], encoding="utf-8").read())
B = DB.BuiltInCategory
MM = 304.8
ft = lambda v: float(v) / MM
P = lambda x, y, z=0.0: DB.XYZ(ft(x), ft(y), ft(z))
C = lambda: DB.FilteredElementCollector(doc)
nm = lambda e: DB.Element.Name.__get__(e)
cx, cy = HS["centre_mm"]; hx, hy = CX["crop"]
top = max(b["h"] + b.get("base", 0) for b in CX["buildings"]) + 10000
LV = dict((nm(l), l) for l in C().OfClass(DB.Level))
vft = [v for v in C().OfClass(DB.ViewFamilyType) if v.ViewFamily == DB.ViewFamily.FloorPlan][0]
have = dict((nm(f), f) for f in C().OfClass(DB.ParameterFilterElement))
sol = DB.FillPatternElement.GetFillPatternElementByName(doc, DB.FillPatternTarget.Drafting, "<Solid fill>")
tt = C().OfClass(DB.TextNoteType).FirstElement()


def fill(rgb, line=None, tr=0):
    o = DB.OverrideGraphicSettings()
    o.SetSurfaceForegroundPatternId(sol.Id); o.SetSurfaceForegroundPatternColor(DB.Color(*rgb))
    o.SetCutForegroundPatternId(sol.Id); o.SetCutForegroundPatternColor(DB.Color(*rgb))
    if line:
        o.SetProjectionLineColor(DB.Color(*line)); o.SetCutLineColor(DB.Color(*line))
    if tr:
        o.SetSurfaceTransparency(tr)
    return o


t = DB.Transaction(doc, "Reel: site plan from context"); t.Start()
for v in list(C().OfClass(DB.ViewPlan).ToElements()):
    if not v.IsTemplate and v.Name == "Site Plan (Context)":
        doc.Delete(v.Id)
v = DB.ViewPlan.Create(doc, vft.Id, LV["Level 1"].Id)
v.Name = "Site Plan (Context)"
v.Scale = int(S["scale"])
vr = v.GetViewRange()
vr.SetOffset(DB.PlanViewPlane.TopClipPlane, ft(top + 1000)); vr.SetOffset(DB.PlanViewPlane.CutPlane, ft(top))
vr.SetOffset(DB.PlanViewPlane.BottomClipPlane, ft(-1000)); vr.SetOffset(DB.PlanViewPlane.ViewDepthPlane, ft(-1000))
v.SetViewRange(vr)
v.CropBoxActive = True
bb = v.CropBox; bb.Min = DB.XYZ(ft(cx - hx), ft(cy - hy), bb.Min.Z); bb.Max = DB.XYZ(ft(cx + hx), ft(cy + hy), bb.Max.Z); v.CropBox = bb
v.CropBoxVisible = False
v.DetailLevel = DB.ViewDetailLevel.Coarse
for c in (B.OST_Grids, B.OST_Rooms, B.OST_Sections, B.OST_Elev, B.OST_Callouts, B.OST_Levels, B.OST_Topography, B.OST_Toposolid,
          B.OST_RoomTags, B.OST_DoorTags, B.OST_WindowTags, B.OST_Dimensions, B.OST_Cameras, B.OST_SitePropertyLineSegment, B.OST_SiteProperty,
          B.OST_SectionBox):
    try:
        v.SetCategoryHidden(DB.ElementId(c), True)
    except Exception:
        pass
try:
    v.RemoveFilter(have["Context"].Id)
except Exception:
    pass
plan = {"Context Building": ((206, 206, 204), (110, 110, 110)), "Context Green": ((214, 230, 200), (180, 196, 168)), "Context Parking": ((226, 226, 224), (200, 200, 198)),
        "Context Ground": ((250, 250, 248), (226, 226, 222)), "Context Roads": ((196, 196, 198), (176, 176, 178)), "Context Paths": ((236, 235, 231), (206, 205, 200))}
for name, (rgb, line) in plan.items():
    if name in have:
        v.AddFilter(have[name].Id); v.SetFilterOverrides(have[name].Id, fill(rgb, line))
if "Context Marking" in have:
    v.AddFilter(have["Context Marking"].Id); v.SetFilterVisibility(have["Context Marking"].Id, False)
v.SetCategoryOverrides(DB.ElementId(B.OST_Planting), fill((150, 196, 130), (96, 140, 84), 30))
for c in (B.OST_Floors, B.OST_Walls, B.OST_Roofs, B.OST_CurtainWallPanels, B.OST_CurtainWallMullions, B.OST_StructuralColumns,
          B.OST_Columns, B.OST_Stairs, B.OST_StairsRailing, B.OST_Fascia, B.OST_Gutter, B.OST_RoofSoffit, B.OST_Windows, B.OST_Doors):
    try:
        v.SetCategoryOverrides(DB.ElementId(c), fill((214, 92, 60), (150, 60, 36)))
    except Exception:
        pass
# street names (JARVIS label points for this crop), text along the street
n = 0
for lb in CX.get("labels", []):
    o = DB.TextNoteOptions(tt.Id); o.HorizontalAlignment = DB.HorizontalTextAlignment.Center; o.Rotation = math.radians(lb["deg"])
    DB.TextNote.Create(doc, v.Id, P(lb["at"][0], lb["at"][1]), lb["name"], o); n += 1
# true-north arrow, bottom right: the model's Y axis is project north, true north is rotated from it
tn = math.atan2(HS["by"][0], HS["by"][1])                     # angle of project north east of true north
ax, ay = cx + hx - 16000, cy - hy + 20000
L = 15000.0; ang = math.pi / 2 - tn                             # true north drawn in the view
tip = (ax + L / 2 * math.cos(ang), ay + L / 2 * math.sin(ang)); tail = (ax - L / 2 * math.cos(ang), ay - L / 2 * math.sin(ang))
w = 3800.0; px, py = -math.sin(ang), math.cos(ang)
left = (tail[0] + px * w, tail[1] + py * w); right = (tail[0] - px * w, tail[1] - py * w)
for a_, b_ in ((tip, left), (left, (ax, ay)), ((ax, ay), right), (right, tip)):
    doc.Create.NewDetailCurve(v, DB.Line.CreateBound(P(*a_), P(*b_)))
o = DB.TextNoteOptions(tt.Id); o.HorizontalAlignment = DB.HorizontalTextAlignment.Center
DB.TextNote.Create(doc, v.Id, P(tip[0] + 2500 * math.cos(ang), tip[1] + 2500 * math.sin(ang)), "N", o)
t.Commit()
print("PLAN|Site Plan (Context) 1:%d, %d street names, true north %.1f deg" % (v.Scale, n, math.degrees(tn)))
if S["png"]:
    e = DB.ImageExportOptions(); e.ExportRange = DB.ExportRange.SetOfViews
    ids = List[DB.ElementId](); ids.Add(v.Id); e.SetViewsAndSheets(ids)
    e.FilePath = S["png"]; e.HLRandWFViewsFileType = DB.ImageFileType.PNG; e.ShadowViewsFileType = DB.ImageFileType.PNG
    e.ImageResolution = DB.ImageResolution.DPI_300; e.ZoomType = DB.ZoomFitType.FitToPage; e.PixelSize = 3000
    doc.ExportImage(e)
    print("PNG|" + S["png"])
