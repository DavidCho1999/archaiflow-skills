# toronto_open.py: read City of Toronto open data for a site without GIS libraries (plain CPython + shapely).
#   GeoPackage (sqlite3 + its R-tree index): edge of roadway, sidewalks, street trees
#   Shapefile (own reader, record boxes for the filter): 3D massing
# Used by context_fetch.py when a folder of these downloads is given. Every query is by a lon/lat box.
# Licence: Open Government Licence - Toronto (attribution on anything published: "Contains information licensed under
# the Open Government Licence - Toronto").
import os, sqlite3, struct, zipfile, mmap, math
from shapely import wkb
from shapely.geometry import Polygon, MultiPolygon

def gpkg_query(path, lon0, lat0, lon1, lat1, cols=()):
    """rows (shapely geometry, {col: value}) of the single feature table in a GeoPackage, inside a lon/lat box"""
    c = sqlite3.connect(path)
    t = c.execute("select table_name from gpkg_contents where data_type='features'").fetchone()[0]
    g = c.execute("select column_name from gpkg_geometry_columns where table_name=?", (t,)).fetchone()[0]
    rt = "rtree_%s_%s" % (t, g)
    sel = ", ".join(['"%s"' % x for x in cols])
    q = 'select "%s"%s from "%s" where fid in (select id from "%s" where maxx >= ? and minx <= ? and maxy >= ? and miny <= ?)' % (
        g, (", " + sel) if sel else "", t, rt)
    out = []
    for row in c.execute(q, (lon0, lon1, lat0, lat1)):
        blob = row[0]
        if blob is None: continue
        flags = blob[3]; env = (flags >> 1) & 7
        hdr = 8 + {0: 0, 1: 32, 2: 48, 3: 48, 4: 64}.get(env, 0)
        try: geom = wkb.loads(bytes(blob[hdr:]))
        except Exception: continue
        out.append((geom, dict(zip(cols, row[1:]))))
    c.close()
    return out

def _unzip_once(zpath, folder):
    """the shapefile parts extracted next to the zip, once"""
    with zipfile.ZipFile(zpath) as z:
        names = [n for n in z.namelist() if n.lower().endswith((".shp", ".shx", ".dbf"))]
        for n in names:
            dst = os.path.join(folder, os.path.basename(n))
            if not os.path.exists(dst) or os.path.getsize(dst) != z.getinfo(n).file_size:
                with z.open(n) as src, open(dst, "wb") as f:
                    while True:
                        b = src.read(1 << 22)
                        if not b: break
                        f.write(b)
        return {os.path.splitext(os.path.basename(n))[1].lower(): os.path.join(folder, os.path.basename(n)) for n in names}

def shp_query(zpath, lon0, lat0, lon1, lat1):
    """polygons + their dbf fields from a zipped (multi)polygon shapefile, inside a lon/lat box (record boxes)"""
    parts = _unzip_once(zpath, os.path.dirname(zpath))
    # the massing zip is named "_WGS84" but its .prj (and coordinates) are Web Mercator: read the .prj, not the name
    with zipfile.ZipFile(zpath) as z:
        prj = [n for n in z.namelist() if n.lower().endswith(".prj")]
        merc = bool(prj) and b"Mercator" in z.read(prj[0])
    RM = 6378137.0
    fwd = (lambda lo, la: (math.radians(lo) * RM, RM * math.log(math.tan(math.pi / 4 + math.radians(la) / 2)))) if merc else (lambda lo, la: (lo, la))
    inv = (lambda x, y: (math.degrees(x / RM), math.degrees(2 * math.atan(math.exp(y / RM)) - math.pi / 2))) if merc else (lambda x, y: (x, y))
    (lon0, lat0), (lon1, lat1) = fwd(lon0, lat0), fwd(lon1, lat1)
    shx = open(parts[".shx"], "rb").read()
    n = (len(shx) - 100) // 8
    with open(parts[".dbf"], "rb") as fd:
        head = fd.read(32)
        nrec, hlen, rlen = struct.unpack("<IHH", head[4:12])
        fields, pos = [], 1
        while True:
            d = fd.read(32)
            if d[0] == 0x0D: break
            name = d[:11].split(b"\0")[0].decode("latin-1"); ln = d[16]
            fields.append((name, chr(d[11]), pos, ln)); pos += ln
    out = []
    f = open(parts[".shp"], "rb"); m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
    fd = open(parts[".dbf"], "rb")
    for i in range(n):
        off = struct.unpack(">I", shx[100 + i * 8:104 + i * 8])[0] * 2
        st = struct.unpack("<i", m[off + 8:off + 12])[0]
        if st in (0,): continue
        xmin, ymin, xmax, ymax = struct.unpack("<4d", m[off + 12:off + 44])
        if xmax < lon0 or xmin > lon1 or ymax < lat0 or ymin > lat1: continue
        npart, npt = struct.unpack("<ii", m[off + 44:off + 52])
        pidx = list(struct.unpack("<%di" % npart, m[off + 52:off + 52 + 4 * npart]))
        p0 = off + 52 + 4 * npart
        xy = struct.unpack("<%dd" % (2 * npt), m[p0:p0 + 16 * npt])
        pts = [inv(xy[2 * k], xy[2 * k + 1]) for k in range(npt)]
        rings = [pts[pidx[k]:(pidx[k + 1] if k + 1 < npart else npt)] for k in range(npart)]
        # shapefile rings: clockwise = outer, counter-clockwise = hole
        polys, holes = [], []
        for r in rings:
            if len(r) < 4: continue
            a = sum(r[j][0] * r[j + 1][1] - r[j + 1][0] * r[j][1] for j in range(len(r) - 1))
            (polys if a < 0 else holes).append(r)
        geoms = []
        for pr in polys:
            P = Polygon(pr)
            geoms.append(Polygon(pr, [h for h in holes if P.contains(Polygon(h).representative_point())]))
        if not geoms: continue
        fd.seek(hlen + i * rlen); rec = fd.read(rlen)
        attrs = {}
        for name, typ, p, ln in fields:
            raw = rec[p:p + ln].decode("latin-1").strip()
            if typ in "FN":
                try: attrs[name] = float(raw)
                except ValueError: attrs[name] = None
            else: attrs[name] = raw
        out.append((geoms[0] if len(geoms) == 1 else MultiPolygon(geoms), attrs))
    m.close(); f.close(); fd.close()
    return out
