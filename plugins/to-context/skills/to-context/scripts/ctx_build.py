# -*- coding: utf-8 -*-
# Build the city context from model_ctx.json into the OPEN model (IronPython, Revit). Reel copy of JARVIS
# backend/shapes/build_model.py step_context (12-16), split in parts so one call stays short:
#   OVERRIDE: {"ctx": path, "part": "floors" | "buildings" | "trees" | "markings", "from": 0, "to": 99999}
# Floors (ground, sidewalks, parks, roads, rail, parking) are Floors with "context <kind>" in Comments; buildings are
# DirectShapes (Generic Model, gable roofs by boolean, parapets) named "Context Building"; trees are disc trees
# (trunk + see-through canopy) named "Tree"; road paint is "Road Marking". Everything is tagged "context ..." so one
# filter can hide it. Nothing outside these new elements is changed.
import json, io, math
import System
from System.Collections.Generic import List
try:
    DB
except NameError:
    from Autodesk.Revit import DB
S = {"ctx": "", "part": "floors", "from": 0, "to": 99999}
S.update(json.loads(OVERRIDE))
fh = io.open(S["ctx"], encoding="utf-8"); CX = json.loads(fh.read()); fh.close()
MM = 304.8
LOG = []


def say(*a):
    LOG.append(" ".join([unicode(x) for x in a]))


def ft(v):
    return float(v) / MM


def P(x, y, z=0.0):
    return DB.XYZ(ft(x), ft(y), ft(z))


def nm(e):
    return DB.Element.Name.__get__(e)


C = lambda: DB.FilteredElementCollector(doc)
LV = dict((nm(l), l) for l in C().OfClass(DB.Level))


def loop(pts):
    cl = DB.CurveLoop()
    for i in range(len(pts)):
        a = pts[i]
        b = pts[(i + 1) % len(pts)]
        cl.Append(DB.Line.CreateBound(P(a[0], a[1]), P(b[0], b[1])))
    return cl


def mat(name, rgb):
    for m in C().OfClass(DB.Material):
        if nm(m) == name:
            return m
    m = doc.GetElement(DB.Material.Create(doc, name))
    m.Color = DB.Color(*rgb)
    m.UseRenderAppearanceForShading = False
    return m


class Pre(DB.IFailuresPreprocessor):
    def PreprocessFailures(self, fa):
        for m in fa.GetFailureMessages():
            try:
                if m.GetSeverity() == DB.FailureSeverity.Warning:
                    fa.DeleteWarning(m)
            except Exception:
                pass
        return DB.FailureProcessingResult.Continue


def tx(name, fn):
    t = DB.Transaction(doc, name); t.Start()
    o = t.GetFailureHandlingOptions(); o.SetFailuresPreprocessor(Pre()); t.SetFailureHandlingOptions(o)
    try:
        fn(); t.Commit()
    except Exception as e:
        t.RollBack(); say("FAIL|%s|%s" % (name, str(e)[:200]))


lvl = LV["Level 1"]
a, b = S["from"], S["to"]


def part_floors():
    fts = dict((nm(x), x) for x in C().OfClass(DB.FloorType))
    base = None
    for x in fts.values():
        cs = x.GetCompoundStructure()
        if cs is not None and cs.LayerCount == 1:
            base = x; break
    def ftype(name, w, m):
        if name in fts:
            return fts[name]
        t = base.Duplicate(name)
        cs = t.GetCompoundStructure(); cs.SetLayerWidth(0, ft(w)); cs.SetMaterialId(0, m.Id); t.SetCompoundStructure(cs)
        fts[name] = t
        return t
    kinds = {"ground": (ftype("Context - Ground", 100, mat("Context - Ground", (226, 224, 214))), -150),
             "paths": (ftype("Context - Sidewalk", 100, mat("Context - Concrete", (200, 198, 192))), -150),
             "green": (ftype("Context - Park", 100, mat("Context - Grass", (150, 186, 120))), -150),
             "roads": (ftype("Context - Asphalt", 100, mat("Context - Asphalt", (92, 92, 94))), -300),
             "rail": (ftype("Context - Rail Ballast", 100, mat("Context - Ballast", (150, 128, 108))), -250),
             "railyard": (ftype("Context - Rail Yard", 100, mat("Context - Rail Yard", (196, 186, 170))), -150),
             "parking": (ftype("Context - Parking", 100, mat("Context - Parking", (132, 132, 134))), -150)}
    stat = {}
    for k, (t, off) in kinds.items():
        n = f_ = tl = 0
        def one(rg):
            loops = List[DB.CurveLoop]()
            for r in rg:
                loops.Add(loop(r))
            fl = DB.Floor.Create(doc, loops, t.Id, lvl.Id)
            fl.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(ft(off))
            fl.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("context " + k)
        for it in CX.get(k, []):
            try:
                one(it["rings"]); n += 1
            except Exception:
                for rg in it["tiles"]:
                    try:
                        one(rg); tl += 1
                    except Exception:
                        f_ += 1
        stat[k] = (n, tl, f_)
    try:        # the model's own lot: ground under it too, so no hole shows when its old site is hidden
        lp = List[DB.CurveLoop](); lp.Add(loop(CX["parcel"]))
        fl = DB.Floor.Create(doc, lp, kinds["ground"][0].Id, lvl.Id)
        fl.get_Parameter(DB.BuiltInParameter.FLOOR_HEIGHTABOVELEVEL_PARAM).Set(ft(-150))
        fl.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("context ground")
        stat["lot"] = 1
    except Exception:
        stat["lot"] = 0
    say("FLOORS|%s" % stat)


def part_buildings():
    m = mat("Context - Massing", (214, 214, 218))
    so = DB.SolidOptions(m.Id, DB.ElementId.InvalidElementId)
    BO = DB.BooleanOperationsUtils
    rs = {"gable": 0, "parapet": 0, "plain": 0, "fallback": 0, "failed": 0}
    def prism(rgs, z0, z1):
        loops = List[DB.CurveLoop]()
        for r in rgs:
            cl = DB.CurveLoop()
            for i in range(len(r)):
                p_ = r[i]; c2 = r[(i + 1) % len(r)]
                cl.Append(DB.Line.CreateBound(DB.XYZ(ft(p_[0]), ft(p_[1]), z0), DB.XYZ(ft(c2[0]), ft(c2[1]), z0)))
            loops.Add(cl)
        return DB.GeometryCreationUtilities.CreateExtrusionGeometry(loops, DB.XYZ.BasisZ, z1 - z0, so)
    def gable_volume(rf, z0):
        q = [DB.XYZ(ft(p_[0]), ft(p_[1]), 0) for p_ in rf["rect"]]
        ax = (q[1] - q[0]).Normalize(); L = q[0].DistanceTo(q[1])
        wv = q[3] - q[0]; W = wv.GetLength(); wd = wv.Normalize()
        m_ = ft(300)
        o = q[0] - ax * ft(500) - wd * m_
        Wm = W + 2 * m_
        r_ = z0 + ft(rf["ridge"])
        slope = (r_ - (z0 + ft(rf["eave"]))) / (W / 2.0)
        e = z0 + ft(rf["eave"]) - slope * m_
        bot = z0 - ft(1000)
        pts = [o + DB.XYZ(0, 0, bot), o + wd * Wm + DB.XYZ(0, 0, bot), o + wd * Wm + DB.XYZ(0, 0, e),
               o + wd * (Wm / 2.0) + DB.XYZ(0, 0, r_), o + DB.XYZ(0, 0, e)]
        cl = DB.CurveLoop()
        for i in range(5):
            cl.Append(DB.Line.CreateBound(pts[i], pts[(i + 1) % 5]))
        lp = List[DB.CurveLoop](); lp.Add(cl)
        return DB.GeometryCreationUtilities.CreateExtrusionGeometry(lp, ax, L + ft(1000), so)
    for bld in CX.get("buildings", [])[a:b]:
        try:
            z0 = lvl.Elevation + ft(-150 + bld.get("base", 0))
            rf = bld.get("roof") or {}
            sol = None
            try:
                if rf.get("kind") == "gable":
                    body = prism(bld["rings"], z0, z0 + ft(rf["ridge"] + 1000))
                    sol = BO.ExecuteBooleanOperation(body, gable_volume(rf, z0), DB.BooleanOperationsType.Intersect)
                    rs["gable"] += 1
                elif rf.get("parapet"):
                    body = prism(bld["rings"], z0, z0 + ft(bld["h"]))
                    cut = prism(rf["inset"], z0 + ft(bld["h"] - rf["parapet"]), z0 + ft(bld["h"] + 1000))
                    sol = BO.ExecuteBooleanOperation(body, cut, DB.BooleanOperationsType.Difference)
                    rs["parapet"] += 1
                if sol is not None and sol.Volume < 1e-6:
                    sol = None
            except Exception:
                sol = None
            if sol is None:
                rs["fallback" if (rf.get("kind") == "gable" or rf.get("parapet")) else "plain"] += 1
                sol = prism(bld["rings"], z0, z0 + ft(bld["h"]))
            ds = DB.DirectShape.CreateElement(doc, DB.ElementId(DB.BuiltInCategory.OST_GenericModel))
            g = List[DB.GeometryObject](); g.Add(sol); ds.SetShape(g); ds.Name = "Context Building"
            ds.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("context building")
        except Exception:
            rs["failed"] += 1
    say("BUILDINGS|%d-%d %s" % (a, min(b, len(CX.get("buildings", []))), rs))


def part_trees():
    cat = DB.BuiltInCategory.OST_Planting if DB.DirectShape.IsValidCategoryId(DB.ElementId(DB.BuiltInCategory.OST_Planting), doc) \
        else DB.BuiltInCategory.OST_GenericModel
    leaf = DB.SolidOptions(mat("Site - Canopy", (118, 168, 104)).Id, DB.ElementId.InvalidElementId)
    wood = DB.SolidOptions(mat("Site - Trunk", (120, 112, 100)).Id, DB.ElementId.InvalidElementId)
    def cyl(cx, cy, z0, rad, hh, so):
        c = DB.XYZ(ft(cx), ft(cy), z0)
        cl = DB.CurveLoop()
        cl.Append(DB.Arc.Create(c, ft(rad), 0, math.pi, DB.XYZ.BasisX, DB.XYZ.BasisY))
        cl.Append(DB.Arc.Create(c, ft(rad), math.pi, 2 * math.pi, DB.XYZ.BasisX, DB.XYZ.BasisY))
        lp = List[DB.CurveLoop](); lp.Add(cl)
        return DB.GeometryCreationUtilities.CreateExtrusionGeometry(lp, DB.XYZ.BasisZ, ft(hh), so)
    n = 0
    for t in CX.get("trees", [])[a:b]:
        if not t.get("canopy"):
            continue
        try:
            z0 = lvl.Elevation + ft(-150)
            zc = t["h"] * 0.78
            g = List[DB.GeometryObject]()
            g.Add(cyl(t["x"], t["y"], z0, 100, zc, wood))
            g.Add(cyl(t["x"], t["y"], z0 + ft(zc), t["canopy"], 250, leaf))
            ds = DB.DirectShape.CreateElement(doc, DB.ElementId(cat))
            ds.SetShape(g); ds.Name = "Tree"
            ds.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("context tree")
            n += 1
        except Exception as e:
            say("TREEFAIL|%s" % str(e)[:100])
    say("TREES|%d" % n)


def part_markings():
    paint = {"white": DB.SolidOptions(mat("Site - Paint White", (250, 250, 248)).Id, DB.ElementId.InvalidElementId),
             "yellow": DB.SolidOptions(mat("Site - Paint Yellow", (236, 196, 64)).Id, DB.ElementId.InvalidElementId)}
    n = 0
    for mk in CX.get("markings", []):
        try:
            z0 = lvl.Elevation + ft(-298)
            loops = List[DB.CurveLoop]()
            for r in mk["rings"]:
                cl = DB.CurveLoop()
                for i in range(len(r)):
                    p_ = r[i]; c2 = r[(i + 1) % len(r)]
                    cl.Append(DB.Line.CreateBound(DB.XYZ(ft(p_[0]), ft(p_[1]), z0), DB.XYZ(ft(c2[0]), ft(c2[1]), z0)))
                loops.Add(cl)
            sol = DB.GeometryCreationUtilities.CreateExtrusionGeometry(loops, DB.XYZ.BasisZ, ft(10), paint[mk["kind"]])
            ds = DB.DirectShape.CreateElement(doc, DB.ElementId(DB.BuiltInCategory.OST_GenericModel))
            g = List[DB.GeometryObject](); g.Add(sol); ds.SetShape(g); ds.Name = "Road Marking"
            ds.get_Parameter(DB.BuiltInParameter.ALL_MODEL_INSTANCE_COMMENTS).Set("context marking")
            n += 1
        except Exception:
            pass
    say("MARKINGS|%d" % n)


tx("Reel: context " + S["part"], {"floors": part_floors, "buildings": part_buildings, "trees": part_trees, "markings": part_markings}[S["part"]])
print("\n".join(LOG))
