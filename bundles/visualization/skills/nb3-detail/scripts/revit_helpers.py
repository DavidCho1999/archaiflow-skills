# Helpers for the NB3 x Revit skills (any Revit version the Revit MCP runs on).
# Set OUT = r"<run folder>" before exec to choose where exports go.
# Helpers for the RAC axo workflows. Runs inside Revit through execute_revit_code
# (IronPython, `doc` and `DB` given). Load with:
#   from System.IO import File; exec(File.ReadAllText(r"...\tools\revit_helpers.py"))
import os, glob
from System.Collections.Generic import List

OUT = globals().get("OUT") or os.environ.get("NB3_OUT") or os.path.join(os.path.expanduser("~"), "nb3-runs")
BIC = DB.BuiltInCategory

def _bics(*names):
    """Only the categories this Revit version has (Toposolid, Hardscape and others are newer)."""
    return [getattr(BIC, n) for n in names if hasattr(BIC, n)]

def cat_id(bic):
    if bic is None: return None
    try:
        c = doc.Settings.Categories.get_Item(bic)
    except Exception:
        return None
    return c.Id if c else None

# key colours: one pure colour per part, used to cut masks later
KEY = [
    ("roof",      (255, 255, 0),   _bics("OST_Roofs", "OST_RoofSoffit", "OST_Fascia", "OST_Gutter")),
    ("walls",     (255, 0, 0),     _bics("OST_Walls", "OST_Cornices", "OST_Reveals")),
    ("glazing",   (0, 255, 0),     _bics("OST_CurtainWallPanels", "OST_CurtainWallMullions", "OST_Windows")),
    ("floors",    (0, 0, 255),     _bics("OST_Floors", "OST_EdgeSlab")),
    ("stairs",    (0, 255, 255),   _bics("OST_Stairs", "OST_StairsRailing", "OST_Railings", "OST_StairsRuns", "OST_StairsLandings", "OST_RailingSupport", "OST_RailingTopRail", "OST_RailingHandRail", "OST_StairsRailingBaluster")),
    ("doors",     (128, 0, 0),     _bics("OST_Doors")),
    ("furniture", (0, 128, 255),   _bics("OST_Furniture", "OST_FurnitureSystems", "OST_Casework", "OST_SpecialityEquipment", "OST_PlumbingFixtures", "OST_LightingFixtures", "OST_GenericModel")),
    ("structure", (128, 128, 0),   _bics("OST_StructuralColumns", "OST_Columns", "OST_StructuralFraming")),
    ("ground",    (255, 128, 0),   _bics("OST_Topography", "OST_Toposolid")),
    ("planting",  (0, 128, 0),     _bics("OST_Planting")),
    ("paving",    (128, 0, 255),   _bics("OST_Parking", "OST_Roads", "OST_Site", "OST_Hardscape", "OST_BuildingPad")),
    ("ceilings",  (255, 0, 255),   _bics("OST_Ceilings")),
]

def solid_fill_id():
    for fp in DB.FilteredElementCollector(doc).OfClass(DB.FillPatternElement):
        p = fp.GetFillPattern()
        if p.IsSolidFill and p.Target == DB.FillPatternTarget.Drafting:
            return fp.Id
    raise Exception("no solid fill")

def view3d_type():
    for t in DB.FilteredElementCollector(doc).OfClass(DB.ViewFamilyType):
        if t.ViewFamily == DB.ViewFamily.ThreeDimensional:
            return t.Id

CORNERS = {
    # name: (forward x, y, z) of the camera; eye is placed far back along it
    "SE": (-1, 1, -1), "SW": (1, 1, -1), "NE": (-1, -1, -1), "NW": (1, -1, -1),
    "WORM_SE": (-1, 1, 1),
}

def orient(v, corner="SE", steep=1.0):
    fx, fy, fz = CORNERS[corner]
    fwd = DB.XYZ(fx, fy, fz * steep).Normalize()
    flat = DB.XYZ(fx, fy, 0).Normalize()
    # up is perpendicular to forward and leans to +Z
    up = DB.XYZ(0, 0, 1) - fwd.Multiply(fwd.Z)
    up = up.Normalize()
    eye = DB.XYZ(70, 10, 20) - fwd.Multiply(1000)
    v.SetOrientation(DB.ViewOrientation3D(eye, up, fwd))

def hide_noise(v, hide=("ceilings",)):
    # NOTE: do not set v.AreAnnotationCategoriesHidden = True. That switch also stops
    # displacement sets (exploded parts) from drawing. Hide each annotation category instead,
    # keeping the displacement path category.
    v.AreAnnotationCategoriesHidden = False
    keep = cat_id(getattr(BIC, "OST_DisplacementPath", None))
    for c in doc.Settings.Categories:
        if c.CategoryType == DB.CategoryType.Annotation and c.Id != keep:
            try:
                if v.CanCategoryBeHidden(c.Id):
                    v.SetCategoryHidden(c.Id, True)
            except Exception:
                pass
    names = _bics("OST_SectionBox", "OST_Cameras", "OST_Entourage", "OST_Mass", "OST_MassFloorsAll", "OST_Lines")
    for k, rgb, bics in KEY:
        if k in hide:
            names += bics
    for b in names:
        cid = cat_id(b)
        if cid and v.CanCategoryBeHidden(cid):
            v.SetCategoryHidden(cid, True)

def section_box(v, x0, y0, z0, x1, y1, z1):
    bb = DB.BoundingBoxXYZ(); bb.Min = DB.XYZ(x0, y0, z0); bb.Max = DB.XYZ(x1, y1, z1)
    v.SetSectionBox(bb); v.IsSectionBoxActive = True

def new_axo(name, corner="SE", style=DB.DisplayStyle.ShadingWithEdges, hide=("ceilings",), steep=1.0):
    old = [x for x in DB.FilteredElementCollector(doc).OfClass(DB.View3D) if x.Name == name]
    if old:
        doc.Delete(old[0].Id)
    v = DB.View3D.CreateIsometric(doc, view3d_type())
    v.Name = name
    orient(v, corner, steep)
    v.DisplayStyle = style
    v.DetailLevel = DB.ViewDetailLevel.Fine
    hide_noise(v, hide)
    return v

def export(v, stem, px=4000):
    for f in glob.glob(os.path.join(OUT, stem + "*.png")):
        os.remove(f)
    o = DB.ImageExportOptions()
    o.ExportRange = DB.ExportRange.SetOfViews
    o.SetViewsAndSheets(List[DB.ElementId]([v.Id]))
    o.FilePath = os.path.join(OUT, stem)
    o.ZoomType = DB.ZoomFitType.FitToPage
    o.FitDirection = DB.FitDirectionType.Horizontal
    o.PixelSize = px
    o.HLRandWFViewsFileType = DB.ImageFileType.PNG
    o.ShadowViewsFileType = DB.ImageFileType.PNG
    o.ImageResolution = DB.ImageResolution.DPI_300
    doc.ExportImage(o)
    got = [f for f in glob.glob(os.path.join(OUT, stem + "*.png")) if not f.endswith(stem + ".png")]
    dst = os.path.join(OUT, stem + ".png")
    if got:
        os.rename(got[0], dst)
    return dst

def set_key(v, on=True):
    sid = solid_fill_id()
    for k, rgb, bics in KEY:
        g = DB.OverrideGraphicSettings()
        if on:
            c = DB.Color(rgb[0], rgb[1], rgb[2])
            g.SetSurfaceForegroundPatternId(sid); g.SetSurfaceForegroundPatternColor(c); g.SetSurfaceForegroundPatternVisible(True)
            g.SetCutForegroundPatternId(sid); g.SetCutForegroundPatternColor(c); g.SetCutForegroundPatternVisible(True)
            g.SetSurfaceTransparency(0)
        for b in bics:
            cid = cat_id(b)
            if cid:
                try:
                    v.SetCategoryOverrides(cid, g)
                except Exception:
                    pass

def export_pair(v, stem, px=4000):
    """plain export, then the same view in key colours with Consistent Colors, then put it back"""
    plain = export(v, stem + "_plain", px)
    style = v.DisplayStyle
    # shadows would darken the key colours (a shaded red wall reads as the dark-red door key),
    # so the key export runs with shadow intensity 0
    shade = None
    try:
        shade = v.ShadowIntensity
    except Exception:
        pass
    t = DB.Transaction(doc, "key on"); t.Start()
    set_key(v, True); v.DisplayStyle = DB.DisplayStyle.FlatColors
    if shade is not None:
        try: v.ShadowIntensity = 0
        except Exception: pass
    t.Commit()
    key = export(v, stem + "_key", px)
    t = DB.Transaction(doc, "key off"); t.Start()
    set_key(v, False); v.DisplayStyle = style
    if shade is not None:
        try: v.ShadowIntensity = shade
        except Exception: pass
    t.Commit()
    return plain, key

def displace(v, bics, dz, dx=0.0, dy=0.0):
    ids = List[DB.ElementId]()
    for b in bics:
        for e in DB.FilteredElementCollector(doc, v.Id).OfCategory(b).WhereElementIsNotElementType():
            if DB.DisplacementElement.IsAllowedAsDisplacedElement(e) and not DB.DisplacementElement.IsElementDisplacedInView(v, e.Id):
                ids.Add(e.Id)
    if ids.Count == 0:
        return 0
    DB.DisplacementElement.Create(doc, ids, DB.XYZ(dx, dy, dz), v, None)
    return ids.Count

def key_bics(*names):
    out = []
    for k, rgb, bics in KEY:
        if k in names:
            out += bics
    return out

def material_brief(v, top=3):
    """Materials the view actually shows, per key part, weighted by area.
    Walls, floors and roofs use their outside or top finish layer (compound layer 0), and only exterior wall
    types count for walls when the view has any, so the brief names the facade and not the studs."""
    out = {}
    for k, rgb, bics in KEY:
        tally = {}
        elems = []
        for b in bics:
            elems += list(DB.FilteredElementCollector(doc, v.Id).OfCategory(b).WhereElementIsNotElementType())
        if k == "walls":
            ext = [e for e in elems if isinstance(e, DB.Wall) and e.WallType.Kind == DB.WallKind.Basic
                   and e.WallType.get_Parameter(DB.BuiltInParameter.FUNCTION_PARAM) and e.WallType.get_Parameter(DB.BuiltInParameter.FUNCTION_PARAM).AsInteger() == 1]
            if ext: elems = ext
        for e in elems:
            ids = []
            host_type = None
            if isinstance(e, DB.Wall) and e.WallType.Kind == DB.WallKind.Basic: host_type = e.WallType
            elif isinstance(e, (DB.Floor, DB.RoofBase)): host_type = doc.GetElement(e.GetTypeId())
            if host_type is not None:
                cs = host_type.GetCompoundStructure()
                if cs and cs.LayerCount and cs.GetMaterialId(0) != DB.ElementId.InvalidElementId:
                    p = e.get_Parameter(DB.BuiltInParameter.HOST_AREA_COMPUTED)
                    ids = [(cs.GetMaterialId(0), p.AsDouble() if p else 1.0)]
            if not ids:
                try:
                    ids = [(m, e.GetMaterialArea(m, False)) for m in e.GetMaterialIds(False)]
                except Exception:
                    ids = []
            for mid, area in ids:
                m = doc.GetElement(mid)
                if m is None: continue
                c = m.Color
                t = tally.setdefault(m.Name, [0.0, (int(c.Red), int(c.Green), int(c.Blue)) if c.IsValid else None])
                t[0] += area
        items = sorted(tally.items(), key=lambda kv: -kv[1][0])[:top]
        if items:
            tot = sum(x[1][0] for x in items) or 1.0
            out[k] = [{"name": n, "share": round(a / tot, 2), "rgb": list(c) if c else None} for n, (a, c) in items]
    return out

# one material -> one key colour, the same in every detail, so masks and NB3 words stay consistent across a detail set
DETAIL_PAL = [("cast-in-place", (255, 0, 0)), ("cast in situ", (255, 0, 0)), ("precast", (255, 0, 0)), ("concrete block", (0, 0, 255)),
              ("insulation", (255, 255, 0)), ("plasterboard", (255, 0, 255)), ("gypsum", (255, 0, 255)), ("stud", (0, 255, 255)),
              ("vapour", (128, 0, 255)), ("air barrier", (128, 0, 255)), ("epdm", (64, 64, 64)), ("roofing", (64, 64, 64)),
              ("metal", (0, 128, 255)), ("aluminium", (0, 128, 255)), ("glass", (0, 255, 0)), ("wood", (128, 64, 0)), ("timber", (128, 64, 0))]

def _type_name(e):
    try:
        t = doc.GetElement(e.GetTypeId())
        return (t.get_Parameter(DB.BuiltInParameter.SYMBOL_NAME_PARAM).AsString() if t else "") or ""
    except Exception:
        return ""

def detail_key_export(v, stem, px=4000):
    """Export v in pure material colours (cut patterns), inside a transaction group that is rolled back."""
    sid = solid_fill_id()
    mats = set()
    for e in DB.FilteredElementCollector(doc, v.Id).WhereElementIsNotElementType():
        try:
            for mid in e.GetMaterialIds(False): mats.add(mid)
        except Exception: pass
    used = {}
    tg = DB.TransactionGroup(doc, "detail key"); tg.Start()
    try:
        t = DB.Transaction(doc, "key"); t.Start()
        for mid in mats:
            m = doc.GetElement(mid); n = m.Name.lower()
            for kw, c in DETAIL_PAL:
                if kw in n:
                    m.CutForegroundPatternId = sid; m.CutForegroundPatternColor = DB.Color(*c)
                    if isinstance(v, DB.View3D):   # 2D sections: cut only, or walls seen beyond turn into one big colour
                        m.SurfaceForegroundPatternId = sid; m.SurfaceForegroundPatternColor = DB.Color(*c)
                    used[m.Name] = c; break
        for e in DB.FilteredElementCollector(doc, v.Id).WhereElementIsNotElementType():
            cn = e.Category.Name if e.Category else ""
            rgb = None
            if cn in ("Topography", "Toposolid"): rgb = (255, 128, 0)
            elif cn == "Detail Items":
                fam = getattr(getattr(e, "Symbol", None), "FamilyName", "") or ""
                n = ((e.Name or "") + " " + _type_name(e) + " " + fam).lower()
                if "coping" in n: rgb = (0, 128, 255)
                elif "precast slab" in n or "hollow core" in n: rgb = (255, 0, 0)
                elif "masking" in n or "break" in n: rgb = None
                elif "cant strip" in n: rgb = (128, 64, 0)
                elif "block" in n or "cmu" in n: rgb = (0, 0, 255)
                elif "reinf" in n or "#_" in n: rgb = (0, 128, 128)
                elif "sand" in n or "gravel" in n: rgb = (0, 128, 0)
                elif "insul" in n or "crosshatch" in n or "rigid" in n: rgb = (255, 255, 0)
                elif "earth" in n or "soil" in n: rgb = (255, 128, 0)
                elif "concrete" in n: rgb = (255, 0, 0)
                elif "wood" in n or "plywood" in n or "blocking" in n: rgb = (128, 64, 0)
                elif "metal" in n or "flashing" in n or "steel" in n: rgb = (0, 128, 255)
                else: rgb = (0, 255, 0)
            if rgb:
                g = DB.OverrideGraphicSettings(); c = DB.Color(*rgb)
                g.SetSurfaceForegroundPatternId(sid); g.SetSurfaceForegroundPatternColor(c)
                g.SetCutForegroundPatternId(sid); g.SetCutForegroundPatternColor(c)
                v.SetElementOverrides(e.Id, g)
        if isinstance(v, DB.View3D): v.DisplayStyle = DB.DisplayStyle.FlatColors
        t.Commit()
        key = export(v, stem + "_key", px)
    finally:
        tg.RollBack()
    return key, used

def fix_crop(v, pad=2.0):
    """Crop a 3D view to its section box so exports frame the box, not the whole model."""
    sb = v.GetSectionBox(); T = sb.Transform; cb = v.CropBox; Ti = cb.Transform.Inverse
    xs, ys = [], []
    for x in (sb.Min.X, sb.Max.X):
        for y in (sb.Min.Y, sb.Max.Y):
            for z in (sb.Min.Z, sb.Max.Z):
                p = Ti.OfPoint(T.OfPoint(DB.XYZ(x, y, z))); xs.append(p.X); ys.append(p.Y)
    cb.Min = DB.XYZ(min(xs) - pad, min(ys) - pad, cb.Min.Z); cb.Max = DB.XYZ(max(xs) + pad, max(ys) + pad, cb.Max.Z)
    v.CropBox = cb; v.CropBoxActive = True; v.CropBoxVisible = False
